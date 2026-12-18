"""Testa a ligação com o Instagram, passo a passo.

  python instagram_teste.py
      Confere se o token funciona e mostra o @ da conta. Não posta nada.

  python instagram_teste.py --previa fotos/foto1.png
      Mostra a foto nos 4 formatos (desfocado, branco, preto, cortar), salvos em
      saida/previa_<formato>.jpg. Escolha um e coloque em FORMATO_FOTO no .env. Não posta nada.

  python instagram_teste.py --story fotos/foto1.png "iPhone 15 Pro" "R$ 4.999"
      Mostra a arte do story nos 3 modelos (simples, limpo, completo), salvos em
      saida/story_<modelo>.jpg. Usa a logo e a cor já salvas pelo WhatsApp, se houver.
      O nome e o preço são opcionais. Não posta nada.

  python instagram_teste.py --postar fotos/foto1.png "Legenda de teste"
      Posta de verdade, na conta do token.
"""

import os
import sys

from app import config
from app.banco import Banco
from app.imagem import FORMATOS, MODELOS_STORY, montar_story, preparar_para_instagram
from app.instagram import ErroInstagram, PublicadorInstagram, criar_hospedagem


def main():
    args = sys.argv[1:]

    if args[:1] == ["--previa"] and len(args) == 2:
        with open(args[1], "rb") as f:
            dados = f.read()
        os.makedirs("saida", exist_ok=True)
        for formato in FORMATOS:
            with open(f"saida/previa_{formato}.jpg", "wb") as f:
                f.write(preparar_para_instagram(dados, formato))
            marca = "  <- atual" if formato == config.FORMATO_FOTO else ""
            print(f"saida/previa_{formato}.jpg{marca}")
        print("\nEscolha um e coloque em FORMATO_FOTO no .env (ex.: FORMATO_FOTO=cortar).")
        return

    if args[:1] == ["--story"] and 2 <= len(args) <= 4:
        with open(args[1], "rb") as f:
            dados = f.read()
        titulo = args[2] if len(args) > 2 else "Nome do produto"
        preco = args[3] if len(args) > 3 else ""
        loja = _loja_com_logo()
        logo = None
        if loja and loja.logo_caminho and os.path.exists(loja.logo_caminho):
            with open(loja.logo_caminho, "rb") as f:
                logo = f.read()
        os.makedirs("saida", exist_ok=True)
        for modelo in MODELOS_STORY:
            arte = montar_story(dados, titulo, preco, assinatura=loja.nome if loja else "Minha loja",
                                logo=logo, cor=loja.cor_marca if loja else "", modelo=modelo)
            with open(f"saida/story_{modelo}.jpg", "wb") as f:
                f.write(arte)
            marca = "  <- atual" if loja and modelo == loja.modelo_story else ""
            print(f"saida/story_{modelo}.jpg{marca}")
        print("\nPara escolher, mande no WhatsApp: story simples, story limpo ou story completo.")
        return

    try:
        publicador = PublicadorInstagram(
            token=config.INSTAGRAM_TOKEN,
            hospedagem=criar_hospedagem(config.IMGBB_API_KEY),
            usuario_id=config.INSTAGRAM_USUARIO_ID,
            versao_api=config.INSTAGRAM_VERSAO_API,
            formato_foto=config.FORMATO_FOTO,
        )
        conta = publicador.quem_sou_eu()
        print(f"✅ Token funcionando! Conta: @{conta.get('username')} (id {publicador.usuario_id})")

        if args[:1] == ["--postar"] and len(args) == 3:
            print("Postando...")
            print("✅ Postado:", publicador.publicar(args[1], args[2]))
        elif args:
            print(__doc__)
    except ErroInstagram as erro:
        print("❌", erro)
        sys.exit(1)


def _loja_com_logo():
    """A loja cadastrada (de preferência uma que já mandou a logo), para usar logo, nome e cor."""
    banco = Banco(config.CAMINHO_BANCO)
    linhas = banco.con.execute(
        "SELECT telefone FROM lojas ORDER BY (logo_caminho IS NULL OR logo_caminho = '')"
    ).fetchall()
    return banco.buscar_loja(linhas[0][0]) if linhas else None


if __name__ == "__main__":
    main()
