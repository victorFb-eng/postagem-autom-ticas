"""Posta no Instagram pela API oficial da Meta.

Aceita os dois tipos de token que o painel da Meta gera:
- token do Instagram (começa com "IG"): usa graph.instagram.com
- token do Facebook / usuário do sistema (começa com "EAA", o do "login unificado"):
  usa graph.facebook.com. O passo a passo da postagem é o mesmo nos dois.

Como funciona:
1. A foto é preparada (JPEG, proporção certa) em app/imagem.py.
2. A API do Instagram não recebe o arquivo: ela pede um LINK público da foto.
   Então a foto vai para uma hospedagem grátis e se apaga sozinha em 1 hora:
   o ImgBB (se tiver chave) e, se ele falhar, o Litterbox, que não precisa de chave.
3. Cria um "contêiner" com o link da foto e a legenda (POST /{id}/media).
4. Publica o contêiner (POST /{id}/media_publish).
5. Busca o link do post para mandar de volta no WhatsApp.

O story segue o mesmo caminho, com media_type=STORIES e sem legenda (o story
não mostra legenda: o texto vai desenhado na arte, feita em app/imagem.py).
"""

import time

import httpx

from .imagem import preparar_carrossel, preparar_para_instagram


MAX_CARROSSEL = 10  # limite do Instagram


class ErroInstagram(RuntimeError):
    pass


class HospedagemImgBB:
    URL = "https://api.imgbb.com/1/upload"

    def __init__(self, chave: str, http: httpx.Client | None = None, expira_em_segundos: int = 3600):
        if not chave:
            raise ErroInstagram("Falta IMGBB_API_KEY no .env (crie em api.imgbb.com).")
        self.chave = chave
        self.http = http or httpx.Client(timeout=60)
        self.expira = expira_em_segundos

    def enviar(self, jpeg: bytes) -> str:
        # Envia como arquivo (formulário "multipart"), do jeito do exemplo oficial do ImgBB.
        r = self.http.post(
            self.URL,
            params={"key": self.chave, "expiration": self.expira},
            files={"image": ("foto.jpg", jpeg, "image/jpeg")},
        )
        if r.status_code != 200:
            try:
                motivo = r.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                motivo = r.text[:200]
            raise ErroInstagram(f"ImgBB recusou a foto ({r.status_code}): {motivo}")
        return r.json()["data"]["url"]


class HospedagemLitterbox:
    """Hospedagem temporária grátis, sem chave (litterbox.catbox.moe)."""

    URL = "https://litterbox.catbox.moe/resources/internals/api.php"

    def __init__(self, http: httpx.Client | None = None, duracao: str = "1h"):
        self.http = http or httpx.Client(timeout=60)
        self.duracao = duracao

    def enviar(self, jpeg: bytes) -> str:
        r = self.http.post(
            self.URL,
            data={"reqtype": "fileupload", "time": self.duracao},
            files={"fileToUpload": ("foto.jpg", jpeg, "image/jpeg")},
        )
        link = r.text.strip()
        if r.status_code != 200 or not link.startswith("https://"):
            raise ErroInstagram(f"Litterbox recusou a foto ({r.status_code}): {link[:200]}")
        return link


class HospedagemComReserva:
    """Tenta cada hospedagem em ordem; se uma falhar (ex.: fora do ar), usa a próxima."""

    def __init__(self, hospedagens: list):
        self.hospedagens = hospedagens

    def enviar(self, jpeg: bytes) -> str:
        erros = []
        for hospedagem in self.hospedagens:
            try:
                return hospedagem.enviar(jpeg)
            except (ErroInstagram, httpx.HTTPError) as erro:
                erros.append(str(erro))
        raise ErroInstagram("Nenhuma hospedagem aceitou a foto: " + " | ".join(erros))


