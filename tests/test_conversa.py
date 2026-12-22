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

    def publicar_carrossel(self, imagens, texto):
        self.posts.append((list(imagens), texto))
        return "https://instagram.com/p/carrossel"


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


# ---------------------------------------------------------------------------
# Story
# ---------------------------------------------------------------------------
import io

from PIL import Image as ImagemPIL

from app.conversa import Imagem


def foto_de_verdade() -> bytes:
    saida = io.BytesIO()
    ImagemPIL.new("RGB", (900, 1600), "white").save(saida, "PNG")
    return saida.getvalue()


class PublicadorComStory(PublicadorDeTeste):
    def __init__(self, story_falha=False):
        super().__init__()
        self.stories = []
        self.story_falha = story_falha

    def publicar_story(self, imagem_caminho):
        if self.story_falha:
            raise RuntimeError("story fora do ar")
        self.stories.append(imagem_caminho)
        return "Story publicado"


def test_ver_arte_do_story(cenario):
    conversa, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, "capinha R$ 30", imagem=foto_de_verdade())
    respostas = enviar(conversa, "4")
    assert isinstance(respostas[0], Imagem)
    assert ImagemPIL.open(respostas[0].caminho).size == (1080, 1920)
    assert "só o story" in respostas[1]


def test_feed_e_story(cenario):
    conversa, banco, *_ = cenario
    conversa.publicador = publicador = PublicadorComStory()
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    final = enviar(conversa, "5")
    assert "Feed: https://instagram.com/p/teste" in final[0] and "Story: Story publicado" in final[0]
    assert len(publicador.posts) == 1 and len(publicador.stories) == 1
    assert len(banco.legendas_aprovadas(TEL)) == 1


def test_so_story(cenario):
    conversa, *_ = cenario
    conversa.publicador = publicador = PublicadorComStory()
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    assert "Postado" in enviar(conversa, "6")[0]
    assert publicador.posts == [] and len(publicador.stories) == 1


def test_story_falha_depois_do_feed_nao_posta_o_feed_de_novo(cenario):
    conversa, banco, *_ = cenario
    conversa.publicador = publicador = PublicadorComStory(story_falha=True)
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    resposta = enviar(conversa, "5")[0]
    assert "Feed postado" in resposta and "story falhou" in resposta

    publicador.story_falha = False
    assert "Postado" in enviar(conversa, "6")[0]
    assert len(publicador.posts) == 1  # o feed não foi repetido
    assert len(publicador.stories) == 1
    assert len(banco.legendas_aprovadas(TEL)) == 1


# ---------------------------------------------------------------------------
# Logo e cor da marca
# ---------------------------------------------------------------------------
def logo_rosa_fundo_branco() -> bytes:
    from PIL import ImageDraw
    logo = ImagemPIL.new("RGB", (600, 300), "white")
    ImageDraw.Draw(logo).ellipse((100, 50, 500, 250), fill="#E91E63")
    saida = io.BytesIO()
    logo.save(saida, "JPEG")
    return saida.getvalue()


