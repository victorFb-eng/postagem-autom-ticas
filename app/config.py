"""Configurações do sistema, lidas do arquivo .env."""

import os

from dotenv import load_dotenv

load_dotenv()

# Qual IA usar: anthropic (Claude), groq ou xai (Grok).
PROVEDOR_IA = os.getenv("PROVEDOR_IA", "anthropic").strip().lower()
MODELO_IA = os.getenv("MODELO_IA", "").strip()
CAMINHO_BANCO = os.getenv("CAMINHO_BANCO", "dados/banco.sqlite3")

# Números que podem conversar com o robô no WhatsApp de teste (separados por vírgula).
# O chat "Você" (conversa consigo mesmo) sempre funciona, mesmo sem nada aqui.
NUMEROS_PERMITIDOS = [n.strip() for n in os.getenv("NUMEROS_PERMITIDOS", "").split(",") if n.strip()]
