"""Junta as fotos que chegam seguidas para virar um carrossel, sem botão nenhum.

Quando chega uma foto, o robô espera alguns segundos. Se chegar outra nesse
tempo (um álbum do WhatsApp chega assim, uma foto de cada vez), ele junta e
espera de novo. Quando as fotos param de chegar, manda tudo de uma vez:
1 foto vira post normal, 2 ou mais viram carrossel.

Se o lojista escrever um texto enquanto as fotos ainda estão chegando (ex.:
"capinhas R$ 30"), o texto vira a descrição das fotos e elas são enviadas na hora.
"""

import threading
from typing import Callable

from .conversa import Mensagem

ESPERA_PADRAO = 5.0  # segundos sem chegar foto nova para considerar que acabou


def juntar(mensagens: list[Mensagem]) -> Mensagem:
    """Transforma várias mensagens com foto numa só (a 1ª foto + as outras)."""
    primeira = mensagens[0]
    textos = [m.texto.strip() for m in mensagens if m.texto and m.texto.strip()]
    return Mensagem(
        telefone=primeira.telefone,
        texto=" ".join(textos),
        imagem=primeira.imagem,
        tipo_imagem=primeira.tipo_imagem,
        mais_imagens=[(m.imagem, m.tipo_imagem or "image/jpeg") for m in mensagens[1:]],
    )


class AgrupadorDeFotos:
    def __init__(self, ao_terminar: Callable[[Mensagem], None], espera: float = ESPERA_PADRAO):
        self.ao_terminar = ao_terminar
        self.espera = espera
        self._trava = threading.Lock()
        self._pendentes: dict[str, list[Mensagem]] = {}
        self._relogios: dict[str, threading.Timer] = {}

    def adicionar_foto(self, msg: Mensagem):
        """Guarda a foto e (re)começa a contagem para esse telefone."""
        with self._trava:
            self._pendentes.setdefault(msg.telefone, []).append(msg)
            self._reiniciar_relogio(msg.telefone)

    def tem_fotos(self, telefone: str) -> bool:
        with self._trava:
            return telefone in self._pendentes

    def adicionar_texto(self, msg: Mensagem) -> bool:
        """Texto chegou enquanto as fotos estão chegando: vira a descrição delas.

        Devolve False se não havia fotos esperando (o texto segue o caminho normal).
        """
        with self._trava:
            if msg.telefone not in self._pendentes:
                return False
            self._pendentes[msg.telefone].append(Mensagem(telefone=msg.telefone, texto=msg.texto))
        self.terminar(msg.telefone)
        return True

    def terminar(self, telefone: str):
        """Manda agora as fotos guardadas desse telefone (se houver)."""
        with self._trava:
            relogio = self._relogios.pop(telefone, None)
            if relogio:
                relogio.cancel()
            mensagens = self._pendentes.pop(telefone, None)
        if mensagens:
            fotos = [m for m in mensagens if m.imagem is not None]
            junta = juntar(fotos)
            # Texto mandado depois das fotos também entra na descrição.
            extras = [m.texto.strip() for m in mensagens if m.imagem is None and m.texto.strip()]
            junta.texto = " ".join([junta.texto, *extras]).strip()
            self.ao_terminar(junta)

    def _reiniciar_relogio(self, telefone: str):
        antigo = self._relogios.get(telefone)
        if antigo:
            antigo.cancel()
        relogio = threading.Timer(self.espera, self.terminar, args=[telefone])
        relogio.daemon = True
        self._relogios[telefone] = relogio
        relogio.start()
