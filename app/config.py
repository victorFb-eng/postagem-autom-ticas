"""Configurações do sistema, lidas do arquivo .env."""

import os

from dotenv import load_dotenv

load_dotenv()

# Qual IA usar: anthropic (Claude), groq ou xai (Grok).
PROVEDOR_IA = os.getenv("PROVEDOR_IA", "anthropic").strip().lower()
MODELO_IA = os.getenv("MODELO_IA", "").strip()
# Tamanho máximo da resposta no Groq/Grok. O plano grátis do Groq limita isso por minuto;
# se der erro 429 "Request too large", diminua. Se a legenda vier cortada, aumente.
MAX_TOKENS_IA = int(os.getenv("MAX_TOKENS_IA", "800"))
CAMINHO_BANCO = os.getenv("CAMINHO_BANCO", "dados/banco.sqlite3")

# Números que podem conversar com o robô no WhatsApp de teste (separados por vírgula).
# O chat "Você" (conversa consigo mesmo) sempre funciona, mesmo sem nada aqui.
NUMEROS_PERMITIDOS = [n.strip() for n in os.getenv("NUMEROS_PERMITIDOS", "").split(",") if n.strip()]
