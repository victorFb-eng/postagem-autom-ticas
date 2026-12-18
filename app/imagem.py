"""Prepara a foto para o Instagram.

O Instagram só aceita posts com proporção entre 4:5 (em pé) e 1,91:1 (deitada).
Foto de celular costuma ser 9:16, bem mais alta, e seria recusada. Há quatro
jeitos de resolver (FORMATO_FOTO no .env):

  desfocado  foto inteira no centro, laterais com a própria foto desfocada (padrão)
  branco     foto inteira no centro, laterais brancas
  preto      foto inteira no centro, laterais pretas
  cortar     corta o excesso (em cima e embaixo, ou nos lados) e preenche o post todo

Também monta a arte do story (montar_story): tela em pé 9:16, foto no centro,
logo (ou nome) da loja em cima e, embaixo, o nome do produto e o preço numa
etiqueta com a cor da marca.
"""

import colorsys
import io
import re
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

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


# ---------------------------------------------------------------------------
# Arte do story
# ---------------------------------------------------------------------------
STORY = (1080, 1920)
COR_ETIQUETA = "#FFD400"   # amarelo da etiqueta de preço
# O Instagram cobre o topo (barra de progresso) e o rodapé (caixa de resposta) do story.
# Nada importante fica nessas faixas.
MARGEM_TOPO = 140
MARGEM_BAIXO = 230

# Fontes em negrito comuns no Windows e no Linux. Se nenhuma existir, usa a do Pillow.
FONTES = ("arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf")


@lru_cache(maxsize=32)
def _fonte(tamanho: int) -> ImageFont.FreeTypeFont:
    for nome in FONTES:
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def _sem_emoji(texto: str) -> str:
    """As fontes comuns não desenham emoji (viram quadradinhos), então ficam de fora."""
    texto = re.sub(r"[^\w\s.,:;!?$%&()+\-/'\"ºª°]", "", texto or "")
    return re.sub(r"\s+", " ", texto).strip()


def _quebrar_linhas(desenho, texto: str, largura_max: int, tamanho: int, max_linhas: int = 2):
    """Quebra o texto em até max_linhas; se não couber, diminui a letra."""
    while True:
        fonte = _fonte(tamanho)
        linhas, atual = [], ""
        for palavra in texto.split():
            tentativa = f"{atual} {palavra}".strip()
            if desenho.textlength(tentativa, font=fonte) <= largura_max:
                atual = tentativa
            else:
                if atual:
                    linhas.append(atual)
                atual = palavra
        if atual:
            linhas.append(atual)
        cabe = all(desenho.textlength(l, font=fonte) <= largura_max for l in linhas)
        if (len(linhas) <= max_linhas and cabe) or tamanho <= 30:
            return linhas[:max_linhas], fonte
        tamanho -= 6


