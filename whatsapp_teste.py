"""Liga o robô num WhatsApp de verdade (conexão NÃO oficial, só para testes).

Na primeira vez aparece um QR Code no terminal: no celular, abra o WhatsApp >
Aparelhos conectados > Conectar um aparelho, e escaneie. A sessão fica salva
no arquivo whatsapp_sessao.db (não compartilhe esse arquivo com ninguém).

Uso:
  python whatsapp_teste.py            -> IA de verdade (precisa da chave no .env)
  python whatsapp_teste.py --sem-ia   -> IA falsa, para testar de graça

Quem pode falar com o robô:
  - você mesmo, no chat "Você" (conversa consigo mesmo) do número conectado
  - os números em NUMEROS_PERMITIDOS no .env
Grupos, status e conversas com outras pessoas são ignorados.
"""

import logging
import sys
import threading

from neonize.client import NewClient
from neonize.events import ConnectedEv, MessageEv
from neonize.utils.message import extract_text

from app.agrupador import AgrupadorDeFotos
from app.banco import Banco
from app.config import CAMINHO_BANCO, ESPERA_FOTOS, NUMEROS_PERMITIDOS
from app.conversa import Conversa, Imagem, Mensagem
from app.provedores import criar_gerador, criar_publicador
from app.whatsapp_nao_oficial import deve_responder, origem_do_evento, telefone_de

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("robo")
# As bibliotecas HTTP registram o endereço completo de cada chamada, e alguns
# endereços levam chaves (ex.: ?key=... do ImgBB). Para não vazar no terminal, só avisos.
for barulhento in ("httpx", "httpx2", "openai", "anthropic"):
    logging.getLogger(barulhento).setLevel(logging.WARNING)

gerador = criar_gerador(sem_ia="--sem-ia" in sys.argv)

conversa = Conversa(Banco(CAMINHO_BANCO), gerador, criar_publicador())
cliente = NewClient("whatsapp_sessao.db")

# Ids das mensagens que o próprio robô enviou. No chat "Você" elas voltam como
# mensagens "minhas"; sem isso o robô responderia a si mesmo para sempre.
enviadas_pelo_robo: set[str] = set()
chats = {}  # telefone -> conversa do WhatsApp, para responder quando as fotos terminarem de chegar
agrupador = AgrupadorDeFotos(lambda msg: processar(msg), espera=ESPERA_FOTOS)
trava = threading.RLock()  # uma mensagem por vez, para a conversa não se embaralhar

# Caractere invisível no fim de toda mensagem do robô: segunda proteção contra loop.
MARCA_DO_ROBO = "\u2063"


def enviar(chat, texto: str):
    resposta = cliente.send_message(chat, texto + MARCA_DO_ROBO)
    enviadas_pelo_robo.add(resposta.ID)


def enviar_imagem(chat, imagem: Imagem):
    resposta = cliente.send_image(chat, imagem.caminho, caption=imagem.legenda + MARCA_DO_ROBO)
    enviadas_pelo_robo.add(resposta.ID)


@cliente.event(ConnectedEv)
def ao_conectar(_: NewClient, __: ConnectedEv):
    log.info("✅ Conectado! Mande uma foto no chat 'Você' ou de um número permitido.")


@cliente.event(MessageEv)
def ao_receber(_: NewClient, evento: MessageEv):
    with trava:  # dentro da trava: garante que o id do envio já foi anotado
        if evento.Info.ID in enviadas_pelo_robo:
            return
    if extract_text(evento.Message).endswith(MARCA_DO_ROBO):
        return
    if evento.Message.imageMessage.caption.endswith(MARCA_DO_ROBO):
        return  # a prévia do story que o próprio robô mandou
    origem = origem_do_evento(evento.Info.MessageSource)
    if not deve_responder(origem, NUMEROS_PERMITIDOS):
        return

    msg = Mensagem(telefone=telefone_de(origem))
    album = evento.Message.albumMessage
    if album.ByteSize() > 0:
        # Vem um álbum: o WhatsApp avisa quantas fotos antes de mandar cada uma.
        chats[msg.telefone] = evento.Info.MessageSource.Chat
        log.info("Álbum de %s com %d fotos chegando...", msg.telefone, album.expectedImageCount)
        agrupador.esperar_album(msg.telefone, album.expectedImageCount)
        return
    imagem = evento.Message.imageMessage
    if imagem.ByteSize() > 0:
        msg.imagem = cliente.download_any(evento.Message)
        msg.tipo_imagem = (imagem.mimetype or "image/jpeg").split(";")[0]
        msg.texto = imagem.caption
    elif evento.Message.documentMessage.mimetype.startswith("image/"):
        # Imagem mandada como documento (ex.: logo em PNG, que assim mantém a transparência).
        documento = evento.Message.documentMessage
        msg.imagem = cliente.download_any(evento.Message)
        msg.tipo_imagem = documento.mimetype.split(";")[0]
        msg.texto = documento.caption
    elif evento.Message.videoMessage.ByteSize() > 0:
        enviar(evento.Info.MessageSource.Chat, "🎬 Vídeo ainda não é suportado. Por enquanto, mande uma foto.")
        return
    else:
        msg.texto = extract_text(evento.Message)
        if not msg.texto:
            return  # figurinha, áudio, reação etc.

    chat = evento.Info.MessageSource.Chat
    chats[msg.telefone] = chat
    log.info("Mensagem de %s: %s", msg.telefone, "[foto] " + msg.texto if msg.imagem else msg.texto)

    # Fotos seguidas viram carrossel: o agrupador espera alguns segundos por outras.
    with trava:
        juntar = conversa.juntar_fotos(msg)
    if juntar:
        agrupador.adicionar_foto(msg)
        return
    if msg.imagem is None and agrupador.adicionar_texto(msg):
        return  # o texto virou a descrição das fotos que estavam chegando
    agrupador.terminar(msg.telefone)  # se havia fotos guardadas, elas vão antes
    processar(msg)


def processar(msg: Mensagem):
    """Passa a mensagem (ou o grupo de fotos) para a conversa e manda as respostas."""
    chat = chats[msg.telefone]
    if msg.mais_imagens:
        log.info("Carrossel de %s com %d fotos", msg.telefone, len(msg.mais_imagens) + 1)
    with trava:
        aviso = conversa.aviso_de_espera(msg)
        if aviso:
            enviar(chat, aviso)
        try:
            respostas = conversa.receber(msg)
        except Exception:
            log.exception("Erro ao processar a mensagem")
            respostas = ["⚠️ Deu um erro aqui do meu lado. Tenta de novo?"]
        for resposta in respostas:
            if isinstance(resposta, Imagem):
                enviar_imagem(chat, resposta)
                continue
            if resposta.startswith("⚠️"):
                log.warning("Aviso enviado ao lojista: %s", resposta)
            enviar(chat, resposta)


if __name__ == "__main__":
    log.info("Conectando... se aparecer um QR Code, escaneie pelo WhatsApp (Aparelhos conectados).")
    cliente.connect()
