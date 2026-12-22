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
# Segundos que o robô espera por mais fotos antes de responder (várias fotos = carrossel).
ESPERA_FOTOS = float(os.getenv("ESPERA_FOTOS", "5"))
NUMEROS_PERMITIDOS = [n.strip() for n in os.getenv("NUMEROS_PERMITIDOS", "").split(",") if n.strip()]

# Onde postar: "fake" (salva na pasta saida/) ou "instagram".
PUBLICADOR = os.getenv("PUBLICADOR", "fake").strip().lower()
INSTAGRAM_TOKEN = os.getenv("INSTAGRAM_TOKEN", "").strip()
INSTAGRAM_USUARIO_ID = os.getenv("INSTAGRAM_USUARIO_ID", "").strip()  # vazio = descobre sozinho
INSTAGRAM_VERSAO_API = os.getenv("INSTAGRAM_VERSAO_API", "").strip()  # ex.: v25.0; vazio = padrão
IMGBB_API_KEY = os.getenv("IMGBB_API_KEY", "").strip()
# Como encaixar a foto no formato do Instagram: desfocado, branco, preto ou cortar.
FORMATO_FOTO = os.getenv("FORMATO_FOTO", "cortar").strip().lower()
