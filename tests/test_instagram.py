"""Testa a preparação da foto e a postagem, sem chamar o Instagram de verdade."""

import io
import json

import httpx
import pytest
from PIL import Image

from app.imagem import preparar_para_instagram
from app.instagram import (
    ErroInstagram, HospedagemComReserva, HospedagemImgBB, HospedagemLitterbox, PublicadorInstagram,
)


def foto(largura, altura, formato="PNG"):
    saida = io.BytesIO()
    Image.new("RGBA" if formato == "PNG" else "RGB", (largura, altura), "white").save(saida, formato)
    return saida.getvalue()


@pytest.mark.parametrize("tamanho, esperado", [
    ((900, 1600), 4 / 5),      # foto de celular em pé: alarga até 4:5
    ((3000, 1000), 1.91),      # panorâmica: aumenta a altura até 1,91:1
    ((1080, 1080), 1.0),       # quadrada: fica como está
])
def test_preparar_ajusta_proporcao(tamanho, esperado):
    resultado = Image.open(io.BytesIO(preparar_para_instagram(foto(*tamanho))))
    assert resultado.format == "JPEG"
    assert resultado.width <= 1440
    assert abs(resultado.width / resultado.height - esperado) < 0.01


@pytest.mark.parametrize("formato", ["desfocado", "branco", "preto", "cortar"])
def test_todos_os_formatos_respeitam_o_instagram(formato):
    for tamanho in [(900, 1600), (3000, 1000)]:
        r = Image.open(io.BytesIO(preparar_para_instagram(foto(*tamanho), formato)))
        assert 0.79 < r.width / r.height < 1.92


def test_cortar_mantem_a_largura_e_corta_a_altura():
    r = Image.open(io.BytesIO(preparar_para_instagram(foto(900, 1600), "cortar")))
    assert r.size == (900, 1125)


def test_formato_desconhecido():
    with pytest.raises(ValueError):
        preparar_para_instagram(foto(100, 100), "azul")


