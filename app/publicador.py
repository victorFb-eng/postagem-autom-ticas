"""Quem publica o post.

Por enquanto só existe o PublicadorFake, que salva o post numa pasta em vez de
postar. Na etapa 3 entra o PublicadorInstagram, com a mesma função `publicar`,
e o resto do sistema não precisa mudar nada.
"""

import os
import shutil
from datetime import datetime
from typing import Protocol


class Publicador(Protocol):
    def publicar(self, imagem_caminho: str, texto: str) -> str:
        """Publica e devolve um link ou identificador do post."""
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
