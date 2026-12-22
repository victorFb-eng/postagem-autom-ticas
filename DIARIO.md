# Diário do projeto

Este arquivo conta **como o sistema foi construído, em que ordem e por quê**. O `README.md` diz como usar; aqui fica a lógica por trás de cada decisão e os problemas que apareceram no caminho. Leia junto com o código: cada seção diz quais arquivos abrir.

---

## A ideia

Muitas lojas pequenas quase não postam no Instagram por falta de tempo ou de alguém de marketing. O sistema resolve isso assim:

1. O lojista manda **só a foto** no WhatsApp (pode escrever o preço junto).
2. Uma IA olha a foto, entende o que é e escreve **legenda e hashtags**.
3. O lojista **aprova, pede ajuste ou pede outra**.
4. Aprovado, o sistema **posta no Instagram** sozinho.
5. Com o tempo, ele **aprende o estilo** da loja (com ou sem emoji, sério ou divertido...).

---

## A regra de ouro da arquitetura: separar as "pontas" do "miolo"

O sistema tem um **miolo** (a conversa e a lógica) e **pontas** (por onde a mensagem chega e para onde o post vai). As pontas mudam muito: hoje é o WhatsApp não oficial, amanhã o oficial; hoje é uma IA, amanhã outra. O miolo não deveria mudar por causa disso.

Por isso o código conversa com as pontas por **interfaces**, que em Python aparecem como `Protocol`:

- `Gerador` (em `app/ia.py`): qualquer coisa que tenha o método `gerar(...)` e devolva `{produto, legenda, hashtags}`.
- `Publicador` (em `app/publicador.py`): qualquer coisa que tenha `publicar(imagem, texto)` e devolva um link.

A `Conversa` (o miolo) só conhece essas interfaces. Ela não sabe se a IA é o Claude, o Groq ou uma IA falsa, nem se o post vai para o Instagram ou para uma pasta. **Foi isso que permitiu trocar de IA e ligar o Instagram sem mexer na conversa.**

Quem decide qual peça usar é o `app/provedores.py`, lendo o `.env`.

---

## O caminho de uma foto, do começo ao fim

```
WhatsApp ──> whatsapp_teste.py ──> Conversa.receber()  (app/conversa.py)
                                        │
                                        ├─> montar_estilo()   (app/aprendizado.py)  lê o histórico da loja
                                        ├─> gerador.gerar()   (app/ia.py ou app/ia_compativel.py)
                                        │        devolve {produto, legenda, hashtags}
                                        └─> devolve as respostas (prévia + menu)
                                                 │
lojista responde "1" ──> Conversa ──> publicador.publicar()  (app/instagram.py)
                                        └─> imagem.py ajusta a foto ─> ImgBB ─> Instagram
```

---

## Etapa 1: o miolo e o simulador

**Arquivos:** `app/conversa.py`, `app/banco.py`, `app/ia.py`, `app/aprendizado.py`, `app/publicador.py`, `simulador.py`

### A conversa é uma "máquina de estados"

Cada loja está sempre em uma **etapa**, guardada no banco:

```
cadastro_nome → cadastro_ramo → cadastro_cidade     (só na primeira vez)
aguardando_foto → aguardando_aprovacao → (posta) → aguardando_foto
```

A mesma mensagem significa coisas diferentes dependendo da etapa. Um "1" em `aguardando_aprovacao` quer dizer "aprovar"; em `aguardando_foto` não quer dizer nada. Por isso `Conversa.receber()` sempre começa lendo **quem é a loja** e **em que etapa ela está**.

Qualquer texto que não seja um comando conhecido, durante a aprovação, é tratado como **pedido de ajuste**. Assim o lojista pode escrever natural ("tira o emoji") em vez de decorar comandos.

### Banco de dados: SQLite

Um arquivo só (`dados/banco.sqlite3`), sem precisar instalar servidor. Três tabelas:

- `lojas`: quem usa (a chave é o número do WhatsApp).
- `conversas`: a etapa atual de cada loja, guardada como JSON.
- `historico`: cada legenda gerada e o que a loja fez com ela (`aprovada`, `ajuste`, `rejeitada`).

