"""Testa o gerador para Groq/Grok sem chamar a API de verdade."""

import json

import httpx
import pytest
from openai import OpenAI

from app.banco import Loja
from app.ia_compativel import GeradorCompativel, _ler_json

LOJA = Loja(telefone="1", nome="Unicell", ramo="celulares", cidade="Rio Brilhante MS")


def cliente_falso(respostas: list[str], enviados: list):
    def api(request: httpx.Request) -> httpx.Response:
        enviados.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": respostas.pop(0)}}],
        })
    return OpenAI(api_key="teste", base_url="https://exemplo/v1",
                  http_client=httpx.Client(transport=httpx.MockTransport(api)))


def test_gera_legenda_e_tenta_de_novo_se_vier_fora_do_formato():
    enviados = []
    ok = '```json\n{"produto": "iPhone branco", "legenda": "Chegou!", "hashtags": ["iphone", "#Apple"]}\n```'
    gerador = GeradorCompativel("u", "k", "modelo-visao", cliente_falso(["não sei", ok], enviados))

    legenda = gerador.gerar(b"img", "image/png", LOJA, "tom divertido", "R$ 3.000")

    # Sem "titulo_story" e "preco" na resposta, os dois ficam vazios (a arte usa o "produto").
    assert legenda == {"produto": "iPhone branco", "legenda": "Chegou!", "hashtags": ["#iphone", "#Apple"],
                       "titulo_story": "", "preco": ""}
    assert len(enviados) == 2  # a primeira resposta veio errada
    conteudo = enviados[0]["messages"][1]["content"]
    assert conteudo[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "Rio Brilhante MS" in conteudo[0]["text"] and "R$ 3.000" in conteudo[0]["text"]
    assert enviados[0]["model"] == "modelo-visao"
    assert enviados[0]["max_tokens"] == 800


def test_desiste_depois_de_duas_respostas_ruins():
    gerador = GeradorCompativel("u", "k", "m", cliente_falso(["oi", "{quebrado"], []))
    with pytest.raises(RuntimeError):
        gerador.gerar(b"img", "image/jpeg", LOJA, "")


def test_avisa_se_faltar_chave_ou_modelo():
    with pytest.raises(RuntimeError, match="chave"):
        GeradorCompativel("u", "", "m")
    with pytest.raises(RuntimeError, match="listar_modelos"):
        GeradorCompativel("u", "k", "")


def test_ler_json_ignora_pensamento():
    texto = '<think>vou usar {chaves} aqui</think>{"produto": "a", "legenda": "b", "hashtags": ["#c"]}'
    assert _ler_json(texto)["produto"] == "a"


def test_ler_json_rejeita_campos_faltando():
    assert _ler_json('{"produto": "x"}') is None


def test_ajustar_arte():
    enviados = []
    resposta = '{"entendeu": true, "resposta": "Logo maior!", "logo_tamanho": 1.3, "preco": null}'
    gerador = GeradorCompativel("u", "k", "m", cliente_falso([resposta], enviados))
    assert gerador.ajustar_arte("logo maior", {"logo_tamanho": 1.0}) == {
        "entendeu": True, "resposta": "Logo maior!", "logo_tamanho": 1.3}
    assert "logo_tamanho: 1.0" in enviados[0]["messages"][1]["content"]


def test_copiar_arte_manda_a_imagem():
    enviados = []
    resposta = '{"entendeu": true, "resposta": "Copiei!", "logo_posicao": "topo_centro"}'
    gerador = GeradorCompativel("u", "k", "m", cliente_falso([resposta], enviados))
    assert gerador.copiar_arte(b"img", "image/png")["logo_posicao"] == "topo_centro"
    conteudo = enviados[0]["messages"][1]["content"]
    assert conteudo[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_ajuste_com_formato_meio_errado_ainda_vale():
    enviados = []
    resposta = '<think>hmm</think>{"resposta": "ok", "logo_posicao": "topo-centro", "logo_tamanho": "1,4", "mostrar_preco": "false"}'
    gerador = GeradorCompativel("u", "k", "qwen/qwen3", cliente_falso([resposta], enviados))
    ajuste = gerador.copiar_arte(b"img", "image/png")
    assert ajuste["logo_posicao"] == "topo_centro" and ajuste["logo_tamanho"] == 1.4
    assert ajuste["mostrar_preco"] is False and ajuste["entendeu"] is True
    assert enviados[0]["messages"][0]["content"].endswith("/no_think")


def test_ajuste_ilegivel_explica_o_motivo():
    gerador = GeradorCompativel("u", "k", "m", cliente_falso(["não sei", "também não"], []))
    with pytest.raises(RuntimeError, match="fora do formato"):
        gerador.ajustar_arte("logo maior", {})


def test_carrossel_vai_para_a_ia_num_mosaico_so():
    import base64
    import io
    from PIL import Image

    def foto():
        saida = io.BytesIO()
        Image.new("RGB", (2000, 1500), "red").save(saida, "PNG")
        return saida.getvalue()

    enviados = []
    ok = '{"produto": "capinhas", "legenda": "Chegaram!", "hashtags": ["#capinha"]}'
    gerador = GeradorCompativel("u", "k", "m", cliente_falso([ok], enviados))

    gerador.gerar(foto(), "image/png", LOJA, "", mais_imagens=[(foto(), "image/png")] * 3)

    conteudo = enviados[0]["messages"][1]["content"]
    imagens = [c for c in conteudo if c["type"] == "image_url"]
    assert len(imagens) == 1  # as 4 fotos numa imagem só: gasta como uma foto
    dados = base64.b64decode(imagens[0]["image_url"]["url"].split(",", 1)[1])
    assert max(Image.open(io.BytesIO(dados)).size) <= 1024
    assert "CARROSSEL COM 4 FOTOS" in conteudo[0]["text"] and "grade" in conteudo[0]["text"]
