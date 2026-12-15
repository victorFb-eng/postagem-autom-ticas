"""Configurações do sistema, lidas do arquivo .env."""

import os

from dotenv import load_dotenv

load_dotenv()

MODELO_IA = os.getenv("MODELO_IA", "claude-opus-5-5")
CAMINHO_BANCO = os.getenv("CAMINHO_BANCO", "dados/banco.sqlite3")