def test_logo_salva_tira_o_fundo_e_acha_a_cor(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    assert "documento" in enviar(conversa, "logo")[0]
    resposta = enviar(conversa, imagem=logo_rosa_fundo_branco())[0]
    assert "Logo salva" in resposta

    loja = banco.buscar_loja(TEL)
    logo = ImagemPIL.open(loja.logo_caminho)
    assert logo.mode == "RGBA" and logo.getpixel((0, 0))[3] == 0  # fundo virou transparente
    r, g, b = ImagemPIL.new("RGB", (1, 1), loja.cor_marca).getpixel((0, 0))
    assert r > 180 and g < 80  # rosa
    assert banco.buscar_estado(TEL).esperando_logo is False


def test_logo_com_post_pendente_mostra_o_story(cenario):
    conversa, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    respostas = enviar(conversa, "logo", imagem=logo_rosa_fundo_branco())
    assert "Logo salva" in respostas[0] and isinstance(respostas[1], Imagem)
    assert "Postado" in enviar(conversa, "1")[0]  # o post pendente continua lá


def test_comando_cor(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    assert "#1E88E5" in enviar(conversa, "cor azul")[0]
    assert "#00AA00" in enviar(conversa, "cor 00aa00")[0]
    assert banco.buscar_loja(TEL).cor_marca == "#00AA00"
    assert "Não conheço" in enviar(conversa, "cor fosforescente")[0]


def test_tirar_logo(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, "logo", imagem=logo_rosa_fundo_branco())
    enviar(conversa, "tirar logo")
    assert banco.buscar_loja(TEL).logo_caminho == ""


def test_banco_antigo_ganha_as_colunas_novas(tmp_path):
    import sqlite3
    caminho = str(tmp_path / "antigo.sqlite3")
    con = sqlite3.connect(caminho)
    con.execute("CREATE TABLE lojas (telefone TEXT PRIMARY KEY, nome TEXT, ramo TEXT, cidade TEXT, observacoes TEXT)")
    con.execute("INSERT INTO lojas VALUES ('1', 'Unicell', 'celulares', 'Rio Brilhante', '')")
    con.commit()
    con.close()

    loja = Banco(caminho).buscar_loja("1")
    assert loja.nome == "Unicell" and loja.logo_caminho == "" and loja.cor_marca == ""


# ---------------------------------------------------------------------------
# Modelos de story e legendas antigas
# ---------------------------------------------------------------------------
def test_modelo_do_story(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    assert banco.buscar_loja(TEL).modelo_story == "simples"  # padrão
    enviar(conversa, imagem=foto_de_verdade())
    respostas = enviar(conversa, "story limpo")
    assert "limpo" in respostas[0] and isinstance(respostas[1], Imagem)
    assert banco.buscar_loja(TEL).modelo_story == "limpo"


class PublicadorComLegendas(PublicadorDeTeste):
    def legendas_antigas(self, limite=20):
        return ["Chegou capinha nova, bora garantir a sua!! 🔥", "Película 3D é aqui, chama no zap 📲"]


def test_cadastro_importa_legendas_antigas(cenario):
    conversa, banco, gerador, _ = cenario
    conversa.publicador = PublicadorComLegendas()
    assert "Li 2 legendas" in cadastrar(conversa)[0]
    enviar(conversa, imagem=b"foto")
    assert "bora garantir a sua" in gerador.chamadas[-1]["estilo"]


def test_comando_importar_legendas_nao_duplica(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)  # publicador de teste sem legendas antigas
    assert "Não achei" in enviar(conversa, "importar legendas")[0]
    conversa.publicador = PublicadorComLegendas()
    enviar(conversa, "importar legendas")
    enviar(conversa, "importar legendas")
    assert len(banco.legendas_importadas(TEL)) == 2


# ---------------------------------------------------------------------------
# Ajustes da arte do story
# ---------------------------------------------------------------------------
def test_ajuste_da_arte_depois_da_previa_fica_salvo(cenario):
    conversa, banco, gerador, _ = cenario
    cadastrar(conversa)
    enviar(conversa, "capinha R$ 30", imagem=foto_de_verdade())
    enviar(conversa, "4")
    respostas = enviar(conversa, "logo maior e texto em cima")
    assert "logo maior" in respostas[0] and isinstance(respostas[1], Imagem)
    ajustes = banco.buscar_loja(TEL).ajustes_story
    assert ajustes["logo_tamanho"] == 1.3 and ajustes["texto_posicao"] == "em_cima"
    assert len(gerador.chamadas) == 1  # a legenda não foi gerada de novo

    # Num post novo, a arte já sai com os ajustes.
    enviar(conversa, "1")
    enviar(conversa, imagem=foto_de_verdade())
    assert banco.buscar_loja(TEL).ajustes_story["texto_posicao"] == "em_cima"


def test_legenda_continua_ajustavel_no_modo_arte(cenario):
    conversa, banco, gerador, _ = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    enviar(conversa, "4")
    enviar(conversa, "legenda mais curta")
    assert gerador.chamadas[-1]["ajustes"] == ["mais curta"]


def test_preco_trocado_na_arte_vale_so_para_o_post(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    enviar(conversa, "4")
    enviar(conversa, "coloca R$ 45")
    assert banco.buscar_estado(TEL).legenda_atual["preco"] == "R$ 45"
    assert "preco" not in banco.buscar_loja(TEL).ajustes_story


def test_arte_sem_entender_e_arte_padrao(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    assert "Não entendi" in enviar(conversa, "arte bota um coração")[0]
    assert "Guardei" in enviar(conversa, "arte logo à direita")[0]
    assert banco.buscar_loja(TEL).ajustes_story == {"logo_posicao": "topo_direita"}
    enviar(conversa, "arte padrão")
    assert banco.buscar_loja(TEL).ajustes_story == {}


def test_arte_usa_regras_se_a_ia_falhar(cenario):
    conversa, banco, gerador, _ = cenario

    def quebrada(pedido, atual):
        raise RuntimeError("IA fora do ar")

    gerador.ajustar_arte = quebrada
    cadastrar(conversa)
    enviar(conversa, "arte tira o preço")
    assert banco.buscar_loja(TEL).ajustes_story == {"mostrar_preco": False}


def test_depois_de_ajustar_a_legenda_texto_volta_a_ser_legenda(cenario):
    conversa, banco, gerador, _ = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    enviar(conversa, "4")
    enviar(conversa, "legenda mais curta")
    enviar(conversa, "com mais emoji")
    assert gerador.chamadas[-1]["ajustes"] == ["mais curta", "com mais emoji"]


def test_cor_fixa_e_cor_auto(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    assert "automática" in enviar(conversa, "cor")[0]
    enviar(conversa, "cor azul")
    assert banco.buscar_loja(TEL).ajustes_story["etiqueta_auto"] is False
    assert "combinando com a foto" in enviar(conversa, "cor auto")[0]
    assert "etiqueta_auto" not in banco.buscar_loja(TEL).ajustes_story


def test_pedido_de_cor_que_combine_com_a_foto(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, "cor azul")
    enviar(conversa, "arte cor da legenda que combine com a foto ou contrária pra não sumir")
    assert "etiqueta_auto" not in banco.buscar_loja(TEL).ajustes_story  # voltou ao automático


# ---------------------------------------------------------------------------
# Copiar uma arte de exemplo
# ---------------------------------------------------------------------------
def test_exemplo_copia_o_layout_e_substitui_os_ajustes(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, "arte tira o preço")
    assert "story ou post" in enviar(conversa, "exemplo")[0]
    resposta = enviar(conversa, imagem=foto_de_verdade())[0]
    assert "Copiei" in resposta and "Guardei" in resposta
    ajustes = banco.buscar_loja(TEL).ajustes_story
    assert ajustes == {"logo_posicao": "topo_centro", "texto_alinhamento": "centro"}
    assert banco.buscar_estado(TEL).esperando_exemplo is False


def test_exemplo_com_post_pendente_mostra_a_previa(cenario):
    conversa, banco, *_ = cenario
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    respostas = enviar(conversa, "exemplo", imagem=foto_de_verdade())
    assert isinstance(respostas[1], Imagem)
    assert banco.buscar_estado(TEL).etapa == "aguardando_aprovacao"  # o post continua esperando


def test_exemplo_que_nao_e_arte(cenario):
    conversa, banco, gerador, _ = cenario
    gerador.copiar_arte = lambda imagem, tipo: {"entendeu": False, "resposta": "Isso é só a foto de um produto."}
    cadastrar(conversa)
    enviar(conversa, "exemplo")
    assert "só a foto" in enviar(conversa, imagem=foto_de_verdade())[0]
    assert banco.buscar_loja(TEL).ajustes_story == {}


def test_exemplo_com_cor_de_etiqueta_fixa_a_cor(cenario):
    conversa, banco, gerador, _ = cenario
    gerador.copiar_arte = lambda imagem, tipo: {"entendeu": True, "resposta": "ok",
                                                "cor_etiqueta": "#ff6600", "cor_texto": "#111111"}
    cadastrar(conversa)
    enviar(conversa, "exemplo", imagem=foto_de_verdade())
    loja = banco.buscar_loja(TEL)
    assert loja.cor_marca == "#FF6600" and loja.ajustes_story["etiqueta_auto"] is False
    assert loja.ajustes_story["cor_texto"] == "#111111"


def test_aviso_de_espera(cenario):
    conversa, *_ = cenario
    cadastrar(conversa)
    foto = Mensagem(TEL, "", foto_de_verdade(), "image/png")
    assert "legenda" in conversa.aviso_de_espera(foto)
    enviar(conversa, "exemplo")
    assert "exemplo" in conversa.aviso_de_espera(foto)
    assert conversa.aviso_de_espera(Mensagem(TEL, "oi")) is None


def test_exemplo_copia_caixa_e_chamada(cenario):
    conversa, banco, gerador, _ = cenario
    gerador.copiar_arte = lambda imagem, tipo: {
        "entendeu": True, "resposta": "ok", "texto_posicao": "em_cima", "texto_estilo": "caixa",
        "fonte": "condensada", "chamada": "Venha garantir o seu!", "mostrar_preco": False}
    cadastrar(conversa)
    enviar(conversa, imagem=foto_de_verdade())
    respostas = enviar(conversa, "exemplo", imagem=foto_de_verdade())
    assert isinstance(respostas[1], Imagem)
    ajustes = banco.buscar_loja(TEL).ajustes_story
    assert ajustes["texto_estilo"] == "caixa" and ajustes["chamada"] == "Venha garantir o seu!"


# ---------------------------------------------------------------------------
# Carrossel (várias fotos de uma vez)
# ---------------------------------------------------------------------------
def test_varias_fotos_viram_carrossel(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)
    msg = Mensagem(TEL, texto="capinhas R$ 30", imagem=b"f1", tipo_imagem="image/jpeg",
                   mais_imagens=[(b"f2", "image/jpeg"), (b"f3", "image/png")])

    assert "3 fotos" in conversa.aviso_de_espera(msg)
    respostas = conversa.receber(msg)

    assert "Carrossel com 3 fotos" in respostas[0]
    assert [d for d, _ in gerador.chamadas[-1]["mais_imagens"]] == [b"f2", b"f3"]

    respostas = conversa.receber(Mensagem(TEL, texto="1"))
    imagens, texto = publicador.posts[-1]
    assert isinstance(imagens, list) and len(imagens) == 3
    assert "carrossel" in " ".join(respostas)


def test_carrossel_mantem_as_fotos_ao_pedir_outra_legenda(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)
    conversa.receber(Mensagem(TEL, imagem=b"f1", tipo_imagem="image/jpeg", mais_imagens=[(b"f2", "image/jpeg")]))
    conversa.receber(Mensagem(TEL, texto="3"))
    assert len(gerador.chamadas[-1]["mais_imagens"]) == 1


def test_carrossel_com_mais_de_10_fotos_usa_as_10_primeiras(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)
    respostas = conversa.receber(Mensagem(TEL, imagem=b"f0", tipo_imagem="image/jpeg",
                                          mais_imagens=[(b"f", "image/jpeg")] * 12))
    assert "10 primeiras" in respostas[0]
    assert len(banco.buscar_estado(TEL).mais_imagens) == 9


def test_logo_nao_espera_outras_fotos(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)
    foto = Mensagem(TEL, imagem=b"f1", tipo_imagem="image/jpeg")
    assert conversa.juntar_fotos(foto)
    conversa.receber(Mensagem(TEL, texto="logo"))
    assert not conversa.juntar_fotos(foto)
    assert not conversa.juntar_fotos(Mensagem(TEL, texto="oi"))


def test_limite_da_ia_explica_e_guarda_as_fotos(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)

    def estourou(**kwargs):
        raise RuntimeError("Error code: 413 - Request too large ... tokens per minute (TPM): Limit 7000")
    gerador.gerar = estourou
    respostas = conversa.receber(Mensagem(TEL, imagem=b"f1", tipo_imagem="image/jpeg",
                                          mais_imagens=[(b"f2", "image/jpeg")]))
    assert "1 minuto" in respostas[0] and "*3*" in respostas[0]
    assert len(banco.buscar_estado(TEL).mais_imagens) == 1


def test_depois_do_limite_responder_3_tenta_de_novo_com_as_fotos(cenario):
    conversa, banco, gerador, publicador = cenario
    cadastrar(conversa)
    original = gerador.gerar

    def estourou(**kwargs):
        raise RuntimeError("Error code: 413 - Request too large")
    gerador.gerar = estourou
    conversa.receber(Mensagem(TEL, imagem=b"f1", tipo_imagem="image/jpeg", mais_imagens=[(b"f2", "image/jpeg")]))
    gerador.gerar = original
    respostas = conversa.receber(Mensagem(TEL, texto="3"))
    assert "Carrossel com 2 fotos" in respostas[0]
