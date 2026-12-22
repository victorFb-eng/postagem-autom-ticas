"""Gerador de legendas para APIs no "formato OpenAI": Groq, Grok (xAI) e outras.

Usa as mesmas instruções do gerador do Claude (app/ia.py), então a legenda
segue as mesmas regras. Só muda o jeito de conversar com a API.
"""

import base64
import json
import logging
import re

from openai import OpenAI
from pydantic import ValidationError

from .banco import Loja
from .config import MAX_TOKENS_IA
from .arte import POSICOES_LOGO, POSICOES_TEXTO, FORMATO_JSON_ARTE, INSTRUCOES_ARTE, INSTRUCOES_EXEMPLO, AjusteArte, montar_pedido_arte
from .ia import INSTRUCOES, Legenda, _limpar_hashtags, _montar_pedido
from .imagem import montar_mosaico

# O plano grátis do Groq aceita pouco por minuto e cada foto gasta muito.
# No carrossel, as fotos vão juntas num mosaico (uma imagem só, numerada).
MAX_FOTOS_IA = 9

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
        mais_imagens: list[tuple[bytes, str]] | None = None,
    ) -> dict:
        fotos = [(imagem, tipo_imagem), *(mais_imagens or [])]
        pedido = _montar_pedido(loja, estilo, texto_do_lojista, legenda_anterior, ajustes,
                                len(fotos), min(len(fotos), MAX_FOTOS_IA))
        if len(fotos) > 1:
            pedido += ("\nAs fotos estão juntas numa imagem só, em grade, cada uma com o seu "
                       "número no canto (a foto 1 é a primeira do carrossel).")
            fotos = [(montar_mosaico([d for d, _ in fotos[:MAX_FOTOS_IA]]), "image/jpeg")]
        imagens = [
            {"type": "image_url",
             "image_url": {"url": f"data:{tipo};base64,{base64.standard_b64encode(dados).decode('utf-8')}"}}
            for dados, tipo in fotos
        ]
        mensagens = [
            {"role": "system", "content": INSTRUCOES + FORMATO_JSON},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": pedido},
                    *imagens,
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
        if "qwen" in self.modelo.lower():
            # Os modelos Qwen "pensam em voz alta" antes de responder, e isso gasta o limite de
            # tamanho da resposta. "/no_think" pede para responder direto.
            mensagens[0] = {**mensagens[0], "content": mensagens[0]["content"] + "\n/no_think"}
        motivo = "a IA respondeu fora do formato esperado"
        for _ in range(2):
            resposta = self.cliente.chat.completions.create(
                model=self.modelo, messages=mensagens, max_tokens=MAX_TOKENS_IA,
            )
            texto = resposta.choices[0].message.content or ""
            ajuste = _ler_json(texto, AjusteArte) or _ajuste_tolerante(texto)
            if ajuste:
                return ajuste
            if resposta.choices[0].finish_reason == "length":
                motivo = "a resposta da IA foi cortada no meio (limite de tamanho, MAX_TOKENS_IA)"
            log.warning("Resposta da IA que não deu para ler (%s): %s", motivo, texto[:600])
        raise RuntimeError(motivo)


log = logging.getLogger("robo")


def _ajuste_tolerante(texto: str) -> dict | None:
    """Plano B para modelos pequenos: aproveita o JSON mesmo com pequenos erros de formato.

    Ex.: "topo-centro" em vez de "topo_centro", número ou true/false entre aspas.
    Os valores ainda passam pela conferência de app/arte.py (aplicar) antes de valer.
    """
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL)
    achado = re.search(r"\{.*\}", texto, re.DOTALL)
    if not achado:
        return None
    try:
        dados = json.loads(achado.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(dados, dict):
        return None
    limpo: dict = {}
    for chave, valor in dados.items():
        chave = str(chave).strip().lower()
        if valor in (None, ""):
            continue
        if isinstance(valor, str):
            v = valor.strip().lower().replace("-", "_").replace(" ", "_")
            if chave in ("logo_posicao", "texto_posicao", "texto_alinhamento", "texto_estilo",
                         "fonte", "chamada_posicao"):
                valor = v
            elif chave in ("chamada", "resposta", "titulo", "preco"):
                valor = valor.strip()
            elif v in ("true", "sim", "false", "nao", "não"):
                valor = v in ("true", "sim")
            elif chave in ("logo_tamanho", "texto_tamanho", "escurecer"):
                try:
                    valor = float(v.replace(",", "."))
                except ValueError:
                    continue
        if chave == "logo_posicao" and valor not in POSICOES_LOGO:
            continue
        if chave == "texto_posicao" and valor not in POSICOES_TEXTO:
            continue
        limpo[chave] = valor
    limpo.setdefault("resposta", "Feito ✅")
    limpo["entendeu"] = bool(limpo.get("entendeu", len(limpo) > 1))
    return limpo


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
