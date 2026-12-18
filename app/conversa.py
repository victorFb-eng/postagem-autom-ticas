"""A conversa com o lojista.

Funciona igual para o simulador e para o WhatsApp de verdade: recebe uma
mensagem (texto e/ou imagem) e devolve a lista de respostas a enviar.

Etapas da conversa:
  cadastro_nome -> cadastro_ramo -> cadastro_cidade   (só na primeira vez)
  aguardando_foto -> aguardando_aprovacao -> (posta) -> aguardando_foto

As respostas são textos ou Imagem (ex.: a prévia da arte do story).
"""

import os
import uuid
from dataclasses import dataclass

from .aprendizado import montar_estilo
from .imagem import montar_story
from .banco import Banco, EstadoConversa, Loja
from .ia import Gerador
from .publicador import Publicador

APROVAR = {"1", "ok", "sim", "s", "aprovar", "aprovado", "aprovo", "posta", "postar", "pode postar", "feed"}
VER_STORY = {"4", "story", "ver story", "ver o story", "arte"}
FEED_E_STORY = {"5", "os dois", "feed e story", "feed + story", "tudo"}
SO_STORY = {"6", "so story", "só story", "so o story", "só o story"}
OUTRA = {"3", "outra", "outra legenda", "nova", "refazer"}
CANCELAR = {"0", "cancelar", "cancela", "deixa", "esquece"}
AJUSTAR = {"2", "ajustar", "ajusta", "mudar", "editar"}

MENU = (
    "*1* ✅ Aprovar e postar no feed\n"
    "*2* ✏️ Ajustar (ou já escreva o que mudar, ex.: _mais curta, sem emoji_)\n"
    "*3* 🔄 Outra legenda\n"
    "*4* 📲 Ver a arte do story\n"
    "*5* 🚀 Postar no feed + story\n"
    "*6* 📱 Postar só o story\n"
    "*0* ❌ Cancelar"
)

MENU_STORY = (
    "*5* 🚀 Postar no feed + story\n"
    "*6* 📱 Postar só o story\n"
    "*1* ✅ Só o feed\n"
    "Ou escreva o que mudar (ex.: _preço R$ 4.999_, _nome iPhone 15 Pro_)."
)

AJUDA = (
    "📸 Me mande a *foto* do produto ou serviço. Se quiser, escreva junto o preço,"
    " tamanhos ou promoção.\n\n"
    "Outros comandos:\n"
    "• *estilo* _seu texto_ → conta como você gosta das legendas"
    " (ex.: _estilo sem emoji, tom divertido_)\n"
    "• *ajuda* → mostra esta mensagem"
)


@dataclass
class Imagem:
    """Uma resposta com imagem (o WhatsApp manda como foto, com a legenda embaixo)."""
    caminho: str
    legenda: str = ""


@dataclass
class Mensagem:
    telefone: str
    texto: str = ""
    imagem: bytes | None = None
    tipo_imagem: str | None = None  # ex.: "image/jpeg"


