"""Mostra os modelos que a sua chave pode usar no provedor escolhido no .env.

Uso:  python listar_modelos.py

Procure um modelo que aceite IMAGEM (na documentação do provedor costuma
aparecer como "vision" ou "multimodal") e coloque o nome dele em MODELO_IA.
"""

import os

from openai import OpenAI

from app.config import PROVEDOR_IA
from app.provedores import COMPATIVEIS

if PROVEDOR_IA not in COMPATIVEIS:
    raise SystemExit(f"Este script é para: {', '.join(COMPATIVEIS)}. No .env está PROVEDOR_IA={PROVEDOR_IA}")

base_url, variavel_chave = COMPATIVEIS[PROVEDOR_IA]
cliente = OpenAI(base_url=base_url, api_key=os.getenv(variavel_chave, ""))
print(f"Modelos disponíveis em {PROVEDOR_IA}:\n")
for modelo in sorted(m.id for m in cliente.models.list()):
    print(" ", modelo)
