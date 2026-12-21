"""Simulador de WhatsApp no terminal.

Você conversa com o robô como se fosse o WhatsApp:
  - digite um texto normal para responder
  - digite  /foto caminho/da/foto.jpg  (pode escrever algo depois) para "mandar" uma foto
  - digite  /sair  para fechar

Uso:
  python simulador.py              -> usa a IA de verdade (a configurada no .env)
  python simulador.py --sem-ia     -> usa uma IA falsa, só para testar o fluxo de graça
"""

import mimetypes
import shlex
import sys

from app.banco import Banco
from app.config import CAMINHO_BANCO
from app.conversa import Conversa, Imagem, Mensagem

TELEFONE_TESTE = "5500000000000"


class GeradorFalso:
    """Finge ser a IA. Útil para testar a conversa sem gastar nada."""

    def gerar(self, imagem, tipo_imagem, loja, estilo, texto_do_lojista="",
              legenda_anterior=None, ajustes=None):
        extra = f" Ajustes aplicados: {'; '.join(ajustes)}." if ajustes else ""
        return {
            "produto": "produto de teste",
            "legenda": f"Legenda de teste para {loja.nome}. {texto_do_lojista}{extra}".strip(),
            "hashtags": ["#teste", "#lojateste"],
            "titulo_story": "Produto de teste",
            "preco": "R$ 99,90" if "R$" in texto_do_lojista else "",
        }


    def copiar_arte(self, imagem, tipo_imagem):
        return {"entendeu": True, "resposta": "(teste) Copiei: logo no centro e texto centralizado.",
                "logo_posicao": "topo_centro", "texto_alinhamento": "centro"}

    def ajustar_arte(self, pedido, atual):
        from app.arte import interpretar_simples
        return interpretar_simples(pedido, atual)


def main():
    from app.provedores import criar_gerador, criar_publicador
    gerador = criar_gerador(sem_ia="--sem-ia" in sys.argv)

    conversa = Conversa(Banco(CAMINHO_BANCO), gerador, criar_publicador())
    print("=== Simulador de WhatsApp ===  (/foto caminho.jpg  |  /sair)\n")

    while True:
        try:
            entrada = input("você > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not entrada:
            continue
        if entrada == "/sair":
            break

        msg = Mensagem(telefone=TELEFONE_TESTE, texto=entrada)
        if entrada.startswith("/foto"):
            partes = shlex.split(entrada)
            if len(partes) < 2:
                print("Use: /foto caminho/da/foto.jpg [texto opcional]")
                continue
            caminho = partes[1]
            try:
                with open(caminho, "rb") as f:
                    msg.imagem = f.read()
            except OSError as erro:
                print(f"Não consegui abrir a foto: {erro}")
                continue
            msg.tipo_imagem = mimetypes.guess_type(caminho)[0] or "image/jpeg"
            msg.texto = " ".join(partes[2:])
            print("(gerando legenda...)")

        for resposta in conversa.receber(msg):
            if isinstance(resposta, Imagem):
                print(f"\nrobô > [imagem: {resposta.caminho}] {resposta.legenda}\n")
            else:
                print(f"\nrobô > {resposta}\n")


if __name__ == "__main__":
    main()
