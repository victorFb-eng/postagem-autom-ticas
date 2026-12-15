"""Testes do fluxo da conversa, com IA e publicador falsos (não gastam nada)."""

import pytest

from app.banco import Banco
from app.conversa import Conversa, Mensagem
from simulador import GeradorFalso

TEL = "5511999999999"


class PublicadorDeTeste:
    def __init__(self):
        self.posts = []

    def publicar(self, imagem_caminho, texto):
        self.posts.append((imagem_caminho, texto))
        return "https://instagram.com/p/teste"


class GeradorEspiao(GeradorFalso):
    """IA falsa que guarda o que recebeu, para conferir o aprendizado."""

    def __init__(self):
        self.chamadas = []

    def gerar(self, **kwargs):
        self.chamadas.append(kwargs)
        return super().gerar(**kwargs)


@pytest.fixture
def cenario(tmp_path):
    banco = Banco(":memory:")
    gerador = GeradorEspiao()
    publicador = PublicadorDeTeste()
    conversa = Conversa(banco, gerador, publicador, pasta_imagens=str(tmp_path))
    return conversa, banco, gerador, publicador


def enviar(conversa, texto="", imagem=None):
    return conversa.receber(Mensagem(TEL, texto, imagem, "image/jpeg" if imagem else None))


def cadastrar(conversa):
    enviar(conversa, "oi")
    enviar(conversa, "Loja da Ana")
    enviar(conversa, "roupas femininas")
    return enviar(conversa, "Feira de Santana")


def test_cadastro(cenario):
    conversa, banco, *_ = cenario
    assert "nome da sua loja" in enviar(conversa, "oi")[0]
    enviar(conversa, "Loja da Ana")
    enviar(conversa, "roupas femininas")
    final = enviar(conversa, "Feira de Santana")
    assert "cadastrada" in final[0]
    loja = banco.buscar_loja(TEL)
    assert (loja.nome, loja.ramo, loja.cidade) == ("Loja da Ana", "roupas femininas", "Feira de Santana")


def test_foto_aprovar_e_postar(cenario):
    conversa, banco, _, publicador = cenario
    cadastrar(conversa)
    respostas = enviar(conversa, "vestido R$ 89,90", imagem=b"foto")
    assert "Legenda de teste" in respostas[0] and "R$ 89,90" in respostas[0]
    assert "Aprovar" in respostas[1]

    final = enviar(conversa, "1")
    assert "Postado" in final[0]
    assert len(publicador.posts) == 1
    assert "#teste" in publicador.posts[0][1]
    assert len(banco.legendas_aprovadas(TEL)) == 1
    assert banco.buscar_estado(TEL).etapa == "aguardando_foto"


def test_ajuste_regenera_e_vira_aprendizado(cenario):
    conversa, banco, gerador, _ = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=b"foto")
    respostas = enviar(conversa, "sem emoji e mais curta")
    assert "sem emoji e mais curta" in respostas[0]
    assert gerador.chamadas[-1]["ajustes"] == ["sem emoji e mais curta"]
    enviar(conversa, "ok")

    # Na próxima foto, o pedido anterior já entra no estilo da loja.
    enviar(conversa, imagem=b"outra foto")
    assert "sem emoji e mais curta" in gerador.chamadas[-1]["estilo"]


def test_outra_e_cancelar(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=b"foto")
    enviar(conversa, "3")
    assert gerador.chamadas[-1]["legenda_anterior"] is not None
    assert "Cancelado" in enviar(conversa, "cancelar")[0]
    assert publicador.posts == []
    assert banco.total_rejeitadas(TEL) == 2


def test_comando_estilo(cenario):
    conversa, banco, gerador, _ = cenario
    cadastrar(conversa)
    enviar(conversa, "estilo tom divertido, sempre com emoji")
    enviar(conversa, imagem=b"foto")
    assert "tom divertido" in gerador.chamadas[-1]["estilo"]


def test_falha_ao_postar_nao_perde_legenda(cenario):
    conversa, banco, *_ = cenario

    class PublicadorQuebrado:
        def publicar(self, *a):
            raise RuntimeError("sem internet")

    conversa.publicador = PublicadorQuebrado()
    cadastrar(conversa)
    enviar(conversa, imagem=b"foto")
    assert "Não consegui postar" in enviar(conversa, "1")[0]
    assert banco.buscar_estado(TEL).etapa == "aguardando_aprovacao"
