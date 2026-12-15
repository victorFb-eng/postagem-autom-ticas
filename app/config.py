"""Configurações do sistema, lidas do arquivo .env."""

import os

from dotenv import load_dotenv

load_dotenv()

MODELO_IA = os.getenv("MODELO_IA", "claude-opus-5-5")
CAMINHO_BANCO = os.getenv("CAMINHO_BANCO", "dados/banco.sqlite3")

# Números que podem conversar com o robô no WhatsApp de teste (separados por vírgula).
# O chat "Você" (conversa consigo mesmo) sempre funciona, mesmo sem nada aqui.
NUMEROS_PERMITIDOS = [n.strip() for n in os.getenv("NUMEROS_PERMITIDOS", "").split(",") if n.strip()]
