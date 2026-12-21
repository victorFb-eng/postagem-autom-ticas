"""Os "botões" da arte do story e como o pedido do lojista vira ajuste.

A arte (modelos simples e limpo) é desenhada a partir de um punhado de
configurações: onde fica a logo, de que tamanho, onde vai o texto etc.
Cada loja guarda as suas (coluna ajustes_story). Quando o lojista escreve
"logo maior" ou "texto em cima", a IA traduz o pedido para esses botões, e o
ajuste fica salvo: é assim que a arte "aprende" o gosto da loja.

Se a IA falhar, interpretar_simples tenta entender o pedido por palavras-chave.
"""

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field

PADRAO = {
    "logo_posicao": "topo_esquerda",
    "logo_tamanho": 1.0,
    "logo_placa": True,
    "texto_posicao": "embaixo",
    "texto_alinhamento": "esquerda",
    "texto_tamanho": 1.0,
    "mostrar_titulo": True,
    "mostrar_preco": True,
    "cor_texto": "auto",       # "auto" = branco ou preto, o que aparecer melhor na foto
    "etiqueta_auto": True,     # etiqueta do preço com uma cor tirada da própria foto
    "escurecer": 0.65,
    "texto_estilo": "sombra",  # "sombra" (texto solto) ou "caixa" (texto dentro de uma caixa)
    "cor_caixa": "#FFFFFF",    # cor da caixa do texto principal (no estilo caixa)
    "fonte": "normal",         # "normal" ou "condensada" (letra alta e estreita)
    "chamada": "",             # frase fixa da loja, ex.: "Venha garantir o seu!"
    "chamada_posicao": "embaixo",
}

POSICOES_LOGO = ("topo_esquerda", "topo_centro", "topo_direita", "baixo_esquerda", "baixo_direita")
POSICOES_TEXTO = ("embaixo", "meio", "em_cima")
ALINHAMENTOS = ("esquerda", "centro")
ESTILOS_TEXTO = ("sombra", "caixa")
FONTES_ARTE = ("normal", "condensada")
POSICOES_CHAMADA = ("embaixo", "em_cima")


class AjusteArte(BaseModel):
    """O que a IA devolve. Campo vazio (null) = não mexer."""

    entendeu: bool = Field(description="false se o pedido não tem a ver com a arte ou não dá para fazer.")
    resposta: str = Field(description="Frase curta para o lojista dizendo o que mudou (ou o que não deu).")
    logo_posicao: Literal["topo_esquerda", "topo_centro", "topo_direita",
                          "baixo_esquerda", "baixo_direita"] | None = None
    logo_tamanho: float | None = Field(default=None, description="0.5 a 2.0 (1.0 = normal)")
    logo_placa: bool | None = Field(default=None, description="plaquinha branca atrás da logo")
    texto_posicao: Literal["embaixo", "meio", "em_cima"] | None = None
    texto_alinhamento: Literal["esquerda", "centro"] | None = None
    texto_tamanho: float | None = Field(default=None, description="0.6 a 1.6 (1.0 = normal)")
    mostrar_titulo: bool | None = None
    mostrar_preco: bool | None = None
    cor_texto: str | None = Field(default=None, description="cor do texto em #RRGGBB, ou 'auto'")
    etiqueta_auto: bool | None = Field(default=None, description="etiqueta com a cor que combina com a foto")
    cor_etiqueta: str | None = Field(default=None, description="cor da etiqueta do preço em #RRGGBB")
    escurecer: float | None = Field(default=None, description="0 a 0.9: quanto escurecer a foto atrás do texto")
    texto_estilo: Literal["sombra", "caixa"] | None = None
    cor_caixa: str | None = Field(default=None, description="cor da caixa do texto principal em #RRGGBB")
    fonte: Literal["normal", "condensada"] | None = None
    chamada: str | None = Field(default=None, description="frase fixa de chamada da loja; '' para tirar")
    chamada_posicao: Literal["embaixo", "em_cima"] | None = None
    titulo: str | None = Field(default=None, description="novo nome do produto na arte, só se pedido")
    preco: str | None = Field(default=None, description="novo preço na arte (ex.: R$ 30), só se pedido")


