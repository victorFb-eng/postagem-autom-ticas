"""A conversa com o lojista.

Funciona igual para o simulador e para o WhatsApp de verdade: recebe uma
mensagem (texto e/ou imagem) e devolve a lista de respostas a enviar.

Etapas da conversa:
  cadastro_nome -> cadastro_ramo -> cadastro_cidade   (só na primeira vez)
  aguardando_foto -> aguardando_aprovacao -> (posta) -> aguardando_foto

As respostas são textos ou Imagem (ex.: a prévia da arte do story).
"""

import mimetypes
import os
import uuid
from dataclasses import dataclass, field

from .aprendizado import montar_estilo
from .arte import aplicar, completar, cor_valida, interpretar_simples
from .imagem import MODELOS_STORY, cor_principal, montar_story, preparar_logo
from .banco import Banco, EstadoConversa, Loja
from .ia import Gerador
from .publicador import Publicador

MAX_FOTOS = 10  # o Instagram aceita até 10 fotos num carrossel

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
    "✏️ Ou escreva o que mudar na arte: _logo maior_, _logo à direita_, _texto em cima_,"
    " _letra menor_, _tira o preço_, _preço R$ 30_... Eu guardo para as próximas.\n"
    "Para mudar a legenda, comece com *legenda* (ex.: _legenda mais curta_).\n"
    "*0* ❌ Cancelar"
)

AJUDA = (
    "📸 Me mande a *foto* do produto ou serviço. Se quiser, escreva junto o preço,"
    " tamanhos ou promoção.\n\n"
    "Outros comandos:\n"
    "• *estilo* _seu texto_ → conta como você gosta das legendas"
    " (ex.: _estilo sem emoji, tom divertido_)\n"
    "• *logo* → manda a logo da loja para usar no story\n"
    "• *cor* _rosa_ ou _#E91E63_ → fixa a cor da etiqueta do story; *cor auto* combina com cada foto\n"
    "• *story simples*, *story limpo* ou *story completo* → muda o modelo da arte do story\n"
    "• *arte* _pedido_ → ajusta a arte do story (ex.: _arte logo maior_); *arte padrão* desfaz tudo\n"
    "• *exemplo* → manda uma arte que você já fez e eu faço as próximas parecidas\n"
    "• *importar legendas* → leio as legendas antigas do seu Instagram para escrever do seu jeito\n"
    "• *ajuda* → mostra esta mensagem"
)


PEDIR_LOGO = (
    "Me manda a logo 🎨\n\n"
    "O ideal é um *PNG com fundo transparente*, enviado como *documento*"
    " (📎 > Documento), porque como foto o WhatsApp tira a transparência.\n"
    "Se só tiver a logo em foto com fundo branco, pode mandar assim mesmo que eu tiro o fundo."
)

PEDIR_EXEMPLO = (
    "Me manda o print de um *story ou post que a sua loja já fez e gosta* 🖼️\n"
    "Eu olho onde ficam a logo e o texto, as cores e os tamanhos, e faço as próximas artes parecidas.\n"
    "Fica *parecido*, não idêntico: a fonte exata e enfeites (figurinhas, desenhos) eu não copio."
)

