"""Prepara a foto para o Instagram.

O Instagram só aceita posts com proporção entre 4:5 (em pé) e 1,91:1 (deitada).
Foto de celular costuma ser 9:16, bem mais alta, e seria recusada. Há quatro
jeitos de resolver (FORMATO_FOTO no .env):

  desfocado  foto inteira no centro, laterais com a própria foto desfocada (padrão)
  branco     foto inteira no centro, laterais brancas
  preto      foto inteira no centro, laterais pretas
  cortar     corta o excesso (em cima e embaixo, ou nos lados) e preenche o post todo

Também monta a arte do story (montar_story), em três modelos:

  simples    foto ocupando a tela toda, logo num canto, nome e preço embaixo (padrão)
  limpo      foto ocupando a tela toda e a logo num canto, sem texto
  completo   fundo desfocado, foto no centro, logo em cima, nome e etiqueta de preço
"""

import colorsys
import io
import re
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

from .arte import completar

PROPORCAO_MIN = 4 / 5     # largura / altura: o mais "em pé" permitido
PROPORCAO_MAX = 1.91      # o mais "deitado" permitido
LARGURA_MAX = 1440
FORMATOS = ("desfocado", "branco", "preto", "cortar")


def preparar_para_instagram(dados: bytes, formato: str = "desfocado",
                            proporcao_min: float = PROPORCAO_MIN,
                            proporcao_max: float = PROPORCAO_MAX) -> bytes:
    """Recebe a foto (qualquer formato) e devolve um JPEG pronto para postar.

    proporcao_min/max: limites de largura/altura. O carrossel passa os dois
    iguais, para todas as fotos ficarem do tamanho da primeira.
    """
    if formato not in FORMATOS:
        raise ValueError(f"FORMATO_FOTO '{formato}' desconhecido. Use: {', '.join(FORMATOS)}")
    foto = Image.open(io.BytesIO(dados))
    foto = ImageOps.exif_transpose(foto).convert("RGB")  # gira certo e tira transparência

    largura, altura = foto.size
    proporcao = largura / altura
    if proporcao < proporcao_min:
        tela = (round(altura * proporcao_min), altura)        # alarga
    elif proporcao > proporcao_max:
        tela = (largura, round(largura / proporcao_max))      # aumenta a altura
    else:
        tela = (largura, altura)

    if tela != foto.size:
        if formato == "cortar":
            # Mantém a largura (ou a altura) e corta o que sobra, pelo centro.
            alvo = proporcao_min if proporcao < proporcao_min else proporcao_max
            corte = (largura, round(largura / alvo)) if proporcao < proporcao_min else (round(altura * alvo), altura)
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


def reduzir_para_ia(dados: bytes, lado_max: int = 768) -> bytes:
    """Versão menor da foto para a IA olhar. No carrossel vão várias fotos de uma vez,
    e foto grande gasta muito do limite gratuito da IA."""
    foto = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGB")
    foto.thumbnail((lado_max, lado_max), Image.LANCZOS)
    saida = io.BytesIO()
    foto.save(saida, "JPEG", quality=85)
    return saida.getvalue()


