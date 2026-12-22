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

    def publicar_carrossel(self, imagens: list[str], texto: str) -> str:
        """Publica várias fotos num post só (carrossel) e devolve o link."""
        ...

    def publicar_story(self, imagem_caminho: str) -> str:
        """Publica um story com a arte já pronta (JPEG 1080x1920)."""
        ...

    def legendas_antigas(self, limite: int = 20) -> list[str]:
        """Legendas dos posts que a conta já tem (para a IA aprender o jeito da loja)."""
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

    def publicar_carrossel(self, imagens: list[str], texto: str) -> str:
        destino = os.path.join(self.pasta, datetime.now().strftime("%Y%m%d-%H%M%S") + "-carrossel")
        os.makedirs(destino, exist_ok=True)
        for numero, caminho in enumerate(imagens, start=1):
            extensao = os.path.splitext(caminho)[1] or ".jpg"
            shutil.copy(caminho, os.path.join(destino, f"foto{numero}{extensao}"))
        with open(os.path.join(destino, "legenda.txt"), "w", encoding="utf-8") as f:
            f.write(texto)
        return destino

    def legendas_antigas(self, limite: int = 20) -> list[str]:
        return []  # o publicador falso não tem Instagram para ler

    def publicar_story(self, imagem_caminho: str) -> str:
        destino = os.path.join(self.pasta, datetime.now().strftime("%Y%m%d-%H%M%S") + "-story")
        os.makedirs(destino, exist_ok=True)
        shutil.copy(imagem_caminho, os.path.join(destino, "story.jpg"))
        return destino
