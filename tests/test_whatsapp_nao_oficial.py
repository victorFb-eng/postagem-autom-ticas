"""Testa quem o robô responde no WhatsApp de teste."""

import pytest

pytest.importorskip("neonize")
from neonize.events import MessageEv  # noqa: E402

from app.whatsapp_nao_oficial import (  # noqa: E402
    deve_responder, normalizar, origem_do_evento, telefone_de,
)

EU = "5575999990000"
AMIGO = "5575988887777"


def fonte(chat, remetente, de_mim=False, grupo=False, chat_srv="s.whatsapp.net",
          rem_srv="s.whatsapp.net", alt="", alt_srv=""):
    ev = MessageEv()
    s = ev.Info.MessageSource
    s.Chat.User, s.Chat.Server = chat, chat_srv
    s.Sender.User, s.Sender.Server = remetente, rem_srv
    s.SenderAlt.User, s.SenderAlt.Server = alt, alt_srv
    s.IsFromMe, s.IsGroup = de_mim, grupo
    return origem_do_evento(s)


def test_normalizar_nono_digito():
    assert normalizar("+55 (75) 99999-0000") == normalizar("557599990000") == "557599990000"
    assert normalizar("14155550000") == "14155550000"


def test_chat_comigo_mesmo_responde():
    assert deve_responder(fonte(EU, EU, de_mim=True), [])


def test_chat_comigo_mesmo_com_id_interno():
    # O WhatsApp às vezes usa um id interno (lid) no chat e o número em SenderAlt.
    o = fonte("123456", "123456", de_mim=True, chat_srv="lid", rem_srv="lid",
              alt=EU, alt_srv="s.whatsapp.net")
    assert deve_responder(o, [])
    assert telefone_de(o) == normalizar(EU)


def test_minhas_mensagens_para_outras_pessoas_sao_ignoradas():
    assert not deve_responder(fonte(AMIGO, EU, de_mim=True), [AMIGO])


def test_numero_permitido_responde_mesmo_sem_nono_digito():
    assert deve_responder(fonte(AMIGO, "557588887777"), [AMIGO])


def test_numero_desconhecido_e_ignorado():
    assert not deve_responder(fonte("5511912345678", "5511912345678"), [AMIGO])


def test_grupo_e_status_sao_ignorados():
    assert not deve_responder(fonte("1203@", AMIGO, grupo=True, chat_srv="g.us"), [AMIGO])
    assert not deve_responder(fonte("status", AMIGO, chat_srv="broadcast"), [AMIGO])