class Conversa:
    def __init__(self, banco: Banco, gerador: Gerador, publicador: Publicador,
                 pasta_imagens: str = "dados/imagens"):
        self.banco = banco
        self.gerador = gerador
        self.publicador = publicador
        self.pasta_imagens = pasta_imagens

    # ------------------------------------------------------------------
    def receber(self, msg: Mensagem) -> list:
        texto = (msg.texto or "").strip()
        comando = texto.lower().rstrip("!. ")
        loja = self.banco.buscar_loja(msg.telefone)
        estado = self.banco.buscar_estado(msg.telefone)

        # Primeira vez: cadastro rápido.
        if loja is None:
            self.banco.salvar_loja(Loja(telefone=msg.telefone))
            estado = EstadoConversa(etapa="cadastro_nome")
            self.banco.salvar_estado(msg.telefone, estado)
            return ["Oi! 👋 Eu crio as legendas e posto no Instagram pra você.\n\n"
                    "Antes, me conta: qual o *nome da sua loja*?"]
        if estado.etapa.startswith("cadastro_"):
            return self._cadastro(loja, estado, texto)

        if comando in {"ajuda", "menu", "oi", "olá", "ola"} and msg.imagem is None:
            return [AJUDA]
        if comando.startswith("estilo ") and msg.imagem is None:
            loja.observacoes = (loja.observacoes + "\n" + texto[7:].strip()).strip()
            self.banco.salvar_loja(loja)
            return ["Anotado! 📝 Vou seguir isso nas próximas legendas."]

        # Foto nova: começa (ou recomeça) uma legenda.
        if msg.imagem is not None:
            if estado.etapa == "aguardando_aprovacao" and estado.legenda_atual:
                if estado.link_feed:  # feed já postado, o story é que ficou para trás
                    self.banco.registrar(msg.telefone, estado.legenda_atual, "aprovada")
                else:
                    self.banco.registrar(msg.telefone, estado.legenda_atual, "rejeitada", "trocou a foto")
            estado = EstadoConversa(
                etapa="aguardando_aprovacao",
                imagem_caminho=self._salvar_imagem(msg.imagem, msg.tipo_imagem),
                imagem_tipo=msg.tipo_imagem or "image/jpeg",
                texto_do_lojista=texto,
            )
            return self._gerar_e_mostrar(loja, estado)

        if estado.etapa == "aguardando_aprovacao":
            return self._responder_aprovacao(loja, estado, texto, comando)

        return [AJUDA]

    # ------------------------------------------------------------------
    def _cadastro(self, loja: Loja, estado: EstadoConversa, texto: str) -> list[str]:
        if not texto:
            return ["Me responde em texto, por favor 🙂"]
        if estado.etapa == "cadastro_nome":
            loja.nome = texto
            estado.etapa = "cadastro_ramo"
            resposta = "Legal! E qual o *ramo*? (ex.: roupas femininas, manicure, assistência de celular)"
        elif estado.etapa == "cadastro_ramo":
            loja.ramo = texto
            estado.etapa = "cadastro_cidade"
            resposta = "E em qual *cidade* fica? (uso para escolher hashtags locais)"
        else:
            loja.cidade = texto
            estado.etapa = "aguardando_foto"
            resposta = f"Pronto, *{loja.nome}* cadastrada! ✅\n\n{AJUDA}"
        self.banco.salvar_loja(loja)
        self.banco.salvar_estado(loja.telefone, estado)
        return [resposta]

    def _responder_aprovacao(self, loja, estado, texto, comando) -> list[str]:
        legenda = estado.legenda_atual

        if comando in APROVAR:
            return self._postar(loja, estado, feed=True, story=False)
        if comando in FEED_E_STORY:
            return self._postar(loja, estado, feed=True, story=True)
        if comando in SO_STORY:
            return self._postar(loja, estado, feed=False, story=True)
        if comando in VER_STORY:
            try:
                caminho = self._arte_story(loja, estado)
            except Exception as erro:
                return [f"⚠️ Não consegui montar a arte do story ({erro})."]
            return [Imagem(caminho, "Prévia do story 📲"), MENU_STORY]

        if comando in CANCELAR:
            if estado.link_feed:  # o feed já foi; desiste só do story
                self.banco.registrar(loja.telefone, legenda, "aprovada")
                self.banco.salvar_estado(loja.telefone, EstadoConversa())
                return ["Ok, ficou só no feed ✅. Quando quiser, manda outra foto 📸"]
            self.banco.registrar(loja.telefone, legenda, "rejeitada", "cancelou")
            self.banco.salvar_estado(loja.telefone, EstadoConversa())
            return ["Cancelado. Quando quiser, manda outra foto 📸"]

        if comando in OUTRA:
            self.banco.registrar(loja.telefone, legenda, "rejeitada", "pediu outra")
            estado.ajustes_pedidos = []
            return self._gerar_e_mostrar(loja, estado, nova_abordagem=True)

        if comando in AJUSTAR:
            return ["O que você quer mudar? Ex.: _mais curta_, _sem emoji_, _fala do parcelamento_"]

        # Qualquer outro texto é um pedido de ajuste.
        self.banco.registrar(loja.telefone, legenda, "ajuste", texto)
        estado.ajustes_pedidos.append(texto)
        return self._gerar_e_mostrar(loja, estado, nova_abordagem=False)

    def _postar(self, loja, estado, feed: bool, story: bool) -> list[str]:
        """Posta no feed e/ou no story. Se algo falhar, guarda a legenda para tentar de novo."""
        if feed and not estado.link_feed:
            try:
                estado.link_feed = self.publicador.publicar(estado.imagem_caminho, formatar_post(estado.legenda_atual))
            except Exception as erro:  # não perde a legenda se a postagem falhar
                opcao = "5" if story else "1"
                return [f"⚠️ Não consegui postar agora ({erro}). Responda *{opcao}* para tentar de novo."]
            self.banco.salvar_estado(loja.telefone, estado)

        links = []
        if estado.link_feed and (feed or story):
            links.append(estado.link_feed if not story else f"Feed: {estado.link_feed}")
        if story:
            try:
                link_story = self.publicador.publicar_story(self._arte_story(loja, estado))
            except Exception as erro:
                if estado.link_feed:
                    return [f"Feed postado ✅\n{estado.link_feed}\n\n⚠️ Mas o story falhou ({erro}).\n"
                            "Responda *6* para tentar o story de novo, ou *0* para deixar só o feed."]
                return [f"⚠️ Não consegui postar o story ({erro}). Responda *6* para tentar de novo."]
            links.append(f"Story: {link_story}" if estado.link_feed else link_story)

        self.banco.registrar(loja.telefone, estado.legenda_atual, "aprovada")
        self.banco.salvar_estado(loja.telefone, EstadoConversa())
        return ["Postado! ✅\n" + "\n".join(links) + "\n\nQuando quiser, é só mandar a próxima foto 📸"]

    def _arte_story(self, loja, estado) -> str:
        """Monta a arte do story a partir da foto e da legenda atual; devolve o caminho do JPEG."""
        legenda = estado.legenda_atual
        with open(estado.imagem_caminho, "rb") as f:
            arte = montar_story(
                f.read(),
                titulo=legenda.get("titulo_story") or legenda.get("produto", ""),
                preco=legenda.get("preco", ""),
                assinatura=loja.nome,
            )
        caminho = os.path.splitext(estado.imagem_caminho)[0] + "_story.jpg"
        with open(caminho, "wb") as f:
            f.write(arte)
        return caminho

    def _gerar_e_mostrar(self, loja, estado, nova_abordagem: bool = False) -> list[str]:
        with open(estado.imagem_caminho, "rb") as f:
            imagem = f.read()
        anterior = estado.legenda_atual if (estado.ajustes_pedidos or nova_abordagem) else None
        try:
            legenda = self.gerador.gerar(
                imagem=imagem,
                tipo_imagem=estado.imagem_tipo,
                loja=loja,
                estilo=montar_estilo(self.banco, loja),
                texto_do_lojista=estado.texto_do_lojista,
                legenda_anterior=anterior,
                ajustes=estado.ajustes_pedidos if not nova_abordagem else [],
            )
        except Exception as erro:
            self.banco.salvar_estado(loja.telefone, estado)
            return [f"⚠️ Deu um problema ao criar a legenda ({erro}). Tente mandar de novo."]
        estado.legenda_atual = legenda
        self.banco.salvar_estado(loja.telefone, estado)
        return [f"Identifiquei: *{legenda['produto']}*\n\n{formatar_post(legenda)}", MENU]

    def _salvar_imagem(self, imagem: bytes, tipo: str | None) -> str:
        os.makedirs(self.pasta_imagens, exist_ok=True)
        extensao = {"image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}.get(tipo or "", ".jpg")
        caminho = os.path.join(self.pasta_imagens, uuid.uuid4().hex + extensao)
        with open(caminho, "wb") as f:
            f.write(imagem)
        return caminho


def formatar_post(legenda: dict) -> str:
    return f"{legenda['legenda']}\n\n{' '.join(legenda['hashtags'])}"