def criar_hospedagem(chave_imgbb: str = "") -> HospedagemComReserva:
    """ImgBB primeiro (se tiver chave no .env) e o Litterbox como reserva."""
    lista = [HospedagemImgBB(chave_imgbb)] if chave_imgbb else []
    return HospedagemComReserva(lista + [HospedagemLitterbox()])


# Dicas para os erros mais comuns da Meta (código ou subcódigo -> o que fazer).
DICAS_DE_ERRO = {
    190: "o token venceu ou foi invalidado (ex.: troca de senha). Gere outro no painel da Meta.",
    200: "a Meta bloqueou o acesso: confira avisos no painel do app (developers.facebook.com)"
         " e se a conta do Instagram pede alguma verificação no app.",
    4: "limite de chamadas atingido. Espere um pouco e tente de novo.",
    9: "limite de postagens atingido. Espere algumas horas.",
    2207050: "a conta do Instagram está restrita. Abra o app do Instagram nessa conta e veja o aviso.",
}


def _explicar_erro(erro: dict, texto: str) -> str:
    """Monta uma mensagem com o motivo, os códigos (para pesquisar) e uma dica, se houver."""
    mensagem = erro.get("message") or texto[:200]
    codigo, subcodigo = erro.get("code"), erro.get("error_subcode")
    codigos = ", ".join(f"{nome} {valor}" for nome, valor in (("código", codigo), ("subcódigo", subcodigo)) if valor)
    resposta = f"Instagram: {mensagem}" + (f" ({codigos})" if codigos else "")
    dica = DICAS_DE_ERRO.get(subcodigo) or DICAS_DE_ERRO.get(codigo)
    return resposta + (f". Dica: {dica}" if dica else "")