def _texto_centralizado(desenho, y: int, texto: str, fonte, cor="white") -> int:
    """Escreve o texto centralizado na largura do story e devolve a altura usada."""
    caixa = desenho.textbbox((0, 0), texto, font=fonte)
    largura, altura = caixa[2] - caixa[0], caixa[3] - caixa[1]
    desenho.text(((STORY[0] - largura) // 2 - caixa[0], y - caixa[1]), texto, font=fonte, fill=cor)
    return altura


def _pixels(imagem: Image.Image):
    """Lista de pixels (o nome da função mudou nas versões novas do Pillow)."""
    if hasattr(imagem, "get_flattened_data"):
        return imagem.get_flattened_data()
    return imagem.getdata()


def preparar_logo(dados: bytes) -> bytes:
    """Deixa a logo pronta para usar: PNG com fundo transparente, cortado rente ao desenho.

    Se a logo veio como foto (o WhatsApp tira a transparência), o fundo branco
    em volta vira transparente, desde que os quatro cantos sejam brancos.
    """
    logo = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGBA")
    if logo.getextrema()[3][0] == 255:  # nenhum pixel transparente: fundo "sólido"
        cantos = [logo.getpixel(p) for p in ((0, 0), (logo.width - 1, 0),
                                             (0, logo.height - 1), (logo.width - 1, logo.height - 1))]
        if all(min(c[:3]) > 225 for c in cantos):
            logo.putdata([(r, g, b, 0) if min(r, g, b) > 225 else (r, g, b, a)
                          for r, g, b, a in _pixels(logo)])
    caixa = logo.getbbox()
    if caixa:
        logo = logo.crop(caixa)
    logo.thumbnail((1000, 1000), Image.LANCZOS)
    saida = io.BytesIO()
    logo.save(saida, "PNG")
    return saida.getvalue()


def cor_principal(dados_logo: bytes) -> str:
    """A cor mais marcante da logo (ignora branco, preto, cinza e o fundo transparente)."""
    logo = Image.open(io.BytesIO(dados_logo)).convert("RGBA")
    logo.thumbnail((200, 200))
    contagem: dict[tuple, int] = {}
    for r, g, b, a in _pixels(logo):
        if a < 128:
            continue
        cor = (r // 16 * 16 + 8, g // 16 * 16 + 8, b // 16 * 16 + 8)  # agrupa tons parecidos
        contagem[cor] = contagem.get(cor, 0) + 1
    melhor, nota_melhor = "", 0.0
    for (r, g, b), vezes in contagem.items():
        _, luz, saturacao = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if saturacao < 0.35 or not 0.18 < luz < 0.85:
            continue  # cinza, quase preto ou quase branco
        nota = vezes * saturacao
        if nota > nota_melhor:
            melhor, nota_melhor = f"#{r:02X}{g:02X}{b:02X}", nota
    return melhor


def _cor_do_texto(cor_fundo: str) -> str:
    """Preto em fundo claro, branco em fundo escuro."""
    r, g, b = ImageColor.getrgb(cor_fundo)
    return "black" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "white"


def montar_story(dados: bytes, titulo: str, preco: str = "", assinatura: str = "",
                 logo: bytes | None = None, cor: str = "") -> bytes:
    """Monta a arte do story e devolve um JPEG 1080x1920.

    titulo: nome do produto (ex.: "iPhone 15 Pro")
    preco: como o lojista informou (ex.: "R$ 4.999"); vazio vira "Chama no direct!"
    assinatura: nome ou @ da loja, escrito no topo (se não tiver logo)
    logo: PNG da logo (de preparar_logo), vai no topo no lugar do nome
    cor: cor da etiqueta do preço (ex.: "#E91E63"); vazio usa o amarelo padrão
    """
    cor = cor or COR_ETIQUETA
    foto = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGB")

    # Fundo: a própria foto desfocada e escurecida, para o texto branco aparecer bem.
    tela = ImageOps.fit(foto, STORY).filter(ImageFilter.GaussianBlur(50))
    tela = Image.blend(tela, Image.new("RGB", STORY, "black"), 0.45)
    desenho = ImageDraw.Draw(tela)
    largura_texto = STORY[0] - 120

    # Topo: logo da loja, ou o nome escrito.
    y = MARGEM_TOPO
    assinatura = _sem_emoji(assinatura).upper()
    if logo:
        imagem_logo = Image.open(io.BytesIO(logo)).convert("RGBA")
        imagem_logo.thumbnail((520, 150), Image.LANCZOS)
        # Placa branca atrás da logo: qualquer logo (até preta) aparece no fundo escuro.
        folga = 28
        placa = (STORY[0] // 2 - imagem_logo.width // 2 - folga, y - 20,
                 STORY[0] // 2 + (imagem_logo.width + 1) // 2 + folga, y - 20 + imagem_logo.height + 2 * folga)
        desenho.rounded_rectangle(placa, radius=30, fill="white")
        tela.paste(imagem_logo, ((STORY[0] - imagem_logo.width) // 2, y - 20 + folga), imagem_logo)
        y += imagem_logo.height + 2 * folga + 30
    elif assinatura:
        linhas, fonte = _quebrar_linhas(desenho, assinatura, largura_texto, 50, max_linhas=1)
        y += _texto_centralizado(desenho, y, linhas[0], fonte) + 50

    # Embaixo: título e etiqueta. Calcula o espaço antes, para a foto ocupar o resto.
    titulo_linhas, fonte_titulo = _quebrar_linhas(desenho, _sem_emoji(titulo), largura_texto, 78)
    altura_linha = fonte_titulo.size + 16
    etiqueta = _sem_emoji(preco) or "Chama no direct!"
    fonte_etiqueta = _fonte(104 if preco else 64)
    caixa_etiqueta = desenho.textbbox((0, 0), etiqueta, font=fonte_etiqueta)
    etiqueta_l = caixa_etiqueta[2] - caixa_etiqueta[0] + 90
    etiqueta_a = caixa_etiqueta[3] - caixa_etiqueta[1] + 60
    bloco_baixo = len(titulo_linhas) * altura_linha + 40 + etiqueta_a

    # Foto no meio, inteira, com cantos arredondados.
    espaco = (STORY[0] - 120, STORY[1] - MARGEM_BAIXO - bloco_baixo - 60 - y)
    foto.thumbnail(espaco, Image.LANCZOS)
    mascara = Image.new("L", foto.size, 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, *foto.size), radius=36, fill=255)
    tela.paste(foto, ((STORY[0] - foto.width) // 2, y), mascara)
    y += foto.height + 60

    for linha in titulo_linhas:
        _texto_centralizado(desenho, y, linha, fonte_titulo)
        y += altura_linha
    y += 40 - 16

    x = (STORY[0] - etiqueta_l) // 2
    desenho.rounded_rectangle((x, y, x + etiqueta_l, y + etiqueta_a), radius=etiqueta_a // 2, fill=cor)
    desenho.text((x + 45 - caixa_etiqueta[0], y + 30 - caixa_etiqueta[1]), etiqueta,
                 font=fonte_etiqueta, fill=_cor_do_texto(cor))

    saida = io.BytesIO()
    tela.save(saida, "JPEG", quality=90)
    return saida.getvalue()