### Como o sistema "aprende" (sem treinar nenhuma IA)

Treinar um modelo seria caro e complicado. O truque é outro: **a cada pedido, a IA recebe exemplos do que essa loja gosta.** O `montar_estilo()` junta:

- as preferências que a loja escreveu (comando `estilo ...`);
- os últimos pedidos de ajuste ("sem emoji", "mais curta");
- as últimas legendas aprovadas, como exemplo de tom.

Isso vai dentro do pedido para a IA. Quanto mais a loja usa, mais exemplos existem e mais a IA acerta de primeira. É uma técnica comum chamada *few-shot* (aprender por exemplos no próprio pedido).

### A IA devolve um formato fixo

Em vez de pedir "escreva uma legenda" e receber um texto solto, o pedido exige um formato com três campos: `produto`, `legenda`, `hashtags`. A classe `Legenda` (Pydantic) valida isso. Se a IA devolver algo fora do formato, o erro aparece na hora, em vez de quebrar o sistema mais adiante.

As instruções da IA ficam em `INSTRUCOES` (em `app/ia.py`): não inventar preço, usar hashtags locais se tiver cidade, terminar com chamada para ação etc.

### Por que existe uma IA falsa

O `GeradorFalso` (em `simulador.py`) devolve sempre uma legenda de teste. Serve para testar **o fluxo da conversa** sem gastar dinheiro com IA nem depender de internet. O mesmo vale para o `PublicadorFake`, que salva o post na pasta `saida/` em vez de postar.

### Testes automáticos

A pasta `tests/` confere o sistema sozinha (`python -m pytest`). Os testes usam IA e publicador falsos, e "fingem" as respostas das APIs, então **não gastam nada e não postam nada**. Sempre que algo muda, rodar os testes mostra se alguma coisa quebrou.

---

## Etapa 2: WhatsApp de teste (não oficial)

**Arquivos:** `whatsapp_teste.py`, `app/whatsapp_nao_oficial.py`

A biblioteca `neonize` conecta como se fosse o WhatsApp Web (QR Code). É **só para testes**: o WhatsApp não permite robôs não oficiais e pode bloquear o número.

### Três cuidados importantes

Como o robô roda no **número pessoal**, ele não pode sair respondendo todo mundo. As regras ficam em `deve_responder()`:

1. **Mensagens minhas para outras pessoas**: ignora. Só vale o chat "Você" (conversa consigo mesmo).
2. **Mensagens de outras pessoas**: só responde a números da lista `NUMEROS_PERMITIDOS`.
3. **Grupos, status e canais**: ignora sempre.

### O problema do loop infinito

No chat "Você", a resposta do robô também chega como "mensagem minha". Sem cuidado, o robô leria a própria resposta como um pedido, responderia de novo, e assim para sempre. Duas proteções:

- guarda os IDs das mensagens que ele mesmo enviou e ignora essas;
- coloca um **caractere invisível** no fim de toda mensagem do robô e ignora mensagens que terminam com ele.

### O 9º dígito

O WhatsApp às vezes identifica números do Brasil **sem o 9** (55 75 9 9999-8888 vira 557599998888). A função `normalizar()` tira o 9 dos dois lados antes de comparar, para não falhar por causa disso.

---

## Troca de IA: Claude, Groq e Grok

**Arquivos:** `app/ia_compativel.py`, `app/provedores.py`, `listar_modelos.py`

O plano inicial era o Claude, mas a API dele é paga desde o primeiro uso. Para testar de graça, entrou o **Groq** (que tem plano gratuito). Como o Groq e o Grok usam o "formato OpenAI" de API, um único arquivo (`ia_compativel.py`) atende os dois. A escolha fica no `.env`, em `PROVEDOR_IA`.

Diferenças em relação ao Claude:

- O formato da resposta não é garantido pela API, então o pedido termina com "responda **só** com um JSON assim: ...". O código procura o JSON no meio da resposta e **tenta de novo uma vez** se vier errado.
- Alguns modelos "pensam em voz alta" dentro de `<think>...</think>`. O código descarta essa parte antes de ler o JSON.
- O modelo **precisa enxergar imagem**. Da lista da conta, só o `qwen/qwen3.8-27b` servia: os outros eram só de texto ou de áudio.

