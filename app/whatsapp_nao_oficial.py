"""Regras do WhatsApp de teste (não oficial, via neonize/whatsmeow).

Aqui ficam só as decisões: de quem é a mensagem e se o robô deve responder.
O programa que conecta no WhatsApp de verdade é o `whatsapp_teste.py`, na raiz.

ATENÇÃO: isto é só para testes. O WhatsApp não permite robôs não oficiais e
pode bloquear o número. Para lojas de verdade, vamos usar a API oficial da Meta.
"""

import re
from dataclasses import dataclass


def normalizar(numero: str) -> str:
    """Deixa só os dígitos e tira o 9º dígito de celulares do Brasil.

    O WhatsApp às vezes identifica números brasileiros sem o 9
    (ex.: 55 75 9 9999-8888 aparece como 557599998888). Assim os dois jeitos batem.
    """
    digitos = re.sub(r"\D", "", numero)
    if digitos.startswith("55") and len(digitos) == 13 and digitos[4] == "9":
        return digitos[:4] + digitos[5:]
    return digitos


@dataclass
class Origem:
    """O que importa sobre quem mandou a mensagem."""
    chat_usuario: str         # com quem é a conversa (número ou id interno)
    chat_servidor: str        # "s.whatsapp.net" (pessoa), "lid", "g.us" (grupo), "broadcast"...
    remetente_usuario: str
    remetente_alt_usuario: str  # o WhatsApp às vezes manda o número aqui e um id interno acima
    remetente_alt_servidor: str
    remetente_servidor: str
    de_mim: bool
    grupo: bool


def origem_do_evento(fonte) -> Origem:
    """Converte o MessageSource da neonize no nosso formato simples."""
    return Origem(
        chat_usuario=fonte.Chat.User,
        chat_servidor=fonte.Chat.Server,
        remetente_usuario=fonte.Sender.User,
        remetente_servidor=fonte.Sender.Server,
        remetente_alt_usuario=fonte.SenderAlt.User,
        remetente_alt_servidor=fonte.SenderAlt.Server,
        de_mim=fonte.IsFromMe,
        grupo=fonte.IsGroup,
    )


def telefone_de(origem: Origem) -> str:
    """O número de quem mandou (é a "chave" da loja no banco)."""
    if origem.remetente_servidor == "s.whatsapp.net":
        return normalizar(origem.remetente_usuario)
    if origem.remetente_alt_servidor == "s.whatsapp.net":
        return normalizar(origem.remetente_alt_usuario)
    return origem.remetente_usuario  # id interno; serve igual como identificador


def deve_responder(origem: Origem, permitidos: list[str]) -> bool:
    if origem.grupo or origem.chat_servidor in ("g.us", "broadcast", "newsletter"):
        return False

    if origem.de_mim:
        # Mensagens que EU mandei: só valem no chat "Você" (conversa comigo mesmo).
        # Nas conversas com clientes e amigos o robô fica quieto.
        return origem.chat_usuario in (origem.remetente_usuario, origem.remetente_alt_usuario)

    numeros = {normalizar(origem.remetente_usuario), normalizar(origem.remetente_alt_usuario)}
    return any(normalizar(p) in numeros for p in permitidos)