INSTRUCOES_ARTE = """Você ajusta a arte de um story do Instagram de uma loja pequena.
A arte é a foto do produto em tela cheia, a logo da loja e, opcionalmente, o nome do produto
e o preço numa etiqueta. Você recebe as configurações atuais e o pedido do lojista, e devolve
SOMENTE os campos que mudam, com o valor NOVO (não a diferença).

Configurações e valores permitidos:
- logo_posicao: topo_esquerda, topo_centro, topo_direita, baixo_esquerda, baixo_direita
- logo_tamanho: 0.5 a 2.0 (1.0 = normal). "maior" = some uns 0.3; "bem maior" = some 0.6.
- logo_placa: true/false (plaquinha branca atrás da logo; "sem fundo na logo" = false)
- texto_posicao: embaixo, meio, em_cima
- texto_alinhamento: esquerda, centro
- texto_tamanho: 0.6 a 1.6 (1.0 = normal)
- mostrar_titulo, mostrar_preco: true/false
- cor_texto: cor em #RRGGBB, ou "auto" (o sistema escolhe branco ou preto conforme a foto,
  para o texto nunca sumir)
- cor_etiqueta: cor em #RRGGBB (fixa, para todo post)
- etiqueta_auto: true = a etiqueta usa uma cor tirada da própria foto (combina com o post e
  contrasta com o fundo); false = usa a cor da marca. Pedidos como "cor que combine com a
  foto", "cor automática" ou "cor contrária para não sumir" = etiqueta_auto true e
  cor_texto "auto".
- escurecer: 0 a 0.9 (quanto escurecer a foto atrás do texto; "mais claro" = diminua)
- texto_estilo: sombra (texto solto sobre a foto) ou caixa (texto dentro de uma caixa de fundo)
- cor_caixa: cor da caixa do texto principal em #RRGGBB (no estilo caixa)
- fonte: normal ou condensada (letra alta e estreita)
- chamada: frase fixa que aparece em toda arte (ex.: "Venha garantir o seu!"); "" para tirar
- chamada_posicao: embaixo ou em_cima
- titulo, preco: só se o lojista pedir para trocar o nome ou o preço escrito na arte

Regras:
- O lojista pode chamar o texto escrito na arte de "legenda", "letra" ou "escrita". Aqui,
  "cor da legenda" quer dizer a cor do texto na arte.
- Nunca invente preço: só preencha "preco" se o lojista escreveu o valor.
- Em "resposta", diga em poucas palavras, em português do Brasil e em tom simpático, o que mudou.
- Se o pedido não for sobre a arte (ex.: mudar a legenda) ou não der para fazer com esses
  campos, use entendeu=false e explique em "resposta" o que dá para mudar."""

FORMATO_JSON_ARTE = """

Responda SOMENTE com um JSON, sem texto antes ou depois, com "entendeu", "resposta" e só os
campos que mudam. Exemplo: {"entendeu": true, "resposta": "Logo maior e no centro!",
"logo_tamanho": 1.3, "logo_posicao": "topo_centro"}"""


def montar_pedido_arte(pedido: str, atual: dict) -> str:
    linhas = ["CONFIGURAÇÕES ATUAIS"] + [f"{k}: {v}" for k, v in atual.items()]
    return "\n".join(linhas + ["", "PEDIDO DO LOJISTA", pedido])


def completar(ajustes: dict | None) -> dict:
    """As configurações da loja com o padrão no que ela nunca mudou."""
    return {**PADRAO, **(ajustes or {})}


def aplicar(ajustes: dict, mudancas: dict) -> dict:
    """Junta as mudanças às configurações, conferindo e limitando cada valor."""
    novo = completar(ajustes)
    for campo, valor in mudancas.items():
        if valor is None or campo not in PADRAO:
            continue
        if campo == "logo_posicao" and valor in POSICOES_LOGO:
            novo[campo] = valor
        elif campo == "texto_posicao" and valor in POSICOES_TEXTO:
            novo[campo] = valor
        elif campo == "texto_alinhamento" and valor in ALINHAMENTOS:
            novo[campo] = valor
        elif campo == "logo_tamanho":
            novo[campo] = round(min(2.0, max(0.5, float(valor))), 2)
        elif campo == "texto_tamanho":
            novo[campo] = round(min(1.6, max(0.6, float(valor))), 2)
        elif campo == "escurecer":
            novo[campo] = round(min(0.9, max(0.0, float(valor))), 2)
        elif campo in ("logo_placa", "mostrar_titulo", "mostrar_preco"):
            novo[campo] = bool(valor)
        elif campo == "cor_texto" and str(valor).strip().lower() == "auto":
            novo[campo] = "auto"
        elif campo == "cor_texto" and cor_valida(valor):
            novo[campo] = cor_valida(valor)
        elif campo == "etiqueta_auto":
            novo[campo] = bool(valor)
        elif campo == "texto_estilo" and valor in ESTILOS_TEXTO:
            novo[campo] = valor
        elif campo == "fonte" and valor in FONTES_ARTE:
            novo[campo] = valor
        elif campo == "chamada_posicao" and valor in POSICOES_CHAMADA:
            novo[campo] = valor
        elif campo == "cor_caixa" and cor_valida(valor):
            novo[campo] = cor_valida(valor)
        elif campo == "chamada" and isinstance(valor, str):
            novo[campo] = valor.strip()[:90]
    return novo