CORES = {
    "rosa": "#E91E63", "pink": "#E91E63", "vermelho": "#E53935", "laranja": "#FB8C00",
    "amarelo": "#FFD400", "verde": "#43A047", "azul": "#1E88E5", "roxo": "#8E24AA",
    "lilás": "#B39DDB", "lilas": "#B39DDB", "preto": "#111111", "branco": "#FFFFFF",
    "dourado": "#C9A227", "marrom": "#6D4C41", "cinza": "#757575",
}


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
    # Outras fotos mandadas junto (álbum ou várias seguidas): viram carrossel.
    mais_imagens: list[tuple[bytes, str]] = field(default_factory=list)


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

        # Identidade visual: logo e cor da marca.
        if msg.imagem is None and comando == "exemplo":
            estado.esperando_exemplo = True
            self.banco.salvar_estado(msg.telefone, estado)
            return [PEDIR_EXEMPLO]
        if msg.imagem is not None and (estado.esperando_exemplo or comando == "exemplo"):
            return self._copiar_exemplo(loja, estado, msg.imagem, msg.tipo_imagem or "image/jpeg")
        if msg.imagem is None and comando == "logo":
            estado.esperando_logo = True
            self.banco.salvar_estado(msg.telefone, estado)
            return [PEDIR_LOGO]
        if msg.imagem is not None and (estado.esperando_logo or comando == "logo"):
            return self._salvar_logo(loja, estado, msg.imagem)
        if msg.imagem is None and comando in {"tirar logo", "remover logo", "sem logo"}:
            loja.logo_caminho = ""
            self.banco.salvar_loja(loja)
            return ["Logo removida. O story volta a mostrar o nome da loja."]
        if msg.imagem is None and (comando == "cor" or comando.startswith("cor ")):
            return [self._mudar_cor(loja, comando[4:].strip())]
        if msg.imagem is None and comando.startswith("story ") and comando[6:].strip() in MODELOS_STORY:
            loja.modelo_story = comando[6:].strip()
            self.banco.salvar_loja(loja)
            resposta = [f"Pronto! O story agora usa o modelo *{loja.modelo_story}* ✅"]
            if estado.etapa == "aguardando_aprovacao" and estado.legenda_atual:
                estado.editando_arte = True
                self.banco.salvar_estado(msg.telefone, estado)
                try:
                    resposta += [Imagem(self._arte_story(loja, estado), "Prévia do story 📲"), MENU_STORY]
                except Exception:
                    pass
            return resposta
        if msg.imagem is None and comando in {"arte padrão", "arte padrao", "resetar arte"}:
            loja.ajustes_story = {}
            self.banco.salvar_loja(loja)
            return ["Pronto, a arte do story voltou ao padrão ✅"]
        if msg.imagem is None and comando.startswith("arte "):
            return self._ajustar_arte(loja, estado, texto[5:].strip())
        if msg.imagem is None and comando in {"importar legendas", "importar", "aprender legendas"}:
            return [self._importar_legendas(loja)]

        # Foto nova: começa (ou recomeça) uma legenda.
        if msg.imagem is not None:
            if estado.etapa == "aguardando_aprovacao" and estado.legenda_atual:
                if estado.link_feed:  # feed já postado, o story é que ficou para trás
                    self.banco.registrar(msg.telefone, estado.legenda_atual, "aprovada")
                else:
                    self.banco.registrar(msg.telefone, estado.legenda_atual, "rejeitada", "trocou a foto")
            extras = msg.mais_imagens[: MAX_FOTOS - 1]
            estado = EstadoConversa(
                etapa="aguardando_aprovacao",
                imagem_caminho=self._salvar_imagem(msg.imagem, msg.tipo_imagem),
                imagem_tipo=msg.tipo_imagem or "image/jpeg",
                texto_do_lojista=texto,
                mais_imagens=[self._salvar_imagem(dados, tipo) for dados, tipo in extras],
            )
            respostas = self._gerar_e_mostrar(loja, estado)
            if len(msg.mais_imagens) > len(extras):
                respostas.insert(0, f"⚠️ O Instagram aceita até {MAX_FOTOS} fotos por carrossel. "
                                    f"Usei as {MAX_FOTOS} primeiras.")
            return respostas

        if estado.etapa == "aguardando_aprovacao":
            return self._responder_aprovacao(loja, estado, texto, comando)

        return [AJUDA]

    def juntar_fotos(self, msg: Mensagem) -> bool:
        """Se esta foto deve esperar outras para virar carrossel.

        Não espera quando a foto é a logo ou um exemplo de arte: esses vão na hora.
        """
        if msg.imagem is None:
            return False
        estado = self.banco.buscar_estado(msg.telefone)
        comando = (msg.texto or "").strip().lower()
        return not (estado.esperando_logo or estado.esperando_exemplo or comando in ("logo", "exemplo"))

    def aviso_de_espera(self, msg: Mensagem) -> str | None:
        """O "aguarde" certo para mandar antes de processar uma imagem (ou None)."""
        if msg.imagem is None:
            return None
        estado = self.banco.buscar_estado(msg.telefone)
        comando = (msg.texto or "").strip().lower()
        if estado.esperando_exemplo or comando == "exemplo":
            return "⏳ Analisando o seu exemplo..."
        if estado.esperando_logo or comando == "logo":
            return None  # salvar a logo é rápido
        if msg.mais_imagens:
            total = min(len(msg.mais_imagens) + 1, MAX_FOTOS)
            return f"⏳ Recebi {total} fotos! Criando a legenda do carrossel..."
        return "⏳ Criando a legenda..."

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
            # Se o Instagram já tem posts, aprende o jeito da loja desde o primeiro post.
            importadas = self._legendas_do_instagram()
            if importadas:
                self.banco.importar_legendas(loja.telefone, importadas)
                resposta += (f"\n\n📚 Li {len(importadas)} legendas do seu Instagram."
                             " Vou escrever no mesmo jeito que você já escreve.")
        self.banco.salvar_loja(loja)
        self.banco.salvar_estado(loja.telefone, estado)
        return [resposta]

    def _responder_aprovacao(self, loja, estado, texto, comando) -> list[str]:
        legenda = estado.legenda_atual

        if legenda is None:  # a legenda não chegou a ser criada (ex.: limite da IA)
            if comando in CANCELAR:
                self.banco.salvar_estado(loja.telefone, EstadoConversa())
                return ["Cancelado. Quando quiser, manda outra foto 📸"]
            return self._gerar_e_mostrar(loja, estado)  # qualquer resposta tenta de novo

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
            estado.editando_arte = True
            self.banco.salvar_estado(loja.telefone, estado)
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

        # Depois da prévia do story, texto livre é ajuste da arte ("legenda ..." muda a legenda).
        if estado.editando_arte and not comando.startswith("legenda") and comando not in AJUSTAR:
            return self._ajustar_arte(loja, estado, texto)
        if comando.startswith("legenda "):
            texto = texto[8:].strip()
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
                texto = formatar_post(estado.legenda_atual)
                if estado.mais_imagens:
                    estado.link_feed = self.publicador.publicar_carrossel(
                        [estado.imagem_caminho, *estado.mais_imagens], texto)
                else:
                    estado.link_feed = self.publicador.publicar(estado.imagem_caminho, texto)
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

    def _salvar_logo(self, loja, estado, dados: bytes) -> list:
        try:
            logo = preparar_logo(dados)
        except Exception as erro:
            return [f"⚠️ Não consegui abrir essa logo ({erro}). Manda em PNG ou JPG?"]
        pasta = os.path.join(self.pasta_imagens, "logos")
        os.makedirs(pasta, exist_ok=True)
        loja.logo_caminho = os.path.join(pasta, f"{loja.telefone}.png")
        with open(loja.logo_caminho, "wb") as f:
            f.write(logo)
        loja.cor_marca = cor_principal(logo) or loja.cor_marca
        self.banco.salvar_loja(loja)
        estado.esperando_logo = False
        self.banco.salvar_estado(loja.telefone, estado)

        cor = f"Cor da marca: *{loja.cor_marca}*" if loja.cor_marca else "Não achei uma cor marcante na logo"
        texto = (f"Logo salva ✅ {cor}.\n"
                 "A etiqueta do preço combina com a cor de cada foto. Para usar sempre a cor da marca:"
                 f" _cor {loja.cor_marca or '#E91E63'}_. Para tirar a logo: _tirar logo_.")
        if estado.etapa == "aguardando_aprovacao" and estado.legenda_atual:
            try:  # já tem um post esperando: mostra o story com a logo nova
                return [texto, Imagem(self._arte_story(loja, estado), "Story com a sua logo 📲"), MENU_STORY]
            except Exception:
                pass
        return [texto + "\n\nNa próxima foto, responda *4* para ver o story com a logo."]

    def _copiar_exemplo(self, loja, estado, imagem: bytes, tipo: str) -> list:
        """A IA olha uma arte que a loja já fez e copia o layout para os botões da arte."""
        estado.esperando_exemplo = False
        self.banco.salvar_estado(loja.telefone, estado)
        try:
            mudancas = self.gerador.copiar_arte(imagem, tipo)
        except Exception as erro:
            return [f"⚠️ Não consegui analisar o exemplo ({erro}). Tente mandar de novo com *exemplo*."]
        if not mudancas.get("entendeu"):
            return [(mudancas.get("resposta") or "Não consegui entender o layout dessa imagem 🤔")
                    + "\nSe quiser tentar outra, mande *exemplo* de novo."]
        # O exemplo substitui os ajustes antigos (começa do padrão), e as cores ficam as do exemplo.
        loja.ajustes_story = {"etiqueta_auto": False} if cor_valida(mudancas.get("cor_etiqueta")) else {}
        if not mudancas.get("mostrar_titulo", True) and not mudancas.get("mostrar_preco", True):
            loja.modelo_story = "limpo"
        mudancas = {k: v for k, v in mudancas.items() if k not in ("titulo", "preco")}
        return self._aplicar_ajustes_arte(loja, estado, mudancas,
                                          fim="Se algo ficou diferente, é só me dizer (ex.: _logo maior_).")

    def _ajustar_arte(self, loja, estado, pedido: str) -> list:
        """A IA traduz o pedido em mudanças nos "botões" da arte; elas ficam salvas para a loja."""
        atual = completar(loja.ajustes_story)
        legenda = estado.legenda_atual or {}
        contexto = {**atual, "titulo": legenda.get("titulo_story") or legenda.get("produto", ""),
                    "preco": legenda.get("preco", "")}
        try:
            mudancas = self.gerador.ajustar_arte(pedido, contexto)
        except Exception:
            mudancas = interpretar_simples(pedido, atual)  # sem IA: entende o básico
        if not mudancas.get("entendeu"):
            return [mudancas.get("resposta") or "Não entendi o que mudar na arte 🤔"]
        return self._aplicar_ajustes_arte(loja, estado, mudancas)

    def _aplicar_ajustes_arte(self, loja, estado, mudancas: dict, fim: str = "") -> list:
        """Salva as mudanças nos botões da arte e mostra a prévia, se houver um post esperando."""
        atual = completar(loja.ajustes_story)
        loja.ajustes_story = {k: v for k, v in aplicar(atual, mudancas).items() if v != completar({})[k]}
        if cor_valida(mudancas.get("cor_etiqueta")):
            loja.cor_marca = cor_valida(mudancas["cor_etiqueta"])
            if not mudancas.get("etiqueta_auto"):  # cor escolhida à mão: para de mudar sozinha
                loja.ajustes_story["etiqueta_auto"] = False
        avisos = []
        if loja.modelo_story == "completo":
            loja.modelo_story = "simples"  # os ajustes valem nos modelos simples e limpo
            avisos.append("Mudei para o modelo *simples*, que é o que aceita esses ajustes.")
        elif loja.modelo_story == "limpo" and (mudancas.get("mostrar_titulo") or mudancas.get("mostrar_preco")):
            loja.modelo_story = "simples"
        self.banco.salvar_loja(loja)

        # Nome e preço trocados valem só para este post.
        if estado.legenda_atual:
            if mudancas.get("titulo"):
                estado.legenda_atual["titulo_story"] = mudancas["titulo"]
            if mudancas.get("preco"):
                estado.legenda_atual["preco"] = mudancas["preco"]
            self.banco.salvar_estado(loja.telefone, estado)

        resposta = [" ".join([mudancas.get("resposta") or "Feito ✅"] + avisos + ([fim] if fim else []))]
        if estado.etapa == "aguardando_aprovacao" and estado.legenda_atual:
            estado.editando_arte = True
            self.banco.salvar_estado(loja.telefone, estado)
            try:
                resposta += [Imagem(self._arte_story(loja, estado), "Prévia do story 📲"), MENU_STORY]
            except Exception as erro:
                resposta.append(f"⚠️ Não consegui montar a prévia ({erro}).")
        else:
            resposta[0] += "\nGuardei para os próximos stories 🎨"
        return resposta

    def _legendas_do_instagram(self) -> list[str]:
        try:
            return list(getattr(self.publicador, "legendas_antigas", lambda: [])())
        except Exception:
            return []

    def _importar_legendas(self, loja) -> str:
        try:
            legendas = list(getattr(self.publicador, "legendas_antigas", lambda: [])())
        except Exception as erro:
            return f"⚠️ Não consegui ler o seu Instagram ({erro})."
        if not legendas:
            return "Não achei legendas no seu Instagram para aprender 🤔 (a conta tem posts com legenda?)"
        self.banco.importar_legendas(loja.telefone, legendas)
        return (f"📚 Li {len(legendas)} legendas do seu Instagram ✅\n"
                "A partir de agora escrevo no mesmo jeito que você já escreve.")

    def _mudar_cor(self, loja, pedido: str) -> str:
        if not pedido:
            if completar(loja.ajustes_story)["etiqueta_auto"]:
                return ("A etiqueta está em *cor automática*: muda em cada post para combinar com a foto."
                        " Para fixar uma cor: _cor rosa_ ou _cor #E91E63_.")
            atual = loja.cor_marca or "amarelo (padrão)"
            return (f"A cor da etiqueta é *{atual}*. Para mudar: _cor rosa_ ou _cor #E91E63_."
                    " Para combinar com cada foto: _cor auto_.")
        if pedido.lower() in {"auto", "automatica", "automática"}:
            loja.ajustes_story = {k: v for k, v in loja.ajustes_story.items()
                                  if k not in ("etiqueta_auto", "cor_texto")}
            self.banco.salvar_loja(loja)
            return "Pronto! A etiqueta e o texto agora mudam de cor em cada post, combinando com a foto 🎨"
        cor = CORES.get(pedido.lower())
        if not cor:
            codigo = pedido.upper() if pedido.startswith("#") else "#" + pedido.upper()
            if len(codigo) == 7 and all(c in "0123456789ABCDEF" for c in codigo[1:]):
                cor = codigo
        if not cor:
            return ("Não conheço essa cor 🤔 Tente um nome (" + ", ".join(list(CORES)[:8]) + "...)"
                    " ou um código como _#E91E63_.")
        loja.cor_marca = cor
        loja.ajustes_story["etiqueta_auto"] = False  # cor fixa escolhida pela loja
        self.banco.salvar_loja(loja)
        return f"Pronto! A etiqueta do story agora é *{cor}* 🎨"

    def _arte_story(self, loja, estado) -> str:
        """Monta a arte do story a partir da foto e da legenda atual; devolve o caminho do JPEG."""
        legenda = estado.legenda_atual
        with open(estado.imagem_caminho, "rb") as f:
            arte = montar_story(
                f.read(),
                titulo=legenda.get("titulo_story") or legenda.get("produto", ""),
                preco=legenda.get("preco", ""),
                assinatura=loja.nome,
                logo=_ler(loja.logo_caminho),
                cor=loja.cor_marca,
                modelo=loja.modelo_story or "simples",
                ajustes=loja.ajustes_story,
            )
        caminho = os.path.splitext(estado.imagem_caminho)[0] + "_story.jpg"
        with open(caminho, "wb") as f:
            f.write(arte)
        return caminho

    def _gerar_e_mostrar(self, loja, estado, nova_abordagem: bool = False) -> list[str]:
        with open(estado.imagem_caminho, "rb") as f:
            imagem = f.read()
        mais_imagens = []
        for caminho in estado.mais_imagens:
            with open(caminho, "rb") as f:
                mais_imagens.append((f.read(), mimetypes.guess_type(caminho)[0] or "image/jpeg"))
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
                **({"mais_imagens": mais_imagens} if mais_imagens else {}),
            )
        except Exception as erro:
            self.banco.salvar_estado(loja.telefone, estado)
            texto_erro = str(erro)
            if "413" in texto_erro or "429" in texto_erro or "per minute" in texto_erro.lower():
                return ["⚠️ A IA gratuita chegou no limite por minuto. Espere *1 minuto* e "
                        "responda *3* para eu tentar de novo (as fotos ficam guardadas)."]
            return [f"⚠️ Deu um problema ao criar a legenda ({erro}). Tente mandar de novo."]
        estado.legenda_atual = legenda
        estado.editando_arte = False  # voltou ao menu principal: texto livre ajusta a legenda
        self.banco.salvar_estado(loja.telefone, estado)
        cabecalho = f"Identifiquei: *{legenda['produto']}*"
        if estado.mais_imagens:
            cabecalho = (f"📸 *Carrossel com {len(estado.mais_imagens) + 1} fotos* "
                         f"(o story usa a primeira)\n" + cabecalho)
        return [f"{cabecalho}\n\n{formatar_post(legenda)}", MENU]

    def _salvar_imagem(self, imagem: bytes, tipo: str | None) -> str:
        os.makedirs(self.pasta_imagens, exist_ok=True)
        extensao = {"image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}.get(tipo or "", ".jpg")
        caminho = os.path.join(self.pasta_imagens, uuid.uuid4().hex + extensao)
        with open(caminho, "wb") as f:
            f.write(imagem)
        return caminho


def formatar_post(legenda: dict) -> str:
    return f"{legenda['legenda']}\n\n{' '.join(legenda['hashtags'])}"


def _ler(caminho: str) -> bytes | None:
    """Lê um arquivo, ou devolve None se ele não existir (ex.: logo apagada)."""
    if caminho and os.path.exists(caminho):
        with open(caminho, "rb") as f:
            return f.read()
    return None
