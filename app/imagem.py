"""Prepara a foto para o Instagram.

O Instagram só aceita posts com proporção entre 4:5 (em pé) e 1,91:1 (deitada).
Foto de celular costuma ser 9:16, bem mais alta, e seria recusada. Em vez de
cortar (e talvez cortar o produto), a gente encaixa a foto inteira e preenche
as laterais com a própria foto desfocada, como os apps de edição fazem.
"""

import io

from PIL import Image, ImageFilter, ImageOps

PROPORCAO_MIN = 4 / 5     # largura / altura: o mais "em pé" permitido
PROPORCAO_MAX = 1.91      # o mais "deitado" permitido
LARGURA_MAX = 1440


def preparar_para_instagram(dados: bytes) -> bytes:
    """Recebe a foto (qualquer formato) e devolve um JPEG pronto para postar."""
    foto = Image.open(io.BytesIO(dados))
    foto = ImageOps.exif_transpose(foto).convert("RGB")  # gira certo e tira transparência

    largura, altura = foto.size
    proporcao = largura / altura
    if proporcao < PROPORCAO_MIN:
        tela = (round(altura * PROPORCAO_MIN), altura)        # alarga
    elif proporcao > PROPORCAO_MAX:
        tela = (largura, round(largura / PROPORCAO_MAX))      # aumenta a altura
    else:
        tela = (largura, altura)

    if tela != foto.size:
        fundo = ImageOps.fit(foto, tela).filter(ImageFilter.GaussianBlur(40))
        fundo.paste(foto, ((tela[0] - largura) // 2, (tela[1] - altura) // 2))
        foto = fundo

    if foto.width > LARGURA_MAX:
        foto = foto.resize((LARGURA_MAX, round(foto.height * LARGURA_MAX / foto.width)), Image.LANCZOS)

    saida = io.BytesIO()
    foto.save(saida, "JPEG", quality=90)
    return saida.getvalue()