def cor_valida(cor: str | None) -> str:
    """'#ff0000' ou 'ff0000' -> '#FF0000'; qualquer outra coisa -> ''."""
    if not cor:
        return ""
    codigo = cor.strip().upper()
    codigo = codigo if codigo.startswith("#") else "#" + codigo
    return codigo if re.fullmatch(r"#[0-9A-F]{6}", codigo) else ""


# ---------------------------------------------------------------------------
# Reserva sem IA: entende os pedidos mais comuns por palavras-chave.
# ---------------------------------------------------------------------------
def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def interpretar_simples(pedido: str, atual: dict) -> dict:
    """Devolve um dicionário no mesmo formato de AjusteArte."""
    p = _sem_acento(pedido)
    atual = completar(atual)
    mudancas: dict = {}
    frases: list[str] = []

    def tem(*palavras):
        return any(re.search(rf"\b{w}", p) for w in palavras)

    maior = tem("maior", "aumenta", "grande")
    menor = tem("menor", "diminui", "pequen")

    if tem("logo"):
        if maior:
            mudancas["logo_tamanho"] = atual["logo_tamanho"] + 0.3
            frases.append("logo maior")
        elif menor:
            mudancas["logo_tamanho"] = atual["logo_tamanho"] - 0.25
            frases.append("logo menor")
        vertical = "baixo" if tem("baixo", "embaixo", "rodape") else "topo"
        if tem("direit"):
            mudancas["logo_posicao"] = f"{vertical}_direita"
        elif tem("esquerd"):
            mudancas["logo_posicao"] = f"{vertical}_esquerda"
        elif tem("centro", "meio", "centraliz"):
            mudancas["logo_posicao"] = "topo_centro"
        elif vertical == "baixo":
            mudancas["logo_posicao"] = "baixo_direita"
        if "logo_posicao" in mudancas:
            frases.append("logo mudou de lugar")
        if tem("sem fundo", "sem placa", "tira o fundo", "tirar o fundo", "sem o fundo"):
            mudancas["logo_placa"] = False
            frases.append("logo sem a placa branca")
        elif tem("com fundo", "com placa"):
            mudancas["logo_placa"] = True
            frases.append("logo com a placa branca")
    if tem("texto", "letra", "escrit") or (tem("nome") and not tem("sem nome", "tira o nome")):
        if not tem("logo"):  # "maior"/"menor" num pedido com logo vale para a logo
            if maior:
                mudancas["texto_tamanho"] = atual["texto_tamanho"] + 0.2
                frases.append("letra maior")
            elif menor:
                mudancas["texto_tamanho"] = atual["texto_tamanho"] - 0.2
                frases.append("letra menor")
        if tem("em cima", "no topo", "pra cima", "para cima"):
            mudancas["texto_posicao"] = "em_cima"
            frases.append("texto em cima")
        elif tem("embaixo", "em baixo", "pra baixo", "para baixo"):
            mudancas["texto_posicao"] = "embaixo"
            frases.append("texto embaixo")
        elif tem("no meio"):
            mudancas["texto_posicao"] = "meio"
            frases.append("texto no meio")
        if tem("centraliz", "centro"):
            mudancas["texto_alinhamento"] = "centro"
            frases.append("texto centralizado")
        elif tem("esquerd"):
            mudancas["texto_alinhamento"] = "esquerda"
            frases.append("texto à esquerda")
        if tem("preta", "preto"):
            mudancas["cor_texto"] = "#111111"
            frases.append("letra preta")
        elif tem("branca", "branco"):
            mudancas["cor_texto"] = "#FFFFFF"
            frases.append("letra branca")

    if tem("em caixa", "na caixa", "com caixa", "fundo no texto", "fundo atras do texto", "faixa"):
        mudancas["texto_estilo"] = "caixa"
        frases.append("texto em caixa")
    elif tem("sem caixa", "tira a caixa", "texto solto"):
        mudancas["texto_estilo"] = "sombra"
        frases.append("texto solto, sem caixa")
    if tem("condensad", "estreit", "impact"):
        mudancas["fonte"] = "condensada"
        frases.append("letra condensada")
    elif tem("fonte normal", "letra normal"):
        mudancas["fonte"] = "normal"
        frases.append("letra normal")
    if tem("tira a chamada", "sem chamada", "sem frase"):
        mudancas["chamada"] = ""
        frases.append("sem a chamada")

    if tem("combin", "automatic", "contrari", "contrast", "nao sumir", "sem sumir"):
        mudancas["etiqueta_auto"] = True
        mudancas["cor_texto"] = "auto"
        frases.append("cores combinando com a foto")

    if tem("sem preco", "tira o preco", "tirar o preco", "remove o preco", "esconde o preco"):
        mudancas["mostrar_preco"] = False
        frases.append("sem preço")
    elif tem("com preco", "mostra o preco", "volta o preco", "coloca o preco"):
        mudancas["mostrar_preco"] = True
        frases.append("com preço")
    if tem("sem nome", "tira o nome", "sem titulo", "tira o titulo"):
        mudancas["mostrar_titulo"] = False
        frases.append("sem o nome do produto")
    elif tem("com nome", "mostra o nome", "volta o nome"):
        mudancas["mostrar_titulo"] = True
        frases.append("com o nome do produto")
    if tem("mais escur"):
        mudancas["escurecer"] = atual["escurecer"] + 0.15
        frases.append("fundo do texto mais escuro")
    elif tem("mais clar", "menos escur"):
        mudancas["escurecer"] = atual["escurecer"] - 0.2
        frases.append("foto mais clara")

    preco = re.search(r"r\$\s*\d[\d.,]*", pedido, re.IGNORECASE)
    if preco and not tem("sem preco", "tira o preco"):
        mudancas["preco"] = "R$ " + re.sub(r"(?i)r\$\s*", "", preco.group(0)).strip()
        frases.append(f"preço {mudancas['preco']}")

    if not mudancas:
        return {"entendeu": False, "resposta": (
            "Não entendi o que mudar na arte 🤔 Tente algo como _logo maior_, _logo à direita_,"
            " _texto em cima_, _letra menor_, _tira o preço_ ou _mais claro_.")}
    return {"entendeu": True, "resposta": "Feito: " + ", ".join(frases) + " ✅", **mudancas}