def montar_mosaico(fotos: list[bytes], lado: int = 1024) -> bytes:
    """Junta as fotos numa imagem só (grade numerada), para a IA olhar o carrossel inteiro
    gastando o mesmo que uma foto. Até 4 fotos: grade 2x2; até 9: grade 3x3."""
    fotos = fotos[:9]
    colunas = 1 if len(fotos) == 1 else 2 if len(fotos) <= 4 else 3
    linhas = -(-len(fotos) // colunas)
    celula = lado // colunas
    tela = Image.new("RGB", (celula * colunas, celula * linhas), "white")
    desenho = ImageDraw.Draw(tela)
    fonte = _fonte(max(24, celula // 9))
    for numero, dados in enumerate(fotos):
        foto = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGB")
        foto.thumbnail((celula - 8, celula - 8), Image.LANCZOS)
        x, y = (numero % colunas) * celula, (numero // colunas) * celula
        tela.paste(foto, (x + (celula - foto.width) // 2, y + (celula - foto.height) // 2))
        desenho.rectangle((x + 6, y + 6, x + 6 + celula // 7, y + 6 + celula // 7), fill="black")
        desenho.text((x + 6 + celula // 14, y + 6 + celula // 14), str(numero + 1), fill="white",
                     font=fonte, anchor="mm")
    saida = io.BytesIO()
    tela.save(saida, "JPEG", quality=85)
    return saida.getvalue()


def preparar_carrossel(fotos: list[bytes], formato: str = "desfocado") -> list[bytes]:
    """Prepara as fotos do carrossel. O Instagram exige o mesmo formato em todas:
    a primeira decide (em pé, quadrada ou deitada) e as outras se encaixam nela."""
    if not fotos:
        return []
    primeira = preparar_para_instagram(fotos[0], formato)
    largura, altura = Image.open(io.BytesIO(primeira)).size
    proporcao = largura / altura
    return [primeira] + [preparar_para_instagram(f, formato, proporcao, proporcao) for f in fotos[1:]]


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
# Letra "alta e estreita", muito usada em story de loja (Impact vem no Windows).
FONTES_CONDENSADAS = ("impact.ttf", "Oswald-Bold.ttf", "BebasNeue-Regular.ttf", "arialnb.ttf",
                      "DejaVuSansCondensed-Bold.ttf", "LiberationSansNarrow-Bold.ttf") + FONTES


@lru_cache(maxsize=64)
def _fonte(tamanho: int, condensada: bool = False) -> ImageFont.FreeTypeFont:
    for nome in (FONTES_CONDENSADAS if condensada else FONTES):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def _sem_emoji(texto: str) -> str:
    """As fontes comuns não desenham emoji (viram quadradinhos), então ficam de fora."""
    texto = re.sub(r"[^\w\s.,:;!?$%&()+\-/'\"ºª°]", "", texto or "")
    return re.sub(r"\s+", " ", texto).strip()


def _quebrar_linhas(desenho, texto: str, largura_max: int, tamanho: int, max_linhas: int = 2,
                    condensada: bool = False):
    """Quebra o texto em até max_linhas; se não couber, diminui a letra."""
    while True:
        fonte = _fonte(tamanho, condensada)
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


def _luz(rgb) -> float:
    r, g, b = rgb[:3]
    return 0.299 * r + 0.587 * g + 0.114 * b


def cor_que_combina(foto: Image.Image, fundo) -> str:
    """Cor para a etiqueta: a cor mais marcante da foto, para combinar com o post.

    Se ela for parecida demais com o fundo onde a etiqueta fica (sumiria), usa a cor
    contrária no círculo das cores. Se a foto não tiver cor marcante, devolve "".
    """
    miniatura = foto.convert("RGB").resize((120, 120))
    saida = io.BytesIO()
    miniatura.save(saida, "PNG")
    cor = cor_principal(saida.getvalue())
    if not cor:
        return ""
    r, g, b = ImageColor.getrgb(cor)
    distancia = sum((x - y) ** 2 for x, y in zip((r, g, b), fundo[:3])) ** 0.5
    if distancia < 120:  # some no fundo: gira a cor 180 graus
        matiz, luz, saturacao = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        r, g, b = (round(v * 255) for v in colorsys.hls_to_rgb((matiz + 0.5) % 1, 0.5, max(saturacao, 0.6)))
    return f"#{r:02X}{g:02X}{b:02X}"


def _cor_do_texto(cor_fundo: str) -> str:
    """Preto em fundo claro, branco em fundo escuro."""
    r, g, b = ImageColor.getrgb(cor_fundo)
    return "black" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "white"


MODELOS_STORY = ("simples", "limpo", "completo")


def montar_story(dados: bytes, titulo: str, preco: str = "", assinatura: str = "",
                 logo: bytes | None = None, cor: str = "", modelo: str = "completo",
                 ajustes: dict | None = None) -> bytes:
    """Monta a arte do story no modelo escolhido e devolve um JPEG 1080x1920."""
    if modelo not in MODELOS_STORY:
        raise ValueError(f"Modelo de story '{modelo}' desconhecido. Use: {', '.join(MODELOS_STORY)}")
    if modelo == "completo":
        return _story_completo(dados, titulo, preco, assinatura, logo, cor)
    return _story_foto_inteira(dados, titulo, preco, assinatura, logo, cor,
                               com_texto=(modelo == "simples"), ajustes=ajustes)


def _story_foto_inteira(dados, titulo, preco, assinatura, logo, cor, com_texto: bool,
                        ajustes: dict | None = None) -> bytes:
    """A foto ocupa a tela toda, sem desfoque. Logo num canto e, se pedido, nome, preço e chamada.

    'ajustes' são os "botões" da arte que a loja já mudou (ver app/arte.py).
    """
    a = completar(ajustes)
    foto = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGB")
    cor = cor or COR_ETIQUETA
    condensada = a["fonte"] == "condensada"

    if foto.width / foto.height <= 0.85:
        # Foto em pé (a maioria das fotos de celular): preenche a tela, cortando só as sobras.
        tela = ImageOps.fit(foto, STORY, Image.LANCZOS)
    else:
        # Foto mais larga: cortar estragaria o produto. Fica inteira, sobre a cor média
        # da própria foto, escurecida (o branco "engolia" logo e texto).
        media = foto.resize((1, 1), Image.BOX).getpixel((0, 0))
        tela = Image.new("RGB", STORY, tuple(int(c * 0.45) for c in media))
        escala_foto = min(STORY[0] / foto.width, STORY[1] / foto.height)  # amplia se for pequena
        foto_tela = foto.resize((round(foto.width * escala_foto), round(foto.height * escala_foto)), Image.LANCZOS)
        tela.paste(foto_tela, ((STORY[0] - foto_tela.width) // 2, (STORY[1] - foto_tela.height) // 2))
    desenho = ImageDraw.Draw(tela)

    # Área livre para os textos (a logo "reserva" o pedaço dela, em cima ou embaixo).
    livre_topo, livre_baixo = MARGEM_TOPO, STORY[1] - MARGEM_BAIXO
    caixa_logo = None
    if logo:
        imagem_logo = Image.open(io.BytesIO(logo)).convert("RGBA")
        imagem_logo.thumbnail((round(300 * a["logo_tamanho"]), round(110 * a["logo_tamanho"])), Image.LANCZOS)
        folga = 18 if a["logo_placa"] else 0
        larg, alt = imagem_logo.width + 2 * folga, imagem_logo.height + 2 * folga
        vertical, horizontal = a["logo_posicao"].split("_")
        x = {"esquerda": 60, "centro": (STORY[0] - larg) // 2, "direita": STORY[0] - 60 - larg}[horizontal]
        y = MARGEM_TOPO if vertical == "topo" else STORY[1] - MARGEM_BAIXO - alt
        caixa_logo = (x, y, larg, alt, imagem_logo, folga)
        if vertical == "topo":
            livre_topo = y + alt + 40
        else:
            livre_baixo = y - 40
    elif com_texto and _sem_emoji(assinatura):
        _texto_com_sombra(tela, (60, MARGEM_TOPO), _sem_emoji(assinatura).upper(), _fonte(44))
        livre_topo = MARGEM_TOPO + 90

    # Os blocos de texto: o principal (nome + preço) e a chamada fixa da loja.
    escala = a["texto_tamanho"]
    blocos = []
    titulo = _sem_emoji(titulo) if (com_texto and a["mostrar_titulo"]) else ""
    preco = _sem_emoji(preco) if (com_texto and a["mostrar_preco"]) else ""
    if titulo or preco:
        linhas, fonte = ([], None)
        if titulo:
            linhas, fonte = _quebrar_linhas(desenho, titulo, STORY[0] - 180, round(72 * escala),
                                            condensada=condensada)
        blocos.append({"tipo": "principal", "linhas": linhas, "fonte": fonte, "preco": preco,
                       "posicao": a["texto_posicao"]})
    chamada = _sem_emoji(a["chamada"]) if com_texto else ""
    if chamada:
        linhas, fonte = _quebrar_linhas(desenho, chamada, STORY[0] - 180, round(56 * escala),
                                        max_linhas=3, condensada=condensada)
        blocos.append({"tipo": "chamada", "linhas": linhas, "fonte": fonte, "preco": "",
                       "posicao": a["chamada_posicao"]})

    fonte_preco = _fonte(round(80 * escala), condensada)
    caixa_preco = desenho.textbbox((0, 0), preco or "R$", font=fonte_preco)
    etiqueta = (caixa_preco[2] - caixa_preco[0] + 70, caixa_preco[3] - caixa_preco[1] + 44)
    em_caixa = a["texto_estilo"] == "caixa"
    folga_caixa = 26 if em_caixa else 0
    for bloco in blocos:
        passo = bloco["fonte"].size + (10 if em_caixa else 14) if bloco["fonte"] else 0
        bloco["passo"] = passo
        bloco["altura"] = (len(bloco["linhas"]) * passo + (2 * folga_caixa if bloco["linhas"] else 0)
                           + ((etiqueta[1] + 20) if bloco["preco"] else 0))

    # Posição de cada bloco. Dois blocos no mesmo lugar ficam um embaixo do outro
    # (o principal primeiro, a chamada depois).
    for lugar in ("em_cima", "meio", "embaixo"):
        do_lugar = [b for b in blocos if b["posicao"] == lugar]
        total = sum(b["altura"] for b in do_lugar) + 30 * max(0, len(do_lugar) - 1)
        y = {"em_cima": livre_topo, "meio": (STORY[1] - total) // 2, "embaixo": livre_baixo - total}[lugar]
        for bloco in do_lugar:
            bloco["y"] = y
            y += bloco["altura"] + 30

    for bloco in blocos:
        topo, altura = bloco["y"], bloco["altura"]
        # Cores: olha o pedaço da foto onde o bloco vai ficar.
        faixa = tela.crop((0, max(0, topo - 40), STORY[0], min(STORY[1], topo + altura + 40)))
        media = faixa.resize((1, 1), Image.BOX).getpixel((0, 0))
        cor_bloco = cor_que_combina(foto, media) or cor if a["etiqueta_auto"] else cor

        if em_caixa:
            if bloco["tipo"] == "principal":
                fundo_caixa, opacidade = a["cor_caixa"], 1.0
            else:  # a chamada vai numa caixa escura semitransparente, contrastando com a principal
                fundo_caixa, opacidade = "#000000", 0.62
            cor_texto = _cor_do_texto(fundo_caixa)
            cor_texto = "#111111" if cor_texto == "black" else "#FFFFFF"
        else:
            cor_texto = a["cor_texto"]
            if cor_texto == "auto":  # branco em foto escura, preto em foto clara
                cor_texto = "#FFFFFF" if _luz(media) < 150 else "#111111"
            # Letra clara: escurece atrás do texto. Letra escura: clareia.
            fundo = "black" if _cor_do_texto(cor_texto) == "black" else "white"
            if bloco["posicao"] == "em_cima":
                _escurecer(tela, 0, topo + altura + 220, a["escurecer"], de_cima=True, cor=fundo)
            elif bloco["posicao"] == "meio":
                _escurecer(tela, topo - 200, topo + altura + 200, a["escurecer"], meio=True, cor=fundo)
            else:
                _escurecer(tela, topo - 220, STORY[1], a["escurecer"], cor=fundo)
        desenho = ImageDraw.Draw(tela)

        def x_de(largura):
            return 60 if a["texto_alinhamento"] == "esquerda" else round(STORY[0] - largura) // 2

        y = topo
        if bloco["linhas"]:
            fonte = bloco["fonte"]
            if em_caixa:
                largura = max(desenho.textlength(l, font=fonte) for l in bloco["linhas"]) + 2 * folga_caixa
                altura_caixa = len(bloco["linhas"]) * bloco["passo"] + 2 * folga_caixa - 10
                _caixa(tela, (x_de(largura), y, x_de(largura) + largura, y + altura_caixa), fundo_caixa, opacidade)
                desenho = ImageDraw.Draw(tela)
                y += folga_caixa
            for linha in bloco["linhas"]:
                largura = desenho.textlength(linha, font=fonte)
                if em_caixa:
                    caixa = desenho.textbbox((0, 0), linha, font=fonte)
                    desenho.text((x_de(largura) - caixa[0], y - caixa[1]), linha, font=fonte, fill=cor_texto)
                else:
                    _texto_com_sombra(tela, (x_de(largura), y), linha, fonte, cor_texto)
                y += bloco["passo"]
            y += folga_caixa
        if bloco["preco"]:
            y += 20 if bloco["linhas"] else 0
            x = x_de(etiqueta[0])
            desenho.rounded_rectangle((x, y, x + etiqueta[0], y + etiqueta[1]), radius=etiqueta[1] // 2,
                                      fill=cor_bloco)
            desenho.text((x + 35 - caixa_preco[0], y + 22 - caixa_preco[1]), bloco["preco"],
                         font=fonte_preco, fill=_cor_do_texto(cor_bloco))

    # A logo vem por último, para ficar por cima de tudo.
    if caixa_logo:
        x, y, larg, alt, imagem_logo, folga = caixa_logo
        if folga:
            ImageDraw.Draw(tela).rounded_rectangle((x, y, x + larg, y + alt), radius=22, fill="white")
        tela.paste(imagem_logo, (x + folga, y + folga), imagem_logo)

    saida = io.BytesIO()
    tela.save(saida, "JPEG", quality=92)
    return saida.getvalue()


def _caixa(tela: Image.Image, retangulo, cor: str, opacidade: float = 1.0):
    """Caixa de fundo atrás do texto (opacidade < 1 deixa a foto aparecer um pouco)."""
    if opacidade >= 1:
        ImageDraw.Draw(tela).rectangle(retangulo, fill=cor)
        return
    camada = Image.new("RGBA", tela.size, (0, 0, 0, 0))
    r, g, b = ImageColor.getrgb(cor)[:3]
    ImageDraw.Draw(camada).rectangle(retangulo, fill=(r, g, b, round(255 * opacidade)))
    tela.paste(Image.alpha_composite(tela.convert("RGBA"), camada).convert("RGB"))


def _escurecer(tela: Image.Image, inicio: int, fim: int, forca: float, de_cima=False, meio=False,
               cor="black"):
    """Escurece (ou clareia, com cor="white") uma faixa da foto em degradê, para o texto aparecer."""
    inicio, fim = max(0, inicio), min(STORY[1], fim)
    if fim <= inicio or forca <= 0:
        return
    altura = fim - inicio
    degrade = Image.linear_gradient("L").resize((STORY[0], altura))
    if de_cima:
        degrade = ImageOps.flip(degrade)
    if meio:  # mais escuro no centro da faixa, sumindo para cima e para baixo
        metade = Image.linear_gradient("L").resize((STORY[0], altura // 2 + 1))
        degrade = Image.new("L", (STORY[0], altura))
        degrade.paste(metade, (0, 0))
        degrade.paste(ImageOps.flip(metade), (0, altura // 2))
    mascara = degrade.point(lambda v: int(v * forca))
    tela.paste(Image.new("RGB", (STORY[0], altura), cor), (0, inicio), mascara)


def _texto_com_sombra(tela: Image.Image, posicao, texto: str, fonte, cor="#FFFFFF"):
    desenho = ImageDraw.Draw(tela)
    x, y = posicao
    caixa = desenho.textbbox((0, 0), texto, font=fonte)
    sombra = (0, 0, 0) if _cor_do_texto(cor) == "black" else (255, 255, 255)  # sombra contrastando
    desenho.text((x + 3 - caixa[0], y + 3 - caixa[1]), texto, font=fonte, fill=sombra)
    desenho.text((x - caixa[0], y - caixa[1]), texto, font=fonte, fill=cor)


def _story_completo(dados: bytes, titulo: str, preco: str = "", assinatura: str = "",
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