class InstagramFalso:
    """Responde como a API do Instagram e o ImgBB, e guarda o que recebeu."""

    def __init__(self, status=("IN_PROGRESS", "FINISHED")):
        self.chamadas = []
        self.status = list(status)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        self.chamadas.append((request.method, url.host, url.path, dict(url.params)))
        if url.host == "api.imgbb.com":
            assert b'name="image"; filename="foto.jpg"' in request.content
            return httpx.Response(200, json={"data": {"url": "https://i.ibb.co/foto.jpg"}})
        if url.path.endswith("/me"):
            return httpx.Response(200, json={"user_id": "17841", "username": "unicell.teste"})
        if url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "conteiner1"})
        if url.path.endswith("/conteiner1"):
            return httpx.Response(200, json={"status_code": self.status.pop(0)})
        if url.path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "post1"})
        if url.path.endswith("/post1"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/p/abc/"})
        return httpx.Response(404, json={"error": {"message": "caminho inesperado"}})


def montar(api, **kwargs):
    http = httpx.Client(transport=httpx.MockTransport(api))
    return PublicadorInstagram("TOKEN", HospedagemImgBB("CHAVE", http), http=http,
                               espera_entre_checagens=0, **kwargs)


def test_publicar_fluxo_completo(tmp_path):
    caminho = tmp_path / "foto.png"
    caminho.write_bytes(foto(900, 1600))
    api = InstagramFalso()

    link = montar(api).publicar(str(caminho), "Legenda #teste")

    assert link == "https://www.instagram.com/p/abc/"
    caminhos = [c[2] for c in api.chamadas]
    assert caminhos == ["/me", "/1/upload", "/17841/media", "/conteiner1", "/conteiner1",
                        "/17841/media_publish", "/post1"]
    criar = api.chamadas[2][3]
    assert criar["image_url"] == "https://i.ibb.co/foto.jpg"
    assert criar["caption"] == "Legenda #teste"
    assert criar["access_token"] == "TOKEN"
    assert api.chamadas[5][3]["creation_id"] == "conteiner1"


def test_versao_da_api_e_id_configurados():
    api = InstagramFalso()
    publicador = montar(api, usuario_id="999", versao_api="v25.0")
    assert publicador.base == "https://graph.instagram.com/v25.0"
    assert api.chamadas == []  # com o id no .env, nem precisa perguntar quem é


def test_erro_do_instagram_vira_mensagem_clara(tmp_path):
    def api(request):
        return httpx.Response(400, json={"error": {"message": "Invalid OAuth access token"}})
    with pytest.raises(ErroInstagram, match="Invalid OAuth access token"):
        montar(api)


def test_foto_com_erro_no_processamento(tmp_path):
    caminho = tmp_path / "foto.jpg"
    caminho.write_bytes(foto(1080, 1080, "JPEG"))
    with pytest.raises(ErroInstagram, match="ERROR"):
        montar(InstagramFalso(status=("ERROR",))).publicar(str(caminho), "x")


def test_faltando_chaves():
    with pytest.raises(ErroInstagram, match="INSTAGRAM_TOKEN"):
        PublicadorInstagram("", None)
    with pytest.raises(ErroInstagram, match="IMGBB"):
        HospedagemImgBB("")


class FacebookFalso(InstagramFalso):
    """Como a API responde a um token do Facebook (EAA...)."""

    def __init__(self, paginas):
        super().__init__()
        self.paginas = paginas

    def __call__(self, request):
        url = request.url
        assert url.host in ("graph.facebook.com", "api.imgbb.com")
        if url.path.endswith("/me/accounts"):
            self.chamadas.append((request.method, url.host, url.path, dict(url.params)))
            return httpx.Response(200, json={"data": self.paginas})
        if url.path.endswith("/555"):
            self.chamadas.append((request.method, url.host, url.path, dict(url.params)))
            return httpx.Response(200, json={"id": "555", "username": "unicell.teste"})
        return super().__call__(request)


def test_token_do_facebook_acha_a_conta_pelas_paginas():
    api = FacebookFalso([{"id": "pg1"}, {"id": "pg2", "instagram_business_account": {"id": "777", "username": "u"}}])
    publicador = PublicadorInstagram("EAAtoken", None, http=httpx.Client(transport=httpx.MockTransport(api)))
    assert publicador.base == "https://graph.facebook.com"
    assert publicador.usuario_id == "777"


def test_token_do_facebook_sem_pagina_pede_o_id():
    api = FacebookFalso([])
    with pytest.raises(ErroInstagram, match="INSTAGRAM_USUARIO_ID"):
        PublicadorInstagram("EAAtoken", None, http=httpx.Client(transport=httpx.MockTransport(api)))


def test_token_do_facebook_com_id_no_env_posta(tmp_path):
    caminho = tmp_path / "foto.jpg"
    caminho.write_bytes(foto(1080, 1350, "JPEG"))
    api = FacebookFalso([])
    http = httpx.Client(transport=httpx.MockTransport(api))
    publicador = PublicadorInstagram("EAAtoken", HospedagemImgBB("CHAVE", http), usuario_id="555",
                                     http=http, espera_entre_checagens=0)
    assert publicador.quem_sou_eu() == {"user_id": "555", "username": "unicell.teste"}
    assert publicador.publicar(str(caminho), "oi") == "https://www.instagram.com/p/abc/"


def test_imgbb_mostra_o_motivo_do_erro():
    def api(request):
        return httpx.Response(400, json={"status_code": 400, "error": {"message": "Invalid API v1 key."}})
    hospedagem = HospedagemImgBB("CHAVE", httpx.Client(transport=httpx.MockTransport(api)))
    with pytest.raises(ErroInstagram, match="Invalid API v1 key"):
        hospedagem.enviar(b"jpeg")


def test_reserva_usa_litterbox_quando_imgbb_cai():
    def api(request):
        if request.url.host == "api.imgbb.com":
            return httpx.Response(400, json={"error": {"message": "Imgbb is currently down for maintenance."}})
        assert b'name="fileToUpload"; filename="foto.jpg"' in request.content
        assert b'name="time"' in request.content
        return httpx.Response(200, text="https://litter.catbox.moe/abc.jpg")
    http = httpx.Client(transport=httpx.MockTransport(api))
    hospedagem = HospedagemComReserva([HospedagemImgBB("CHAVE", http), HospedagemLitterbox(http)])
    assert hospedagem.enviar(b"jpeg") == "https://litter.catbox.moe/abc.jpg"


def test_reserva_junta_os_erros_se_todas_falharem():
    def api(request):
        return httpx.Response(503, text="fora do ar")
    http = httpx.Client(transport=httpx.MockTransport(api))
    hospedagem = HospedagemComReserva([HospedagemImgBB("CHAVE", http), HospedagemLitterbox(http)])
    with pytest.raises(ErroInstagram, match="ImgBB.*Litterbox"):
        hospedagem.enviar(b"jpeg")


def test_publicar_story(tmp_path):
    from app.imagem import montar_story
    caminho = tmp_path / "story.jpg"
    caminho.write_bytes(montar_story(foto(900, 1600), "iPhone 15 Pro", "R$ 4.999", "Unicell"))
    api = InstagramFalso()

    montar(api).publicar_story(str(caminho))

    criar = api.chamadas[2][3]
    assert criar["media_type"] == "STORIES"
    assert "caption" not in criar


def test_arte_do_story_tem_o_tamanho_certo_e_aguenta_emoji():
    from app.imagem import montar_story
    arte = montar_story(foto(1600, 900), "Unha decorada 💅✨ com um nome bem comprido que não cabe", "", "Studio 💖")
    assert Image.open(io.BytesIO(arte)).size == (1080, 1920)


def test_erro_mostra_codigos_e_dica():
    from app.instagram import _explicar_erro
    texto = _explicar_erro({"message": "API access blocked.", "code": 200}, "")
    assert "API access blocked" in texto and "código 200" in texto and "Dica" in texto


@pytest.mark.parametrize("modelo", ["simples", "limpo", "completo"])
@pytest.mark.parametrize("tamanho", [(900, 1600), (1600, 900)])
def test_modelos_de_story(modelo, tamanho):
    from app.imagem import montar_story
    arte = montar_story(foto(*tamanho), "Capinha", "R$ 30", "Unicell", modelo=modelo)
    assert Image.open(io.BytesIO(arte)).size == (1080, 1920)


def test_tirar_hashtags_do_fim():
    from app.instagram import tirar_hashtags_do_fim
    legenda = "Chegou novidade! 🔥\nChama no direct #promo\n.\n.\n#celular #riobrilhante"
    assert tirar_hashtags_do_fim(legenda) == "Chegou novidade! 🔥\nChama no direct"


def test_legendas_antigas():
    class Api(InstagramFalso):
        def __call__(self, request):
            if request.url.path.endswith("/17841/media") and request.method == "GET":
                return httpx.Response(200, json={"data": [
                    {"caption": "Capinha nova chegando 😍 #capinha"}, {"caption": "🔥"}, {}]})
            return super().__call__(request)
    assert montar(Api()).legendas_antigas() == ["Capinha nova chegando 😍"]


def test_story_recusado_sugere_conta_comercial(tmp_path):
    caminho = tmp_path / "story.jpg"
    caminho.write_bytes(foto(1080, 1920))

    class Api(InstagramFalso):
        def __call__(self, request):
            if request.url.path.endswith("/media") and request.url.params.get("media_type") == "STORIES":
                return httpx.Response(400, json={"error": {"message": "Invalid parameter", "code": 100}})
            return super().__call__(request)

    with pytest.raises(ErroInstagram, match="Comercial"):
        montar(Api()).publicar_story(str(caminho))


@pytest.mark.parametrize("ajustes", [
    {"logo_posicao": "baixo_direita", "texto_posicao": "meio", "texto_alinhamento": "centro"},
    {"texto_posicao": "em_cima", "logo_tamanho": 2.0, "texto_tamanho": 1.6},
    {"mostrar_titulo": False, "mostrar_preco": False, "logo_placa": False, "cor_texto": "#111111"},
])
def test_story_com_ajustes(ajustes):
    from app.imagem import montar_story, preparar_logo
    logo = preparar_logo(foto(600, 200))
    arte = montar_story(foto(900, 1600), "Capinha", "R$ 30", "Unicell", logo=logo,
                        modelo="simples", ajustes=ajustes)
    assert Image.open(io.BytesIO(arte)).size == (1080, 1920)


def test_cor_que_combina_usa_a_cor_da_foto_ou_a_contraria():
    from app.imagem import cor_que_combina
    vermelha = Image.new("RGB", (100, 100), (240, 240, 235))
    vermelha.paste((200, 30, 40), (30, 20, 70, 80))
    r, g, b = Image.new("RGB", (1, 1), cor_que_combina(vermelha, (240, 240, 235))).getpixel((0, 0))
    assert r > 150 and g < 80  # vermelho, combinando com a foto

    amarela = Image.new("RGB", (100, 100), (250, 215, 0))
    r, g, b = Image.new("RGB", (1, 1), cor_que_combina(amarela, (250, 215, 0))).getpixel((0, 0))
    assert b > r and b > g  # amarelo sumiria no fundo amarelo: vira a cor contrária (azul)

    assert cor_que_combina(Image.new("RGB", (50, 50), "gray"), (128, 128, 128)) == ""


@pytest.mark.parametrize("tamanho", [(900, 1600), (600, 560), (1600, 900)])
def test_story_em_caixa_com_chamada(tamanho):
    from app.imagem import montar_story
    ajustes = {"texto_posicao": "em_cima", "texto_estilo": "caixa", "fonte": "condensada",
               "chamada": "Venha garantir o seu com os melhores preços!!!", "chamada_posicao": "embaixo"}
    arte = montar_story(foto(*tamanho), "PS5 Digital", "R$ 3.999", "Unicell", modelo="simples", ajustes=ajustes)
    assert Image.open(io.BytesIO(arte)).size == (1080, 1920)


# ---------------------------------------------------------------------------
# Carrossel
# ---------------------------------------------------------------------------
def test_carrossel_deixa_todas_as_fotos_no_formato_da_primeira():
    from app.imagem import preparar_carrossel
    fotos = preparar_carrossel([foto(900, 1600), foto(3000, 1000), foto(1080, 1080)], "cortar")
    proporcoes = [Image.open(io.BytesIO(f)).width / Image.open(io.BytesIO(f)).height for f in fotos]
    assert all(abs(p - 4 / 5) < 0.01 for p in proporcoes)


def test_publicar_carrossel(tmp_path):
    caminhos = []
    for numero, tamanho in enumerate([(900, 1600), (1600, 900), (1080, 1080)]):
        caminho = tmp_path / f"foto{numero}.png"
        caminho.write_bytes(foto(*tamanho))
        caminhos.append(str(caminho))
    api = InstagramFalso(status=["FINISHED"] * 4)

    link = montar(api, usuario_id="17841").publicar_carrossel(caminhos, "Chegaram as capinhas!")

    assert link == "https://www.instagram.com/p/abc/"
    criacoes = [params for metodo, host, caminho, params in api.chamadas
                if metodo == "POST" and caminho.endswith("/media")]
    assert len(criacoes) == 4  # 3 fotos + o carrossel
    assert all(c["is_carousel_item"] == "true" and "caption" not in c for c in criacoes[:3])
    assert criacoes[3]["media_type"] == "CAROUSEL"
    assert criacoes[3]["children"] == "conteiner1,conteiner1,conteiner1"
    assert criacoes[3]["caption"] == "Chegaram as capinhas!"
