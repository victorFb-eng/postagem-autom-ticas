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
import os
import shlex
import sys

from app.banco import Banco
from app.config import CAMINHO_BANCO
from app.conversa import Conversa, Imagem, Mensagem

TELEFONE_TESTE = "5500000000000"


class GeradorFalso:
    """Finge ser a IA. Útil para testar a conversa sem gastar nada."""

    def gerar(self, imagem, tipo_imagem, loja, estilo, texto_do_lojista="",
              legenda_anterior=None, ajustes=None, mais_imagens=None):
        extra = f" Ajustes aplicados: {'; '.join(ajustes)}." if ajustes else ""
        if mais_imagens:
            extra += f" Carrossel com {len(mais_imagens) + 1} fotos."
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
    print("=== Simulador de WhatsApp ===  (/foto caminho.jpg [mais fotos...] [texto]  |  /sair)\n")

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
            # Vários caminhos seguidos = várias fotos (carrossel). O resto é o texto.
            caminhos = [partes[1]]
            for parte in partes[2:]:
                if not os.path.isfile(parte):
                    break
                caminhos.append(parte)
            try:
                fotos = []
                for caminho in caminhos:
                    with open(caminho, "rb") as f:
                        fotos.append((f.read(), mimetypes.guess_type(caminho)[0] or "image/jpeg"))
            except OSError as erro:
                print(f"Não consegui abrir a foto: {erro}")
                continue
            msg.imagem, msg.tipo_imagem = fotos[0]
            msg.mais_imagens = fotos[1:]
            msg.texto = " ".join(partes[1 + len(caminhos):])
            print(f"({conversa.aviso_de_espera(msg) or 'processando...'})")

        for resposta in conversa.receber(msg):
            if isinstance(resposta, Imagem):
                print(f"\nrobô > [imagem: {resposta.caminho}] {resposta.legenda}\n")
            else:
                print(f"\nrobô > {resposta}\n")


if __name__ == "__main__":
    main()
