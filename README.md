# Postagens Automáticas

O lojista manda a foto do produto pelo WhatsApp. A IA reconhece o produto, escreve a legenda e as hashtags, espera a aprovação e posta no Instagram. Com o tempo, o sistema aprende o estilo de cada loja.

Para entender a lógica, as decisões e os passos de cada etapa, leia o [DIARIO.md](DIARIO.md).

## Etapas

| # | Etapa | Situação |
|---|-------|----------|
| 1 | Cérebro (IA) e simulador de chat | ✅ pronta |
| 2a | WhatsApp de teste (não oficial, neonize/whatsmeow) | ✅ pronta |
| 2b | WhatsApp oficial (Cloud API da Meta) | ⏳ |
| 3 | Postagem no Instagram | ✅ testado: foto no WhatsApp virou post no @vbsistemas |
| 4 | Aprendizado mais esperto (resumo do estilo de cada loja) | ⏳ |
| 5 | Servidor 24h e várias lojas | ⏳ |
| 6 | Story com arte (nome do produto e preço na imagem) | ✅ testado: story postado no @vbsistemas |
| 6b | Identidade da loja: logo e cor da marca no story | ✅ pronto, falta testar no WhatsApp |
| 6c | Importar as legendas antigas do Instagram (a IA já começa no jeito da loja) | ✅ pronto, falta testar |
| 6d | Modelos de story: simples, limpo e completo | ✅ pronto, falta testar |
| 6e | Ajustes da arte do story por texto (a arte aprende o gosto da loja) | ✅ pronto, falta testar |
| 6f | Copiar o layout de uma arte que a loja já tem (comando *exemplo*) | ✅ pronto, falta testar |
| 7 | Carrossel (várias fotos num post), automático | ✅ pronto (falta o teste real) |
| 8 | Vídeo e Reels | 📌 prometido: próxima etapa de conteúdo |

## Como o código está organizado