### Problemas encontrados nos testes

| Erro | Causa | Solução |
|---|---|---|
| `404 model modelo_ia=qwen/...` | No `.env`, o nome da variável foi colado duas vezes | Deixar `MODELO_IA=qwen/qwen3.8-27b` |
| `429 Request too large` | O pedido reservava 2000 tokens de resposta; o plano grátis permite 1000 por minuto | Limite caiu para 800 (`MAX_TOKENS_IA`) |

Primeira legenda real: reconheceu o iPhone **Pro** pela foto (três câmeras), usou o nome da loja e a cidade. Pontos fracos: não falou da cor e algumas hashtags saíram estranhas. É um modelo pequeno e gratuito; para as lojas de verdade, vale comparar com o Claude.

---

## Etapa 3: postagem no Instagram

**Arquivos:** `app/instagram.py`, `app/imagem.py`, `instagram_teste.py`

### A foto precisa ser ajustada

O Instagram só aceita posts com proporção entre **4:5** (em pé) e **1,91:1** (deitada), e o formato mais seguro é JPEG. Foto de celular é 9:16, alta demais. Em vez de cortar (e talvez cortar o produto), o `preparar_para_instagram()` **encaixa a foto inteira** e preenche as laterais com a própria foto desfocada.

Depois do primeiro teste, ficou claro que o fundo desfocado não agrada a todo mundo. Por isso há quatro opções em `FORMATO_FOTO` no `.env`: `desfocado`, `branco`, `preto` e `cortar` (este preenche o post todo, mas perde as pontas da foto). O `python instagram_teste.py --previa foto.jpg` gera as quatro versões para comparar.

### A API não recebe o arquivo, só um link

A API do Instagram pede o **endereço público** da foto e vai buscá-la. Como o robô roda num computador de casa, sem endereço público, a foto vai antes para o **ImgBB** (hospedagem grátis) e se apaga sozinha em 1 hora. Com uma VPS, isso pode ser dispensado.

### E se a hospedagem cair?

No primeiro teste pelo WhatsApp, o ImgBB respondeu "fora do ar para manutenção" e o post não saiu. Para não depender de um serviço só, a `HospedagemComReserva` tenta o ImgBB primeiro e, se ele falhar, usa o **Litterbox** (litterbox.catbox.moe), que também apaga a foto em 1 hora e nem precisa de chave.

Nesse mesmo teste, a legenda disse "em perfeito estado" sem o lojista ter escrito isso. A regra da IA passou a proibir inventar **garantia e estado do produto**, além de preço e estoque.

### Primeiro post de ponta a ponta

Com a reserva no lugar, o teste completo funcionou: a foto mandada no WhatsApp ganhou legenda da IA (Groq), foi aprovada com **1** e virou um post de verdade na conta de teste **@vbsistemas**. Foi a primeira vez que o sistema inteiro rodou sem nenhuma parte falsa.

### Postar é feito em duas chamadas

1. `POST /{id}/media` com o link da foto e a legenda → cria um "contêiner".
2. Espera o Instagram processar a foto (`status_code` = `FINISHED`).
3. `POST /{id}/media_publish` com o contêiner → publica.
4. Busca o `permalink` para mandar o link do post no WhatsApp.

### Dois tipos de token

O painel da Meta pode gerar dois tipos de token, e o código aceita os dois:

- começa com **IG**: token do Instagram, usa `graph.instagram.com`;
- começa com **EAA**: token de "usuário do sistema" (o do "login unificado"), usa `graph.facebook.com` e **não expira**.

### O que foi preciso configurar na Meta

1. Conta do Instagram de teste, mudada para **Profissional > Criador**.
2. App em developers.facebook.com com o caso de uso da **API do Instagram**.
3. Um **portfólio empresarial** (exigido para o login unificado).
4. A conta de teste adicionada como **Testador do Instagram** e o convite aceito em Apps e sites.
5. Em "Gerar tokens de acesso", a conta conectada e o token gerado.

