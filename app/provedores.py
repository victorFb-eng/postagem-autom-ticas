"""Escolhe qual IA usar (PROVEDOR_IA) e onde postar (PUBLICADOR), de acordo com o .env."""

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


def criar_publicador():
    from . import config

    if config.PUBLICADOR == "fake":
        from .publicador import PublicadorFake
        return PublicadorFake()

    if config.PUBLICADOR == "instagram":
        from .instagram import PublicadorInstagram, criar_hospedagem
        return PublicadorInstagram(
            token=config.INSTAGRAM_TOKEN,
            hospedagem=criar_hospedagem(config.IMGBB_API_KEY),
            usuario_id=config.INSTAGRAM_USUARIO_ID,
            versao_api=config.INSTAGRAM_VERSAO_API,
            formato_foto=config.FORMATO_FOTO,
        )

    raise RuntimeError(f"PUBLICADOR '{config.PUBLICADOR}' desconhecido. Use: fake ou instagram")
