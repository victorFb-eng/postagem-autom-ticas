"""Monta o "jeito da loja" a partir do histórico.

A ideia é simples: em vez de treinar um modelo, a gente mostra para a IA,
a cada pedido, o que essa loja já aprovou e o que ela costuma pedir para mudar.
Quanto mais a loja usa, mais exemplos a IA tem e mais ela acerta de primeira.
"""

from .banco import Banco, Loja


def montar_estilo(banco: Banco, loja: Loja) -> str:
    partes: list[str] = []

    if loja.observacoes:
        partes.append(f"Preferências que a própria loja informou:\n{loja.observacoes}")

    ajustes = banco.ajustes_recentes(loja.telefone)
    if ajustes:
        lista = "\n".join(f"- {a}" for a in ajustes)
        partes.append(
            "Pedidos de ajuste que a loja fez em legendas anteriores (do mais recente ao mais"
            " antigo). Eles mostram o gosto da loja; aplique-os de primeira:\n" + lista
        )

    antigas = banco.legendas_importadas(loja.telefone)
    if antigas:
        exemplos = "\n\n".join(f"- {a}" for a in antigas)
        partes.append(
            "Legendas que a própria loja escreveu no Instagram antes de usar o sistema. É o jeito"
            " dela de escrever: imite o tom, o tamanho, os emojis e o jeito de chamar o cliente"
            " (mas não copie frases):\n" + exemplos
        )

    aprovadas = banco.legendas_aprovadas(loja.telefone)
    if aprovadas:
        exemplos = "\n\n".join(
            f"[{a['produto']}]\n{a['legenda']}\n{a['hashtags']}" for a in aprovadas
        )
        partes.append(
            "Legendas que a loja aprovou e postou. Siga o mesmo tom, tamanho e uso de emojis"
            " (mas não copie frases):\n" + exemplos
        )

    if not partes:
        return ("Esta loja ainda não tem histórico. Use um tom próximo e descontraído,"
                " com frases curtas, como uma loja de bairro falando com os clientes.")
    return "\n\n".join(partes)
