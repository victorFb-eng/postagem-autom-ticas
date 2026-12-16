"""Posta no Instagram (API do Instagram com login do Instagram).

Como funciona:
1. A foto é preparada (JPEG, proporção certa) em app/imagem.py.
2. A API do Instagram não recebe o arquivo: ela pede um LINK público da foto.
   Então a foto vai para o ImgBB (hospedagem grátis) e se apaga sozinha em 1 hora.
3. Cria um "contêiner" com o link da foto e a legenda (POST /{id}/media).
4. Publica o contêiner (POST /{id}/media_publish).
5. Busca o link do post para mandar de volta no WhatsApp.
"""

import base64
import time

import httpx

from .imagem import preparar_para_instagram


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
        r = self.http.post(
            self.URL,
            params={"key": self.chave, "expiration": self.expira},
            data={"image": base64.b64encode(jpeg).decode()},
        )
        if r.status_code != 200:
            raise ErroInstagram(f"ImgBB recusou a foto ({r.status_code}): {r.text[:200]}")
        return r.json()["data"]["url"]


class PublicadorInstagram:
    def __init__(self, token: str, hospedagem, usuario_id: str = "", versao_api: str = "",
                 http: httpx.Client | None = None, espera_entre_checagens: float = 2):
        if not token:
            raise ErroInstagram("Falta INSTAGRAM_TOKEN no .env.")
        self.token = token
        self.hospedagem = hospedagem
        self.http = http or httpx.Client(timeout=60)
        versao = versao_api.strip("/")
        self.base = "https://graph.instagram.com" + (f"/{versao}" if versao else "")
        self.espera = espera_entre_checagens
        self.usuario_id = usuario_id or self.quem_sou_eu()["user_id"]

    # ------------------------------------------------------------------
    def _chamar(self, metodo: str, caminho: str, **params) -> dict:
        params["access_token"] = self.token
        r = self.http.request(metodo, f"{self.base}/{caminho}", params=params)
        corpo = r.json() if r.content else {}
        if r.status_code != 200 or "error" in corpo:
            erro = corpo.get("error", {})
            raise ErroInstagram(f"Instagram: {erro.get('message', r.text[:200])}")
        return corpo

    def quem_sou_eu(self) -> dict:
        """Confere o token e descobre o id e o @ da conta."""
        return self._chamar("GET", "me", fields="user_id,username")

    def publicar(self, imagem_caminho: str, texto: str) -> str:
        with open(imagem_caminho, "rb") as f:
            jpeg = preparar_para_instagram(f.read())
        link_da_foto = self.hospedagem.enviar(jpeg)

        conteiner = self._chamar("POST", f"{self.usuario_id}/media",
                                 image_url=link_da_foto, caption=texto)["id"]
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
