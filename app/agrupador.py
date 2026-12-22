"""Junta as fotos que chegam seguidas para virar um carrossel, sem botão nenhum.

Quando chega uma foto, o robô espera alguns segundos. Se chegar outra nesse
tempo (um álbum do WhatsApp chega assim, uma foto de cada vez), ele junta e
espera de novo. Quando as fotos param de chegar, manda tudo de uma vez:
1 foto vira post normal, 2 ou mais viram carrossel.

Num álbum, o WhatsApp avisa antes quantas fotos vêm. Aí o robô espera até
chegarem todas (ou até ESPERA_ALBUM segundos, se alguma se perder).

Se o lojista escrever um texto enquanto as fotos ainda estão chegando (ex.:
"capinhas R$ 30"), o texto vira a descrição das fotos e elas são enviadas na hora.
"""

import threading
from typing import Callable

from .conversa import Mensagem

ESPERA_PADRAO = 8.0  # segundos sem chegar foto nova para considerar que acabou
ESPERA_ALBUM = 40.0  # num álbum, o máximo para esperar as fotos que faltam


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
    def __init__(self, ao_terminar: Callable[[Mensagem], None], espera: float = ESPERA_PADRAO,
                 espera_album: float = ESPERA_ALBUM):
        self.ao_terminar = ao_terminar
        self.espera = espera
        self.espera_album = espera_album
        self._esperadas: dict[str, int] = {}  # telefone -> fotos que o álbum avisou
        self._trava = threading.Lock()
        self._pendentes: dict[str, list[Mensagem]] = {}
        self._relogios: dict[str, threading.Timer] = {}

    def esperar_album(self, telefone: str, quantidade: int):
        """O WhatsApp avisou que vem um álbum com `quantidade` fotos."""
        if quantidade <= 0:
            return
        with self._trava:
            fotos = self._pendentes.setdefault(telefone, [])
            self._esperadas[telefone] = len([m for m in fotos if m.imagem is not None]) + quantidade
            self._reiniciar_relogio(telefone)

    def adicionar_foto(self, msg: Mensagem):
        """Guarda a foto e (re)começa a contagem para esse telefone."""
        with self._trava:
            fotos = self._pendentes.setdefault(msg.telefone, [])
            fotos.append(msg)
            esperadas = self._esperadas.get(msg.telefone)
            completo = esperadas is not None and len([m for m in fotos if m.imagem is not None]) >= esperadas
            if not completo:
                self._reiniciar_relogio(msg.telefone)
        if completo:
            self.terminar(msg.telefone)  # o álbum chegou inteiro: não precisa esperar mais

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
            mensagens = self._pendentes[msg.telefone]
            mensagens.append(Mensagem(telefone=msg.telefone, texto=msg.texto))
            fotos = len([m for m in mensagens if m.imagem is not None])
            # Álbum ainda incompleto: guarda o texto e continua esperando as fotos que faltam.
            falta_foto = fotos < self._esperadas.get(msg.telefone, 1)
        if not falta_foto:
            self.terminar(msg.telefone)
        return True

    def terminar(self, telefone: str):
        """Manda agora as fotos guardadas desse telefone (se houver)."""
        with self._trava:
            relogio = self._relogios.pop(telefone, None)
            if relogio:
                relogio.cancel()
            mensagens = self._pendentes.pop(telefone, None)
            self._esperadas.pop(telefone, None)
        fotos = [m for m in mensagens or [] if m.imagem is not None]
        if fotos:
            junta = juntar(fotos)
            # Texto mandado depois das fotos também entra na descrição.
            extras = [m.texto.strip() for m in mensagens if m.imagem is None and m.texto.strip()]
            junta.texto = " ".join([junta.texto, *extras]).strip()
            self.ao_terminar(junta)

    def _reiniciar_relogio(self, telefone: str):
        antigo = self._relogios.get(telefone)
        if antigo:
            antigo.cancel()
        espera = self.espera_album if telefone in self._esperadas else self.espera
        relogio = threading.Timer(espera, self.terminar, args=[telefone])
        relogio.daemon = True
        self._relogios[telefone] = relogio
        relogio.start()
