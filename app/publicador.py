"""Quem publica o post.

O PublicadorFake salva o post numa pasta em vez de postar. O de verdade é o
PublicadorInstagram (app/instagram.py), com a mesma função `publicar`.
Qual dos dois é usado depende de PUBLICADOR no .env.
"""

import os
import shutil
from datetime import datetime
from typing import Protocol


class Publicador(Protocol):
    def publicar(self, imagem_caminho: str, texto: str) -> str:
        """Publica no feed e devolve um link ou identificador do post."""
        ...

    def publicar_story(self, imagem_caminho: str) -> str:
        """Publica um story com a arte já pronta (JPEG 1080x1920)."""
        ...


class PublicadorFake:
    def __init__(self, pasta: str = "saida"):
        self.pasta = pasta

    def publicar(self, imagem_caminho: str, texto: str) -> str:
        nome = datetime.now().strftime("%Y%m%d-%H%M%S")
        destino = os.path.join(self.pasta, nome)
        os.makedirs(destino, exist_ok=True)
        extensao = os.path.splitext(imagem_caminho)[1] or ".jpg"
        shutil.copy(imagem_caminho, os.path.join(destino, "foto" + extensao))
        with open(os.path.join(destino, "legenda.txt"), "w", encoding="utf-8") as f:
            f.write(texto)
        return destino

    def publicar_story(self, imagem_caminho: str) -> str:
        destino = os.path.join(self.pasta, datetime.now().strftime("%Y%m%d-%H%M%S") + "-story")
        os.makedirs(destino, exist_ok=True)
        shutil.copy(imagem_caminho, os.path.join(destino, "story.jpg"))
        return destino
