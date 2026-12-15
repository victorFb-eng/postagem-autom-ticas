"""Confere o pedido enviado à API da Anthropic, sem chamar a API de verdade."""

import json

import anthropic
import httpx2 as httpx  # biblioteca HTTP usada pelo SDK da Anthropic

from app.banco import Loja
from app.ia import GeradorClaude, _limpar_hashtags


def test_pedido_e_resposta():
    enviados = []

    def api_falsa(request: httpx.Request) -> httpx.Response:
        enviados.append(json.loads(request.content))
        resposta = {"produto": "vestido floral", "legenda": "Novidade!",
                    "hashtags": ["#moda", "moda", "#Moda", "#look feminino"]}
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": json.dumps(resposta)}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 10},
        })

    cliente = anthropic.Anthropic(api_key="teste", http_client=httpx.Client(transport=httpx.MockTransport(api_falsa)))
    loja = Loja(telefone="1", nome="Loja da Ana", ramo="roupas", cidade="Feira de Santana")
    legenda = GeradorClaude(cliente).gerar(b"img", "image/jpeg", loja, "tom divertido", "R$ 89,90")

    corpo = enviados[0]
    assert corpo["model"] == "claude-opus-5-5"
    assert corpo["messages"][0]["content"][0]["type"] == "image"
    pedido = corpo["messages"][0]["content"][1]["text"]
    assert "Feira de Santana" in pedido and "tom divertido" in pedido and "R$ 89,90" in pedido
    assert legenda["produto"] == "vestido floral"
    assert legenda["hashtags"] == ["#moda", "#lookfeminino"]


def test_limpar_hashtags():
    assert _limpar_hashtags(["a", "#a", " #b c "]) == ["#a", "#bc"]