---

## Etapa 6: story com arte

Depois do primeiro post, a ideia foi deixar o sistema mais "vendável". O story foi o escolhido primeiro: é onde loja pequena mais vende, e uma arte pronta com o preço impressiona o lojista.

### O story não mostra legenda

A API do Instagram posta story (`media_type=STORIES`), mas o story não exibe a legenda nem aceita figurinhas pela API. Então o texto precisa ir **desenhado na imagem**. Quem desenha é o Pillow, a mesma biblioteca que já ajustava a foto do feed (`montar_story` em `app/imagem.py`):

- tela em pé, 1080x1920 (9:16);
- fundo com a própria foto desfocada e escurecida, para o texto branco aparecer;
- nome da loja em cima, foto no meio com cantos arredondados;
- embaixo, o nome do produto e o preço numa etiqueta amarela;
- o topo e o rodapé ficam livres, porque o Instagram cobre essas faixas (barra de progresso e caixa de resposta).

### De onde vêm o nome e o preço

A IA passou a devolver dois campos a mais: `titulo_story` (nome curto do produto) e `preco`. O preço segue a mesma regra da legenda: **só se o lojista escreveu**. Sem preço, a etiqueta diz "Chama no direct!". Como os dois vêm da IA, um ajuste como _preço R$ 4.999_ também muda a arte.

As fontes comuns não desenham emoji (viram quadradinhos), por isso os emojis são tirados do texto da arte. A fonte é procurada no computador (Arial no Windows, DejaVu no Linux).

### O menu ganhou três opções

**4** mostra a arte no WhatsApp antes de postar, **5** posta no feed e no story, **6** posta só o story. Para mandar a prévia, a conversa passou a responder também com imagens (`Imagem` em `app/conversa.py`), além de texto.

### E se o feed sair e o story falhar?

O link do feed fica guardado no estado da conversa (`link_feed`). Assim, ao tentar de novo com **6**, o robô posta só o story e **não repete o post do feed**. Com **0**, fica só o feed.

### Identidade da loja: logo e cor

A pergunta foi: dá para a IA "salvar" o estilo visual da loja, com logo e tudo? A resposta tem duas partes. A IA **escreve**; quem **desenha** é o código (Pillow). Então o sistema guarda a identidade de cada loja e o código usa em toda arte:

- **Logo**: o lojista manda `logo` e depois a imagem. Ela fica salva em `dados/imagens/logos/` e o caminho vai para a tabela `lojas` (coluna `logo_caminho`). No story, a logo vai no topo, sobre uma **placa branca**, para não sumir no fundo escuro (logo preta, por exemplo).
- **Transparência**: foto mandada pelo WhatsApp vira JPEG e perde o fundo transparente. Por isso o ideal é mandar a logo como **documento**, e o robô passou a aceitar imagem em documento. Se vier como foto, `preparar_logo` tira o fundo branco quando os quatro cantos forem brancos.
- **Cor da marca**: `cor_principal` olha os pixels da logo, ignora branco, preto, cinza e transparente, e escolhe a cor mais marcante. Ela vira a cor da etiqueta do preço. O texto da etiqueta fica preto ou branco conforme a cor de fundo, para sempre dar para ler. O comando `cor` permite trocar à mão.
- **Banco antigo**: as colunas novas (`logo_caminho`, `cor_marca`) são criadas automaticamente em bancos que já existiam, sem apagar nada.

O que a IA **não** consegue é recriar com fidelidade uma arte feita no Canva ou adivinhar a fonte da loja. Para isso, a ideia futura é a **moldura**: um PNG com o layout da loja e um espaço vazio onde o robô encaixa a foto.

### O que o primeiro cliente achou

Na primeira apresentação, o retorno foi:

1. **A legenda estava formal demais.** O aprendizado só começa depois de algumas aprovações, então no início a IA escrevia "certinho". Duas mudanças: o tom padrão agora é próximo e descontraído, e o robô **lê as legendas antigas do Instagram da loja** no fim do cadastro (`legendas_antigas` em `app/instagram.py`). Essas legendas entram no estilo como "o jeito da loja escrever", então a IA já começa parecida com ela. As hashtags do fim são tiradas antes (`tirar_hashtags_do_fim`), porque a IA cuida delas à parte.
2. **A arte do story estava carregada.** O cliente queria algo simples: a foto, a logo e o texto, sem desfoque. Surgiram os **modelos de story**. O padrão virou o **simples**: foto na tela toda, logo num canto sobre uma plaquinha branca e, embaixo, nome e preço. Para o texto aparecer sem desfocar nada, só o pé da foto é escurecido em degradê. O **limpo** tem só a foto e a logo, e o **completo** é a arte antiga. Foto deitada não é cortada (estragaria o produto): fica inteira sobre fundo branco.
3. **Carrossel** também foi pedido, e virou a próxima etapa.

O formato padrão da foto do feed também mudou de "desfocado" para **cortar**, pelo mesmo motivo.

Na mesma demonstração, a Meta respondeu "API access blocked" ao postar um story. Voltou sozinho pouco depois, sem mudança no código; a causa não foi confirmada. As mensagens de erro passaram a mostrar o código da Meta e uma dica do que fazer. Lição: em demonstração, mostrar a **prévia** (opção 4) em vez de postar ao vivo.

Depois disso, o story pela API funcionou na conta de teste, que é do tipo **Comercial**. A Meta diz que story pela API é só para conta Comercial (conta Criador costuma falhar), então a mensagem de erro do story passou a sugerir essa troca. Ao cadastrar uma loja, vale conferir o tipo da conta em **Tipo de perfil**.

### A arte do story aprende o gosto da loja

A pergunta seguinte foi se a arte também podia aprender. A solução foi a mesma ideia das legendas: **guardar os pedidos de ajuste**.

- A arte (modelos simples e limpo) virou um conjunto de **"botões"**: posição e tamanho da logo, plaquinha branca sim ou não, posição, alinhamento, tamanho e cor do texto, mostrar nome e preço, quanto escurecer a foto atrás do texto. Ficam em `app/arte.py`, com os valores padrão.
- Cada loja guarda só os botões que mudou (coluna `ajustes_story`, em JSON).
- Depois da prévia (**4**), o lojista escreve do jeito dele ("logo maior", "texto em cima"). A **IA traduz** o pedido para os botões, recebendo os valores atuais e devolvendo os novos num formato fixo (`AjusteArte`). O código confere e limita cada valor (a logo não passa de 2x, por exemplo).
- Se a IA falhar, `interpretar_simples` entende os pedidos mais comuns por **palavras-chave**. É uma reserva, e também é o que a IA falsa usa nos testes.
- Nome e preço trocados na arte valem só para aquele post. O resto fica salvo.
- Letra escura na foto: em vez de escurecer atrás do texto, o robô **clareia**.

No primeiro teste, o lojista pediu "a cor da legenda combinando com o post, ou contrária para não sumir". A IA respondeu que não dava, e com razão: esse botão não existia. Ela também entendeu "legenda" como o texto do post, quando ele falava do texto **escrito na arte**. Duas mudanças:

- **Cores automáticas**, que viraram o padrão. O código olha o pedaço da foto onde o texto vai ficar: letra branca em foto escura, preta em foto clara. A etiqueta do preço pega a cor mais marcante da foto (`cor_que_combina`, que reaproveita a mesma conta da cor da logo). Se essa cor for parecida demais com o fundo, ela é "girada" 180 graus no círculo das cores, virando a cor contrária (amarelo vira azul, por exemplo). Foto sem cor marcante usa a cor da marca.
- As instruções da IA agora explicam que, na arte, "legenda" quer dizer o texto da imagem.

Depois veio a pergunta: "se eu mandar uma foto, ele já pega de exemplo?". Até então não: toda foto era tratada como produto novo. Surgiu o comando **exemplo**: a próxima imagem é uma arte que a loja já fez, e a IA (que enxerga imagens) descreve o layout dela usando os **mesmos botões** da arte (`INSTRUCOES_EXEMPLO` em `app/arte.py`). Como reaproveita o formato `AjusteArte`, o resto do caminho é o mesmo dos ajustes por texto. O exemplo substitui os ajustes anteriores, e a cor da etiqueta copiada fica fixa. Limitação honesta: fica parecido, não idêntico.

