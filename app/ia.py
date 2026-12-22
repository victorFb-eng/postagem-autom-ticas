"""O "cérebro": olha a foto e escreve a legenda e as hashtags.

Usa a API da Anthropic (Claude). A resposta vem num formato fixo (produto,
legenda, hashtags), validado pelo Pydantic, então o resto do sistema não
precisa ficar "adivinhando" o texto que a IA devolveu.
"""

import base64
from typing import Protocol

import anthropic
from pydantic import BaseModel, Field

from .imagem import reduzir_para_ia
from .arte import INSTRUCOES_ARTE, INSTRUCOES_EXEMPLO, AjusteArte, montar_pedido_arte
from .banco import Loja
from .config import MODELO_IA

# Instruções fixas. Ficam iguais em todo pedido (isso ajuda o cache da API a baratear).
INSTRUCOES = """Você é social media de pequenos comércios brasileiros (lojas de roupa, \
manicures, maquiadoras, assistências de celular, salões, lanchonetes etc.).

Você recebe a foto de um produto ou serviço e escreve a legenda de um post do Instagram.

Regras:
- Identifique com precisão o que aparece na foto (tipo de produto/serviço, cor, estilo, \
detalhes que chamam atenção). Não invente características que não dá para ver.
- Use as informações que o lojista escreveu (preço, tamanhos, promoção, condições). \
Nunca invente preço, desconto, prazo, estoque, garantia ou estado do produto \
(novo, seminovo, usado, "perfeito estado"): só cite se o lojista escreveu.
- A legenda deve chamar atenção na primeira linha e terminar com uma chamada para ação \
(ex.: chamar no direct/WhatsApp, passar na loja, agendar).
- Português do Brasil, natural, como a própria loja falaria.
- Tom padrão: próximo e descontraído, como a loja conversa com os clientes no WhatsApp. \
Frases curtas, nada de linguagem formal ou de "propaganda de TV". Só use um tom mais \
sério se a loja pedir ou se as legendas dela forem assim.
- Siga o estilo da loja descrito no pedido. Se a loja pediu algo antes (ex.: sem emoji), \
obedeça sempre.
- Hashtags: entre 8 e 15, relevantes para o produto. Misture hashtags do nicho, algumas \
mais populares e, se a cidade for informada, algumas locais (ex.: #modafeira para Feira de \
Santana). Sem espaços nem acentos dentro da hashtag. Não repita hashtags.
- Não coloque as hashtags dentro do campo da legenda.
- Para a arte do story: "titulo_story" é o nome curto do produto ou serviço (até 30 \
letras, sem emoji). "preco" é o preço exatamente como o lojista informou, no formato \
"R$ 4.999" ou "R$ 89,90"; deixe vazio se ele não informou preço."""


class Legenda(BaseModel):
    produto: str = Field(description="O que aparece na foto, em poucas palavras.")
    legenda: str = Field(description="Texto do post, sem as hashtags.")
    hashtags: list[str] = Field(description="Hashtags, cada uma começando com #.")
    titulo_story: str = Field(default="", description="Nome curto para a arte do story, sem emoji.")
    preco: str = Field(default="", description="Preço informado pelo lojista (ex.: R$ 89,90) ou vazio.")


class Gerador(Protocol):
    """Qualquer coisa que gere legendas. Permite trocar a IA real por uma falsa nos testes."""

    def gerar(
        self,
        imagem: bytes,
        tipo_imagem: str,
        loja: Loja,
        estilo: str,
        texto_do_lojista: str = "",
        legenda_anterior: dict | None = None,
        ajustes: list[str] | None = None,
        mais_imagens: list[tuple[bytes, str]] | None = None,
    ) -> dict:
        """mais_imagens: as outras fotos do carrossel, como (bytes, tipo)."""
        ...

    def ajustar_arte(self, pedido: str, atual: dict) -> dict:
        """Traduz um pedido como "logo maior" em mudanças na arte (formato de AjusteArte)."""
        ...

    def copiar_arte(self, imagem: bytes, tipo_imagem: str) -> dict:
        """Olha uma arte de exemplo da loja e devolve o layout dela (formato de AjusteArte)."""
        ...