class PublicadorInstagram:
    def __init__(self, token: str, hospedagem, usuario_id: str = "", versao_api: str = "",
                 http: httpx.Client | None = None, espera_entre_checagens: float = 2,
                 formato_foto: str = "desfocado"):
        if not token:
            raise ErroInstagram("Falta INSTAGRAM_TOKEN no .env.")
        self.token = token
        self.formato_foto = formato_foto
        self.hospedagem = hospedagem
        self.http = http or httpx.Client(timeout=60)
        self.token_do_facebook = token.startswith("EAA")
        host = "graph.facebook.com" if self.token_do_facebook else "graph.instagram.com"
        versao = versao_api.strip("/")
        self.base = f"https://{host}" + (f"/{versao}" if versao else "")
        self.espera = espera_entre_checagens
        self.usuario_id = usuario_id
        if not self.usuario_id:
            self.usuario_id = self.quem_sou_eu()["user_id"]

    # ------------------------------------------------------------------
    def _chamar(self, metodo: str, caminho: str, **params) -> dict:
        params["access_token"] = self.token
        r = self.http.request(metodo, f"{self.base}/{caminho}", params=params)
        corpo = r.json() if r.content else {}
        if r.status_code != 200 or "error" in corpo:
            raise ErroInstagram(_explicar_erro(corpo.get("error", {}), r.text))
        return corpo

    def quem_sou_eu(self) -> dict:
        """Confere o token e descobre o id e o @ da conta: {"user_id": ..., "username": ...}."""
        if not self.token_do_facebook:
            return self._chamar("GET", "me", fields="user_id,username")

        if self.usuario_id:
            conta = self._chamar("GET", self.usuario_id, fields="id,username")
            return {"user_id": conta["id"], "username": conta.get("username")}

        # Token do Facebook: procura a conta do Instagram ligada às páginas do token.
        paginas = self._chamar("GET", "me/accounts", fields="instagram_business_account{id,username}")
        for pagina in paginas.get("data", []):
            conta = pagina.get("instagram_business_account")
            if conta:
                return {"user_id": conta["id"], "username": conta.get("username")}
        raise ErroInstagram(
            "O token funciona, mas não achei sozinho a conta do Instagram. Coloque o ID da conta"
            " em INSTAGRAM_USUARIO_ID no .env (ele aparece no painel da Meta, junto da conta)."
        )

    def publicar(self, imagem_caminho: str, texto: str) -> str:
        with open(imagem_caminho, "rb") as f:
            jpeg = preparar_para_instagram(f.read(), self.formato_foto)
        return self._publicar_conteiner(image_url=self.hospedagem.enviar(jpeg), caption=texto)

    def publicar_carrossel(self, imagens: list[str], texto: str) -> str:
        """Posta várias fotos num post só (carrossel, até 10)."""
        fotos = []
        for caminho in imagens[:MAX_CARROSSEL]:
            with open(caminho, "rb") as f:
                fotos.append(f.read())
        filhos = []
        for jpeg in preparar_carrossel(fotos, self.formato_foto):
            item = self._chamar("POST", f"{self.usuario_id}/media",
                                image_url=self.hospedagem.enviar(jpeg), is_carousel_item="true")["id"]
            self._esperar_ficar_pronto(item)
            filhos.append(item)
        return self._publicar_conteiner(media_type="CAROUSEL", children=",".join(filhos), caption=texto)

    def publicar_story(self, imagem_caminho: str) -> str:
        with open(imagem_caminho, "rb") as f:
            jpeg = f.read()  # a arte do story já sai pronta (JPEG 1080x1920)
        try:
            link = self._publicar_conteiner(image_url=self.hospedagem.enviar(jpeg), media_type="STORIES")
        except ErroInstagram as erro:
            # A Meta diz que story pela API é só para conta Comercial; conta Criador costuma falhar aqui.
            raise ErroInstagram(f"{erro}. Se a conta do Instagram for do tipo Criador, mude para"
                                " Comercial (Configurações > Tipo de conta e ferramentas)") from erro
        return link if link.startswith("https://") else "Story publicado (fica no ar por 24 h)"

    def legendas_antigas(self, limite: int = 20) -> list[str]:
        """Lê as legendas dos últimos posts da conta, já sem as hashtags do final."""
        posts = self._chamar("GET", f"{self.usuario_id}/media", fields="caption", limit=limite)
        legendas = []
        for post in posts.get("data", []):
            texto = tirar_hashtags_do_fim(post.get("caption") or "")
            if len(texto) >= 15:  # ignora posts sem legenda ou só com emoji
                legendas.append(texto)
        return legendas

    def _publicar_conteiner(self, **campos) -> str:
        conteiner = self._chamar("POST", f"{self.usuario_id}/media", **campos)["id"]
        self._esperar_ficar_pronto(conteiner)
        post = self._chamar("POST", f"{self.usuario_id}/media_publish", creation_id=conteiner)["id"]

        try:
            return self._chamar("GET", post, fields="permalink")["permalink"]
        except (ErroInstagram, KeyError):
            return f"Post publicado (id {post})"

    def _esperar_ficar_pronto(self, conteiner: str, tentativas: int = 10):
        """O Instagram processa a foto antes de deixar publicar. Normalmente é rápido."""
        for _ in range(tentativas):
            status = self._chamar("GET", conteiner, fields="status_code").get("status_code")
            if status in (None, "FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise ErroInstagram(f"O Instagram não conseguiu processar a foto ({status}).")
            time.sleep(self.espera)
        raise ErroInstagram("O Instagram demorou demais para processar a foto. Tente de novo.")


def tirar_hashtags_do_fim(legenda: str) -> str:
    """Tira o bloco de hashtags do fim da legenda (a IA já cuida das hashtags à parte)."""
    linhas = legenda.strip().splitlines()
    while linhas and all(p.startswith("#") or p in {".", "-", "•"} for p in linhas[-1].split()):
        linhas.pop()  # linha só com hashtags (ou vazia)
    if linhas:
        palavras = linhas[-1].split()
        while palavras and palavras[-1].startswith("#"):
            palavras.pop()
        linhas[-1] = " ".join(palavras)
    return "\n".join(linhas).strip()
