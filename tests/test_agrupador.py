"""Testa o agrupador que junta fotos seguidas num carrossel."""

import threading

from app.agrupador import AgrupadorDeFotos, juntar
from app.conversa import Mensagem

TEL = "5511999999999"


def foto(numero, texto=""):
    return Mensagem(telefone=TEL, texto=texto, imagem=f"foto{numero}".encode(), tipo_imagem="image/jpeg")


def montar(espera=0.05):
    recebidas, pronto = [], threading.Event()

    def ao_terminar(msg):
        recebidas.append(msg)
        pronto.set()

    return AgrupadorDeFotos(ao_terminar, espera=espera), recebidas, pronto


def test_fotos_seguidas_viram_uma_mensagem_so():
    agrupador, recebidas, pronto = montar()
    agrupador.adicionar_foto(foto(1, "capinhas"))
    agrupador.adicionar_foto(foto(2))
    agrupador.adicionar_foto(foto(3, "R$ 30"))

    assert pronto.wait(2)
    assert len(recebidas) == 1
    msg = recebidas[0]
    assert msg.imagem == b"foto1"
    assert [d for d, _ in msg.mais_imagens] == [b"foto2", b"foto3"]
    assert msg.texto == "capinhas R$ 30"


def test_uma_foto_so_continua_post_normal():
    agrupador, recebidas, pronto = montar()
    agrupador.adicionar_foto(foto(1))
    assert pronto.wait(2)
    assert recebidas[0].mais_imagens == []


def test_texto_enquanto_as_fotos_chegam_vira_a_descricao_e_manda_na_hora():
    agrupador, recebidas, _ = montar(espera=60)  # sem o texto, esperaria 1 minuto
    agrupador.adicionar_foto(foto(1))
    agrupador.adicionar_foto(foto(2))

    assert agrupador.adicionar_texto(Mensagem(telefone=TEL, texto="capinhas R$ 30"))
    assert len(recebidas) == 1
    assert recebidas[0].texto == "capinhas R$ 30"
    assert len(recebidas[0].mais_imagens) == 1
    assert not agrupador.tem_fotos(TEL)


def test_texto_sem_fotos_esperando_segue_normal():
    agrupador, recebidas, _ = montar()
    assert not agrupador.adicionar_texto(Mensagem(telefone=TEL, texto="1"))
    assert recebidas == []


def test_juntar():
    msg = juntar([foto(1), foto(2)])
    assert msg.imagem == b"foto1" and msg.mais_imagens == [(b"foto2", "image/jpeg")]


def test_album_espera_todas_as_fotos_e_manda_quando_completa():
    agrupador, recebidas, pronto = montar(espera=0.05)
    agrupador.espera_album = 60  # sem chegar todas, esperaria 1 minuto
    agrupador.esperar_album(TEL, 3)
    agrupador.adicionar_foto(foto(1))
    import time
    time.sleep(0.2)  # mais que a espera normal: o álbum avisou que vêm 3
    assert recebidas == []
    agrupador.adicionar_foto(foto(2))
    agrupador.adicionar_texto(Mensagem(telefone=TEL, texto="capinhas"))  # ainda falta uma foto
    assert recebidas == []
    agrupador.adicionar_foto(foto(3))
    assert len(recebidas) == 1  # completou: manda na hora
    assert len(recebidas[0].mais_imagens) == 2
    assert recebidas[0].texto == "capinhas"
