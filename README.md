# Postagens Automáticas

O lojista manda a foto do produto pelo WhatsApp. A IA reconhece o produto, escreve a legenda e as hashtags, espera a aprovação e posta no Instagram. Com o tempo, o sistema aprende o estilo de cada loja.

## Etapas

| # | Etapa | Situação |
|---|-------|----------|
| 1 | Cérebro (IA) e simulador de chat | ✅ pronta |
| 2 | WhatsApp oficial (Cloud API da Meta) | ⏳ |
| 3 | Postagem no Instagram | ⏳ |
| 4 | Aprendizado mais esperto (resumo do estilo de cada loja) | ⏳ |
| 5 | Servidor 24h e várias lojas | ⏳ |

## Como o código está organizado

```
app/
  config.py       lê as configurações do arquivo .env
  banco.py        banco de dados SQLite: lojas, conversas e histórico de legendas
  ia.py           manda a foto para a IA (Claude) e recebe produto, legenda e hashtags
  aprendizado.py  monta o "estilo da loja" a partir do que ela aprovou e pediu para mudar
  conversa.py     a conversa: cadastro, foto, aprovar, ajustar, outra, cancelar
  publicador.py   quem publica (por enquanto, um falso que salva na pasta saida/)
simulador.py      um "WhatsApp" no terminal, para testar
tests/            testes automáticos (não gastam nada)
```

O caminho de uma foto:

1. `conversa.py` recebe a mensagem com a foto e guarda a imagem.
2. `aprendizado.py` junta o que a loja já aprovou e os ajustes que ela costuma pedir.
3. `ia.py` manda a foto e esse estilo para o Claude, que devolve `produto`, `legenda` e `hashtags`.
4. O lojista responde: **1** aprova, **2** ou um texto qualquer ajusta, **3** pede outra, **0** cancela.
5. Cada resposta fica salva no `historico`. É assim que o sistema aprende: na próxima foto, a IA já recebe esses exemplos.

Para o WhatsApp e o Instagram de verdade, só vamos trocar as pontas: quem entrega a mensagem para `Conversa.receber()` e quem implementa `publicar()`. O resto continua igual.

## Como rodar

Precisa de Python 3.10 ou mais novo.

```bash
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Testar sem gastar nada (IA falsa):

```bash
python simulador.py --sem-ia
```

Testar com a IA de verdade: copie `.env.example` para `.env`, coloque sua chave em `ANTHROPIC_API_KEY` e rode:

```bash
python simulador.py
```

No simulador, mande uma foto assim:

```
/foto fotos/vestido.jpg vestido floral R$ 89,90, P ao GG
```

Rodar os testes:

```bash
python -m pytest
```

## Custos (estimativa)

- **IA**: cada legenda custa poucos centavos de real.
- **WhatsApp (API oficial)**: as mensagens que o lojista manda são grátis, e as respostas do robô têm 1.000 grátis por mês por número. Depois disso, cerca de R$ 0,035 cada. Um número só atende várias lojas.
- **Instagram**: grátis. A conta precisa ser Profissional (Criador ou Comercial).

## Limitações atuais

- Só fotos. Vídeos entram depois (a ideia é tirar um quadro do vídeo para a IA analisar).
- O publicador ainda é falso: salva o post na pasta `saida/`.
