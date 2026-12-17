"""Prepara a foto para o Instagram.

O Instagram só aceita posts com proporção entre 4:5 (em pé) e 1,91:1 (deitada).
Foto de celular costuma ser 9:16, bem mais alta, e seria recusada. Há quatro
jeitos de resolver (FORMATO_FOTO no .env):

  desfocado  foto inteira no centro, laterais com a própria foto desfocada (padrão)
  branco     foto inteira no centro, laterais brancas
  preto      foto inteira no centro, laterais pretas
  cortar     corta o excesso (em cima e embaixo, ou nos lados) e preenche o post todo
"""

import io

from PIL import Image, ImageFilter, ImageOps

PROPORCAO_MIN = 4 / 5     # largura / altura: o mais "em pé" permitido
PROPORCAO_MAX = 1.91      # o mais "deitado" permitido
LARGURA_MAX = 1440
FORMATOS = ("desfocado", "branco", "preto", "cortar")


def preparar_para_instagram(dados: bytes, formato: str = "desfocado") -> bytes:
    """Recebe a foto (qualquer formato) e devolve um JPEG pronto para postar."""
    if formato not in FORMATOS:
        raise ValueError(f"FORMATO_FOTO '{formato}' desconhecido. Use: {', '.join(FORMATOS)}")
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
        if formato == "cortar":
            # Mantém a largura (ou a altura) e corta o que sobra, pelo centro.
            alvo = PROPORCAO_MIN if proporcao < PROPORCAO_MIN else PROPORCAO_MAX
            corte = (largura, round(largura / alvo)) if proporcao < PROPORCAO_MIN else (round(altura * alvo), altura)
            foto = ImageOps.fit(foto, corte)
        else:
            if formato == "desfocado":
                fundo = ImageOps.fit(foto, tela).filter(ImageFilter.GaussianBlur(40))
            else:
                fundo = Image.new("RGB", tela, "white" if formato == "branco" else "black")
            fundo.paste(foto, ((tela[0] - largura) // 2, (tela[1] - altura) // 2))
            foto = fundo

    if foto.width > LARGURA_MAX:
        foto = foto.resize((LARGURA_MAX, round(foto.height * LARGURA_MAX / foto.width)), Image.LANCZOS)

    saida = io.BytesIO()
    foto.save(saida, "JPEG", quality=90)
    return saida.getvalue()
