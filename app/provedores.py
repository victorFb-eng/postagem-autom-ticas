"""Escolhe qual IA usar, de acordo com PROVEDOR_IA no .env."""

import os

from .config import MODELO_IA, PROVEDOR_IA

# Provedores no "formato OpenAI": endereço da API e nome da variável da chave.
COMPATIVEIS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),  # Grok
}


def criar_gerador(sem_ia: bool = False):
    if sem_ia:
        from simulador import GeradorFalso
        return GeradorFalso()

    if PROVEDOR_IA == "anthropic":
        from .ia import GeradorClaude
        return GeradorClaude(modelo=MODELO_IA or "claude-opus-5-5")

    if PROVEDOR_IA in COMPATIVEIS:
        from .ia_compativel import GeradorCompativel
        base_url, variavel_chave = COMPATIVEIS[PROVEDOR_IA]
        return GeradorCompativel(base_url, os.getenv(variavel_chave, ""), MODELO_IA)

    raise RuntimeError(
        f"PROVEDOR_IA '{PROVEDOR_IA}' desconhecido. Use: anthropic, " + ", ".join(COMPATIVEIS)
    )
