"""Testa a ligação com o Instagram, passo a passo.

  python instagram_teste.py
      Confere se o token funciona e mostra o @ da conta. Não posta nada.

  python instagram_teste.py --previa fotos/foto1.png
      Mostra como a foto vai ficar no Instagram (salva em saida/previa.jpg). Não posta nada.

  python instagram_teste.py --postar fotos/foto1.png "Legenda de teste"
      Posta de verdade, na conta do token.
"""

import os
import sys

from app import config
from app.imagem import preparar_para_instagram
from app.instagram import ErroInstagram, HospedagemImgBB, PublicadorInstagram


def main():
    args = sys.argv[1:]

    if args[:1] == ["--previa"] and len(args) == 2:
        with open(args[1], "rb") as f:
            jpeg = preparar_para_instagram(f.read())
        os.makedirs("saida", exist_ok=True)
        with open("saida/previa.jpg", "wb") as f:
            f.write(jpeg)
        print("Prévia salva em saida/previa.jpg")
        return

    try:
        publicador = PublicadorInstagram(
            token=config.INSTAGRAM_TOKEN,
            hospedagem=HospedagemImgBB(config.IMGBB_API_KEY) if config.IMGBB_API_KEY else None,
            usuario_id=config.INSTAGRAM_USUARIO_ID,
            versao_api=config.INSTAGRAM_VERSAO_API,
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