No primeiro teste, o exemplo não foi lido. A causa exata ainda não foi confirmada, mas duas suspeitas foram tratadas: os modelos Qwen do Groq "pensam em voz alta" antes de responder, e isso pode gastar o limite de tamanho da resposta (agora vai um "/no_think" pedindo resposta direta); e modelos pequenos às vezes erram detalhes do JSON ("topo-centro" em vez de "topo_centro", número entre aspas), então há um plano B que aproveita a resposta mesmo assim. Se ainda falhar, a resposta da IA aparece no terminal para investigar. O menu da prévia do story também ganhou o **0 Cancelar**, que faltava.

No teste com um story real da loja (título numa caixa branca em cima, chamada numa caixa escura embaixo, letra alta e estreita), a IA descreveu certo o que viu, mas a arte não ficou igual: faltavam botões para isso. Entraram três: **texto em caixa** (`texto_estilo`, `cor_caixa`), **letra condensada** (`fonte`; usa a Impact do Windows ou outra parecida) e a **chamada**, uma frase fixa da loja com posição própria (`chamada`, `chamada_posicao`). O desenho passou a trabalhar com "blocos" de texto (o principal, com nome e preço, e a chamada): cada um tem sua posição e, se dois caem no mesmo lugar, ficam um embaixo do outro.

No mesmo teste, a foto do PS5 (quase quadrada) ficou com uma faixa branca em cima e a logo sumiu nela, e a foto pequena não era ampliada. Agora foto larga é ampliada até a largura da tela, centralizada, sobre a cor média da própria foto, escurecida. E o aviso "Criando a legenda..." virou "Analisando o seu exemplo..." quando é o caso.

Por que não usar uma IA que desenha a imagem inteira? Porque ela pode **alterar o produto** (mudar a cor do celular, deformar uma unha). Para loja que vende o produto real, é mais seguro a IA só decidir o layout e o código desenhar em cima da foto verdadeira.

---

## Etapa 7: carrossel automático

O cliente pediu carrossel, e a ideia foi não criar mais um botão: **várias fotos seguidas já viram carrossel**.

### O problema: o WhatsApp manda uma foto de cada vez

Mesmo num álbum, cada foto chega como uma mensagem separada. Se o robô respondesse cada uma na hora, faria três legendas para três fotos. A solução é o **agrupador** (`app/agrupador.py`): quando chega uma foto, ele espera alguns segundos; se chegar outra, junta e recomeça a contagem. Quando as fotos param de chegar, manda tudo de uma vez para a conversa. É a técnica chamada *debounce* ("esperar a pessoa terminar").

Detalhes que precisaram de cuidado:
- **Logo e exemplo não esperam**: quando o robô está esperando a logo ou uma arte de exemplo, a foto vai na hora (`Conversa.juntar_fotos`).
- **Texto no meio**: se a pessoa escreve "capinhas R$ 30" enquanto as fotos chegam, o texto vira a descrição delas e o grupo é enviado na hora.
- O agrupador usa um **relógio por telefone** (`threading.Timer`), para duas lojas mandando fotos ao mesmo tempo não se misturarem.

### A conversa guarda a lista de fotos

A `Mensagem` ganhou `mais_imagens` (as outras fotos) e o estado da conversa guarda os caminhos delas. Pedir outra legenda ou ajustar continua usando todas as fotos. Ao aprovar, o publicador chama `publicar_carrossel` em vez de `publicar`.

### Como o Instagram posta um carrossel

São três passos: criar um contêiner para **cada foto** (com `is_carousel_item=true`, sem legenda), criar o contêiner do **carrossel** (`media_type=CAROUSEL`, com a lista dos filhos e a legenda) e publicar esse último. O Instagram corta todas as fotos no formato da primeira, então o código já prepara todas assim (`preparar_carrossel`).

### O primeiro teste real: dois problemas

