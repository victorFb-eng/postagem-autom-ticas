"""Gerador de legendas para APIs no "formato OpenAI": Groq, Grok (xAI) e outras.

Usa as mesmas instruções do gerador do Claude (app/ia.py), então a legenda
segue as mesmas regras. Só muda o jeito de conversar com a API.
"""

import base64
import json
import re

from openai import OpenAI
from pydantic import ValidationError

from .banco import Loja
from .config import MAX_TOKENS_IA
from .arte import FORMATO_JSON_ARTE, INSTRUCOES_ARTE, INSTRUCOES_EXEMPLO, AjusteArte, montar_pedido_arte
from .ia import INSTRUCOES, Legenda, _limpar_hashtags, _montar_pedido

FORMATO_JSON = """

Responda SOMENTE com um JSON neste formato, sem texto antes ou depois:
{"produto": "...", "legenda": "...", "hashtags": ["#...", "#..."], "titulo_story": "...", "preco": ""}"""


class GeradorCompativel:
    def __init__(self, base_url: str, api_key: str, modelo: str, cliente: OpenAI | None = None):
        if not api_key:
            raise RuntimeError("Falta a chave da IA no .env (veja o .env.example).")
        if not modelo:
            raise RuntimeError("Falta o MODELO_IA no .env. Rode: python listar_modelos.py")
        self.cliente = cliente or OpenAI(base_url=base_url, api_key=api_key)
        self.modelo = modelo

    def gerar(
        self,
        imagem: bytes,
        tipo_imagem: str,
        loja: Loja,
        estilo: str,
        texto_do_lojista: str = "",
        legenda_anterior: dict | None = None,
        ajustes: list[str] | None = None,
    ) -> dict:
        pedido = _montar_pedido(loja, estilo, texto_do_lojista, legenda_anterior, ajustes)
        foto = f"data:{tipo_imagem};base64,{base64.standard_b64encode(imagem).decode('utf-8')}"
        mensagens = [
            {"role": "system", "content": INSTRUCOES + FORMATO_JSON},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": pedido},
                    {"type": "image_url", "image_url": {"url": foto}},
                ],
            },
        ]

        # Modelos menores às vezes erram o formato: tenta duas vezes antes de desistir.
        for _ in range(2):
            resposta = self.cliente.chat.completions.create(
                model=self.modelo, messages=mensagens, max_tokens=MAX_TOKENS_IA,
            )
            texto = resposta.choices[0].message.content or ""
            legenda = _ler_json(texto)
            if legenda:
                legenda["hashtags"] = _limpar_hashtags(legenda["hashtags"])
                return legenda
        raise RuntimeError("A IA respondeu fora do formato esperado.")

    def ajustar_arte(self, pedido: str, atual: dict) -> dict:
        return self._pedir_ajuste([
            {"role": "system", "content": INSTRUCOES_ARTE + FORMATO_JSON_ARTE},
            {"role": "user", "content": montar_pedido_arte(pedido, atual)},
        ])

    def copiar_arte(self, imagem: bytes, tipo_imagem: str) -> dict:
        foto = f"data:{tipo_imagem};base64,{base64.standard_b64encode(imagem).decode('utf-8')}"
        return self._pedir_ajuste([
            {"role": "system", "content": INSTRUCOES_EXEMPLO + FORMATO_JSON_ARTE},
            {"role": "user", "content": [
                {"type": "text", "text": "Descreva o layout desta arte."},
                {"type": "image_url", "image_url": {"url": foto}},
            ]},
        ])

    def _pedir_ajuste(self, mensagens: list) -> dict:
        for _ in range(2):
            resposta = self.cliente.chat.completions.create(
                model=self.modelo, messages=mensagens, max_tokens=MAX_TOKENS_IA,
            )
            ajuste = _ler_json(resposta.choices[0].message.content or "", AjusteArte)
            if ajuste:
                return ajuste
        raise RuntimeError("A IA respondeu fora do formato esperado.")


def _ler_json(texto: str, modelo=Legenda) -> dict | None:
    """Acha o JSON na resposta (mesmo se vier com texto ou ```json em volta)."""
    # Alguns modelos "pensam em voz alta" dentro de <think>...</think> antes de responder.
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL)
    achado = re.search(r"\{.*\}", texto, re.DOTALL)
    if not achado:
        return None
    try:
        return modelo.model_validate(json.loads(achado.group(0))).model_dump(exclude_none=True)
    except (json.JSONDecodeError, ValidationError):
        return None
