"""Testa a ligação com o Instagram, passo a passo.

  python instagram_teste.py
      Confere se o token funciona e mostra o @ da conta. Não posta nada.

  python instagram_teste.py --previa fotos/foto1.png
      Mostra a foto nos 4 formatos (desfocado, branco, preto, cortar), salvos em
      saida/previa_<formato>.jpg. Escolha um e coloque em FORMATO_FOTO no .env. Não posta nada.

  python instagram_teste.py --postar fotos/foto1.png "Legenda de teste"
      Posta de verdade, na conta do token.
"""

import os
import sys

from app import config
from app.imagem import FORMATOS, preparar_para_instagram
from app.instagram import ErroInstagram, HospedagemImgBB, PublicadorInstagram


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

    try:
        publicador = PublicadorInstagram(
            token=config.INSTAGRAM_TOKEN,
            hospedagem=HospedagemImgBB(config.IMGBB_API_KEY) if config.IMGBB_API_KEY else None,
            usuario_id=config.INSTAGRAM_USUARIO_ID,
            versao_api=config.INSTAGRAM_VERSAO_API,
            formato_foto=config.FORMATO_FOTO,
        )
        conta = publicador.quem_sou_eu()
        print(f"✅ Token funcionando! Conta: @{conta.get('username')} (id {publicador.usuario_id})")

        if args[:1] == ["--postar"] and len(args) == 3:
            if publicador.hospedagem is None:
                raise ErroInstagram("Falta IMGBB_API_KEY no .env (crie em api.imgbb.com).")
            print("Postando...")
            print("✅ Postado:", publicador.publicar(args[1], args[2]))
        elif args:
            print(__doc__)
    except ErroInstagram as erro:
        print("❌", erro)
        sys.exit(1)


if __name__ == "__main__":
    main()