def _montar_pedido(loja, estilo, texto_do_lojista, legenda_anterior, ajustes,
                   fotos: int = 1, fotos_vistas: int | None = None) -> str:
    linhas = [
        "SOBRE A LOJA",
        f"Nome: {loja.nome or 'não informado'}",
        f"Ramo: {loja.ramo or 'não informado'}",
        f"Cidade: {loja.cidade or 'não informada'}",
        "",
        "ESTILO DA LOJA",
        estilo,
        "",
        "O QUE O LOJISTA ESCREVEU JUNTO COM A FOTO",
        texto_do_lojista or "(nada)",
    ]
    if legenda_anterior:
        linhas += [
            "",
            "LEGENDA QUE VOCÊ JÁ PROPÔS PARA ESTA FOTO",
            legenda_anterior["legenda"],
            " ".join(legenda_anterior["hashtags"]),
        ]
        if ajustes:
            linhas += ["", "O LOJISTA PEDIU ESTES AJUSTES (aplique todos):"]
            linhas += [f"- {a}" for a in ajustes]
        else:
            linhas += ["", "O lojista não gostou. Escreva uma legenda diferente, com outra abordagem."]
    if fotos > 1:
        vistas = fotos_vistas or fotos
        linhas += [
            "",
            f"ESTE POST É UM CARROSSEL COM {fotos} FOTOS"
            + (f" (você está vendo as {vistas} primeiras)" if vistas < fotos else "") + ".",
            "Olhe todas e escreva UMA legenda para o post inteiro. Se forem produtos",
            "diferentes, fale da variedade (ex.: 'chegaram várias cores'); se for o mesmo",
            "produto de vários ângulos, fale dele. Em 'produto', resuma o que aparece.",
            "Para 'titulo_story', use o produto da primeira foto (o story usa só ela).",
        ]
    else:
        linhas += ["", "Escreva a legenda para a foto acima."]
    return "\n".join(linhas)


class GeradorClaude:
    def __init__(self, cliente: anthropic.Anthropic | None = None, modelo: str = ""):
        # Sem argumentos, o cliente lê a chave da variável ANTHROPIC_API_KEY.
        self.cliente = cliente or anthropic.Anthropic()
        self.modelo = modelo or MODELO_IA or "claude-opus-5-5"

    def gerar(
        self,
        imagem: bytes,
        tipo_imagem: str,
        loja: Loja,
        estilo: str,
        texto_do_lojista: str = "",
        legenda_anterior: dict | None = None,
        ajustes: list[str] | None = None,
        mais_imagens: list[tuple[bytes, str]] | None = None,
    ) -> dict:
        fotos = _juntar_fotos(imagem, tipo_imagem, mais_imagens)
        pedido = _montar_pedido(loja, estilo, texto_do_lojista, legenda_anterior, ajustes, len(fotos))
        resposta = self.cliente.beta.messages.parse(
            model=self.modelo,
            max_tokens=16000,
            system=INSTRUCOES,
            # Escrever legenda é uma tarefa simples: esforço baixo = mais rápido e mais barato.
            output_config={"effort": "low"},
            # Se o modelo principal recusar por engano, a própria API tenta outro modelo.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_format=Legenda,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": tipo,
                                "data": base64.standard_b64encode(dados).decode("utf-8"),
                            },
                        }
                        for dados, tipo in fotos
                    ] + [{"type": "text", "text": pedido}],
                }
            ],
        )
        if resposta.stop_reason == "refusal" or resposta.parsed_output is None:
            raise RuntimeError("A IA não conseguiu gerar uma legenda para essa imagem.")
        legenda = resposta.parsed_output.model_dump()
        legenda["hashtags"] = _limpar_hashtags(legenda["hashtags"])
        return legenda


def _ajustar_arte_claude(self, pedido: str, atual: dict) -> dict:
    resposta = self.cliente.beta.messages.parse(
        model=self.modelo,
        max_tokens=4000,
        system=INSTRUCOES_ARTE,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_format=AjusteArte,
        messages=[{"role": "user", "content": montar_pedido_arte(pedido, atual)}],
    )
    if resposta.parsed_output is None:
        raise RuntimeError("A IA não conseguiu entender o ajuste da arte.")
    return resposta.parsed_output.model_dump(exclude_none=True)


GeradorClaude.ajustar_arte = _ajustar_arte_claude


def _copiar_arte_claude(self, imagem: bytes, tipo_imagem: str) -> dict:
    resposta = self.cliente.beta.messages.parse(
        model=self.modelo,
        max_tokens=4000,
        system=INSTRUCOES_EXEMPLO,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_format=AjusteArte,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": tipo_imagem,
                                         "data": base64.standard_b64encode(imagem).decode("utf-8")}},
            {"type": "text", "text": "Descreva o layout desta arte."},
        ]}],
    )
    if resposta.parsed_output is None:
        raise RuntimeError("A IA não conseguiu analisar o exemplo.")
    return resposta.parsed_output.model_dump(exclude_none=True)


GeradorClaude.copiar_arte = _copiar_arte_claude


def _juntar_fotos(imagem: bytes, tipo_imagem: str,
                  mais_imagens: list[tuple[bytes, str]] | None) -> list[tuple[bytes, str]]:
    """Lista de fotos para mandar à IA. Num carrossel, vão versões menores de todas."""
    if not mais_imagens:
        return [(imagem, tipo_imagem)]
    return [(reduzir_para_ia(d), "image/jpeg") for d, _ in [(imagem, tipo_imagem), *mais_imagens]]


def _limpar_hashtags(hashtags: list[str]) -> list[str]:
    vistas, limpas = set(), []
    for h in hashtags:
        h = "#" + h.strip().lstrip("#").replace(" ", "")
        if len(h) > 1 and h.lower() not in vistas:
            vistas.add(h.lower())
            limpas.append(h)
    return limpas[:30]  # o Instagram aceita no máximo 30