1. **Leu só a primeira foto.** Num álbum, o celular envia uma foto de cada vez, e entre uma e outra passaram mais de 5 segundos. O robô achou que tinha acabado. Solução: o WhatsApp manda antes um aviso de álbum (`albumMessage`) dizendo **quantas fotos vêm**; agora o robô espera chegarem todas (até 40 segundos). Para fotos mandadas uma por uma, a espera passou para 8 segundos.
2. **Erro 413 do Groq** ("Request too large... tokens per minute: Limit 7000"). No plano grátis, o Groq aceita no máximo 7.000 tokens por minuto, e cada foto gasta muitos. Solução: as fotos do carrossel vão para a IA juntas num **mosaico** (uma imagem só, em grade, cada foto com o número no canto), que gasta o mesmo que uma foto. E, se o limite estourar mesmo assim, o robô explica e guarda as fotos: é só responder **3** depois de 1 minuto. (Responder qualquer coisa depois de uma falha também quebrava; foi corrigido.)

### A IA olhando várias fotos

A IA recebe todas as fotos num pedido só e o aviso "este post é um carrossel com N fotos": se forem produtos diferentes, ela fala da variedade; se for o mesmo produto de vários ângulos, fala dele. Com o Claude, as fotos vão separadas e reduzidas (até 768 pixels). Com o Groq, vão no mosaico (ver acima).

---

## Ambiente de desenvolvimento: problemas e soluções

| Problema | Causa | Solução |
|---|---|---|
| "Python não foi encontrado" (Windows) | Python não instalado; o Windows tem um atalho falso que abre a Microsoft Store | Instalar pelo python.org marcando "Add python.exe to PATH" |
| "a execução de scripts foi desabilitada" | Política de segurança do PowerShell | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (uma vez) |
| Aviso de pacotes no "ambiente global" | `pip install` rodado sem o `.venv` ativado | Ativar o `.venv` antes de qualquer `pip` ou `python` |
| `/foto` dá erro de arquivo | Caminho sem a pasta | Usar `fotos/foto1.png` (botão direito > Copy Relative Path) |
| Arquivo novo "não existe" | Faltou baixar a atualização | `git pull` |

---

## Glossário rápido

- **API**: a "porta" pela qual um programa conversa com outro serviço (Groq, Instagram...).
- **Chave de API / token**: a "senha" que identifica você nessa porta. Fica só no `.env` e nunca vai para o GitHub.
- **`.env`**: arquivo com as configurações e chaves. O `.env.example` é o modelo, sem segredos.
- **Ambiente virtual (`.venv`)**: pasta isolada com as bibliotecas do projeto. Ativar com `.venv\Scripts\activate` (Windows) ou `source .venv/bin/activate.fish` (fish).
- **`git pull` / `git push`**: trazer as mudanças do GitHub / mandar as suas para lá.
- **Token (de IA)**: pedaço de texto que a IA conta para cobrar e limitar. Uma legenda usa algumas centenas.
- **Few-shot**: ensinar a IA mostrando exemplos dentro do próprio pedido.
- **VPS**: computador alugado que fica ligado 24 horas, para o robô não depender do seu notebook.

---

## Próximos passos

1. ~~Testar a postagem com o token da conta de teste.~~ Feito.
2. **Várias lojas**: cada uma com o próprio Instagram conectado.
3. **WhatsApp oficial** (Cloud API da Meta), para atender clientes sem risco de bloqueio.
4. **VPS**, para funcionar 24 horas.
5. Análise do app pela Meta, para sair do modo de teste.
6. ~~Story com arte.~~ Feito e testado.
7. ~~Logo e cor da marca no story.~~ Feito (falta o teste real).
8. ~~Importar as legendas antigas~~, ~~modelos de story~~ e ~~ajustes da arte por texto~~. Feito (falta o teste real).
9. **Moldura** personalizada (PNG com o layout da loja).
10. ~~**Carrossel**~~ (pedido de cliente): feito, automático (falta o teste real).
11. **Vídeo e Reels** (prometido): a IA analisa um quadro do vídeo e o robô posta como Reels.