```
app/
  config.py       lê as configurações do arquivo .env
  banco.py        banco de dados SQLite: lojas, conversas e histórico de legendas
  ia.py           manda a foto para a IA (Claude) e recebe produto, legenda e hashtags
  ia_compativel.py o mesmo, para Groq e Grok (xAI)
  provedores.py   escolhe qual IA usar (PROVEDOR_IA no .env)
  aprendizado.py  monta o "estilo da loja" a partir do que ela aprovou e pediu para mudar
  conversa.py     a conversa: cadastro, foto, aprovar, ajustar, outra, cancelar
  publicador.py   publicador falso (salva na pasta saida/)
  instagram.py    publicador de verdade: posta no Instagram
  imagem.py       ajusta a foto para o Instagram (JPEG, proporção 4:5 a 1,91:1) e monta a arte do story
  whatsapp_nao_oficial.py  regras do WhatsApp de teste: quem o robô responde
simulador.py      um "WhatsApp" no terminal, para testar
whatsapp_teste.py liga o robô num WhatsApp de verdade (conexão não oficial)
instagram_teste.py testa o token do Instagram, a prévia da foto e uma postagem
listar_modelos.py mostra os modelos que sua chave do Groq/Grok pode usar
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

Testar com a IA de verdade: copie `.env.example` para `.env` e escolha a IA:

| IA | `PROVEDOR_IA` | Chave | `MODELO_IA` |
|----|---------------|-------|-------------|
| Claude (Anthropic) | `anthropic` | `ANTHROPIC_API_KEY` | vazio = `claude-opus-5-5` |
| Groq | `groq` | `GROQ_API_KEY` | um modelo com visão (veja abaixo) |
| Grok (xAI) | `xai` | `XAI_API_KEY` | um modelo com visão (veja abaixo) |

No Groq e no Grok, o modelo precisa aceitar **imagem** ("vision"). Para ver os modelos da sua chave:

```bash
python listar_modelos.py
```

Depois rode:

```bash
python simulador.py
```

No simulador, mande uma foto assim:

```
/foto fotos/vestido.jpg vestido floral R$ 89,90, P ao GG
```

## WhatsApp de teste (não oficial)

> ⚠️ Só para testes. O WhatsApp não permite robôs não oficiais e pode bloquear o número.
> Para lojas de verdade, vamos usar a API oficial da Meta.

Roda no seu computador e fica ligado enquanto o terminal estiver aberto.

```bash
python whatsapp_teste.py --sem-ia
```

1. Na primeira vez aparece um **QR Code** no terminal.
2. No celular: WhatsApp > **Aparelhos conectados** > **Conectar um aparelho**, e escaneie.
3. Abra o chat **"Você"** (a conversa consigo mesmo) e mande uma foto.

Quem o robô responde:

- **Você mesmo, no chat "Você"**: sempre.
- **Números em `NUMEROS_PERMITIDOS`** no `.env` (ex.: um colega da loja): só esses.
- **Todo o resto é ignorado**: grupos, status e suas conversas com clientes e amigos.

A sessão fica salva em `whatsapp_sessao.db`. Esse arquivo funciona como estar logado na sua conta: não compartilhe e não envie para o GitHub (ele já está no `.gitignore`). Para desconectar, remova o aparelho em "Aparelhos conectados" no celular.

Sem o `--sem-ia`, o robô usa a IA de verdade e precisa da chave no `.env`.

## Instagram

O robô posta quando você aprova, se no `.env` estiver `PUBLICADOR=instagram`. Menu de aprovação:

| Resposta | O que faz |
|---|---|
| **1** | posta no feed |
| **2** ou um texto | ajusta a legenda (ex.: _mais curta_, _preço R$ 4.999_) |
| **3** | outra legenda |
| **4** | mostra a arte do story no WhatsApp, antes de postar |
| **5** | posta no feed e no story |
| **6** | posta só o story |
| **0** | cancela |

### Carrossel (automático)

Não tem botão nem comando: mande **várias fotos seguidas** (ou um álbum) e elas viram um carrossel.

- Num **álbum**, o WhatsApp avisa quantas fotos vêm e o robô espera chegarem todas. Fotos mandadas uma por uma: ele espera **8 segundos** sem chegar foto nova (dá para mudar com `ESPERA_FOTOS=` no `.env`). Uma foto só continua sendo um post normal.
- Escreva o preço ou a descrição junto de qualquer foto, ou logo depois delas: o texto vale para o post inteiro (e manda na hora, sem esperar).
- A IA olha as fotos juntas e escreve **uma legenda** para o carrossel. Até 10 fotos (limite do Instagram). Com o Groq, as fotos vão para a IA juntas num **mosaico** (uma imagem só, numerada), porque o plano grátis aceita pouco por minuto.
- Todas as fotos saem no formato da primeira (em pé, quadrada ou deitada), como o Instagram exige.
- O story (opções 4, 5 e 6) usa a primeira foto.
- No simulador: `/foto f1.jpg f2.jpg f3.jpg capinhas R$ 30`.

A arte do story tem três modelos (comando **story simples**, **story limpo** ou **story completo**):

| Modelo | Como fica |
|---|---|
| **simples** (padrão) | foto na tela toda, sem desfoque; logo no canto; nome e preço embaixo |
| **limpo** | foto na tela toda e a logo no canto, sem texto |
| **completo** | fundo desfocado, foto no centro, logo em cima, nome e etiqueta de preço |

No modelo completo, a arte tem o nome da loja em cima, a foto no meio e, embaixo, o nome do produto com o preço numa etiqueta. O preço só aparece se você escreveu junto com a foto (ex.: _capinha R$ 30_); sem preço, a etiqueta diz "Chama no direct!". O story não mostra legenda, por isso o texto vai desenhado na imagem.

### Ajustar a arte do story

Depois da prévia (**4**), qualquer texto vira **ajuste da arte**: _texto em caixa_, _letra condensada_, _chamada "Venha garantir o seu!"_, _logo maior_, _logo à direita_, _logo embaixo_, _logo sem fundo_, _texto em cima_, _texto no meio_, _centraliza o texto_, _letra maior_, _letra preta_, _tira o preço_, _sem o nome_, _mais claro_, _preço R$ 30_. A IA traduz o pedido e o robô mostra a prévia nova na hora.

- Os ajustes ficam **salvos para a loja**: os próximos stories já saem do mesmo jeito.
- Nome e preço trocados na arte valem só para aquele post.
- Para mudar a legenda nesse momento, comece com **legenda** (ex.: _legenda mais curta_).
- A qualquer hora: **arte** _pedido_ (ex.: _arte logo maior_) ajusta sem precisar de foto; **arte padrão** desfaz todos os ajustes.
- Os ajustes valem nos modelos **simples** e **limpo**. Se a loja estiver no completo, o robô troca para o simples.
- Se a IA falhar, o robô ainda entende os pedidos mais comuns por palavras-chave.

**Copiar uma arte da loja:** mande **exemplo** e depois o print de um story ou post que a loja já fez e gosta. A IA olha onde ficam a logo e o texto, as cores e os tamanhos, e guarda isso nos botões da arte (substituindo os ajustes anteriores). Além das posições e cores, ele copia o **texto em caixa** (fundo atrás do texto), a **letra condensada** (Impact no Windows) e a **chamada fixa** da loja (ex.: "Venha garantir o seu com os melhores preços!!!"), que passa a aparecer em toda arte. Fica parecido, não idêntico: a fonte exata e os enfeites não são copiados. Se algo ficar diferente, corrija com texto (_logo maior_...).

**Cores automáticas (padrão):** em cada post, o robô olha a foto. A letra fica branca em foto escura e preta em foto clara, para nunca sumir. A etiqueta do preço usa a cor mais marcante da foto, para combinar com o post; se essa cor sumiria no fundo, usa a cor contrária. Com **cor azul** (ou outra), a etiqueta fica fixa; com **cor auto**, volta ao automático.

### Escrever no jeito da loja

No fim do cadastro, o robô lê as legendas dos últimos posts do Instagram (sem as hashtags) e usa como exemplo. Assim a IA já começa escrevendo parecido com a loja, sem esperar o aprendizado das aprovações. Para ler de novo depois, mande **importar legendas**. Sem histórico, o tom padrão é próximo e descontraído.

### Logo e cor da marca

| Comando no WhatsApp | O que faz |
|---|---|
| **logo** | o robô pede a logo; a próxima imagem vira a logo da loja |
| **cor rosa** ou **cor #E91E63** | fixa a cor da etiqueta do preço |
| **cor auto** | a etiqueta e o texto combinam com cada foto (padrão) |
| **cor** | mostra a cor atual |
| **tirar logo** | volta a escrever o nome da loja no topo do story |

Com a logo salva, ela aparece no topo do story numa placa branca, e a **cor da etiqueta é tirada da própria logo**. O ideal é mandar a logo em **PNG com fundo transparente, como documento** (📎 > Documento), porque como foto o WhatsApp tira a transparência. Se a logo vier como foto com fundo branco, o robô tira o fundo sozinho.

O que precisa:

1. Uma conta do Instagram **Profissional** (Criador ou Comercial). Para testes, use uma conta nova.
2. Um app no painel de desenvolvedor da Meta (developers.facebook.com), com a API do Instagram, e um **token** dessa conta em `INSTAGRAM_TOKEN`. O token vale cerca de 60 dias.
3. Uma chave grátis do **ImgBB** (api.imgbb.com) em `IMGBB_API_KEY`. A API do Instagram não recebe o arquivo, só um link público da foto. Então a foto fica hospedada no ImgBB e se apaga sozinha em 1 hora.

Teste em partes, nesta ordem:

```bash
python instagram_teste.py
python instagram_teste.py --previa fotos/foto1.png
python instagram_teste.py --postar fotos/foto1.png "Teste do robô"
```

Para comparar os modelos de story com uma foto sua, sem postar nada:

```bash
python instagram_teste.py --story fotos/foto1.png "iPhone 15 Pro" "R$ 4.999"
```

Os três modelos ficam em `saida/story_simples.jpg`, `saida/story_limpo.jpg` e `saida/story_completo.jpg`, com a logo e a cor que a loja já mandou pelo WhatsApp.

O primeiro só confere o token, o segundo mostra como a foto vai ficar (em `saida/previa.jpg`) e o terceiro posta de verdade.

Rodar os testes:

```bash
python -m pytest
```

## Custos (estimativa)

- **IA**: no Claude, cada legenda custa poucos centavos de real. O Groq tem plano gratuito com limite de uso.
- **WhatsApp (API oficial)**: as mensagens que o lojista manda são grátis, e as respostas do robô têm 1.000 grátis por mês por número. Depois disso, cerca de R$ 0,035 cada. Um número só atende várias lojas.
- **Instagram**: grátis. A conta precisa ser Profissional (Criador ou Comercial).

## Limitações atuais

- Só fotos. Se mandar vídeo, o robô avisa que ainda não suporta. Vídeos entram depois (a ideia é tirar um quadro do vídeo para a IA analisar).
- Instagram: posts de uma foto, carrossel e stories. Ainda sem Reels, e uma conta só (a do token no `.env`).