INSTRUCOES_EXEMPLO = """Você recebe a imagem de um story ou post que uma loja pequena já fez e gosta.
Descreva o LAYOUT dessa arte usando as configurações abaixo, para o sistema fazer as próximas
artes parecidas. Olhe só a composição (onde ficam logo e texto, cores, tamanhos), não o produto.

Configurações e valores permitidos:
- logo_posicao: topo_esquerda, topo_centro, topo_direita, baixo_esquerda, baixo_direita
- logo_tamanho: 0.5 a 2.0 (1.0 = logo ocupando uns 28% da largura da tela)
- logo_placa: true se a logo está sobre um fundo/caixa clara, false se está solta sobre a foto
- texto_posicao: embaixo, meio, em_cima (onde fica o NOME do produto)
- texto_alinhamento: esquerda, centro
- texto_tamanho: 0.6 a 1.6 (1.0 = texto de tamanho médio, bem legível)
- mostrar_titulo: true se a arte tem o nome do produto escrito
- mostrar_preco: true se a arte mostra preço
- cor_texto: cor principal do texto em #RRGGBB
- cor_etiqueta: cor do destaque do preço (etiqueta, faixa ou caixa) em #RRGGBB, se houver preço
- texto_estilo: "caixa" se o texto está dentro de caixas/faixas de fundo sólido; "sombra" se o
  texto está solto sobre a foto
- cor_caixa: cor da caixa atrás do NOME do produto (ex.: "#FFFFFF" para caixa branca)
- fonte: "condensada" se as letras são altas e estreitas (estilo Impact/Bebas); senão "normal"
- chamada: se a arte tem uma frase de chamada além do nome do produto (ex.: "Venha garantir o
  seu com os melhores preços!!!"), copie o texto EXATO dela; ela vai aparecer em toda arte
- chamada_posicao: embaixo ou em_cima (onde fica a chamada)
- escurecer: 0 a 0.9 (quanto a foto é escurecida atrás do texto; 0 se não é)

Regras:
- Se não houver logo visível, não preencha logo_posicao nem logo_tamanho.
- Se a imagem não parecer uma arte de loja (ex.: só a foto de um produto, sem texto nem logo),
  use entendeu=false e explique em "resposta".
- Em "resposta", conte em uma ou duas frases, em português do Brasil e em tom simpático, o que
  você copiou e o que não dá para copiar (ex.: fonte exata, figurinhas, desenhos)."""
