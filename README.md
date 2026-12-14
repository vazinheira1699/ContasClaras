# ContasClaras

Aplicação local para ler documentos autárquicos, rever valores nas fontes e gerar
apresentações PowerPoint editáveis. Inclui Orçamento Inicial, Execução Orçamental
em PDF e balanços patrimoniais em XLSX com esquema reconhecido.

A leitura dos formatos reconhecidos é automática; outros layouts podem exigir
revisão manual. A geração exige confirmação humana e resolução das pendências.
O leitor XLSX não executa fórmulas, macros ou ligações externas.

## Obter o projeto

O repositório é privado: convide o colega como colaborador e peça-lhe que aceite
o convite com a própria conta GitHub.
Na pasta onde pretende guardar o projeto:

```sh
git clone --branch chore/preparar-instalacao https://github.com/vazinheira1699/ContasClaras.git
cd ContasClaras
```

Transfira o projeto inteiro, incluindo `backend/assets/tema_sousel`, necessário
para as apresentações. Recrie os ambientes e dependências no computador de
destino; não copie `.venv` ou `node_modules` do macOS para o Windows.
Os documentos de `documentos-teste/`, projetos JSON e apresentações geradas estão excluídos
do Git e devem ser partilhados separadamente, quando autorizado.

## Preparar o computador

- Python **3.13**, com o comando `py` no Windows ou `python3.13` no macOS.
- Node.js **26** e npm, usados nas verificações locais desta versão.
- Git, para obter e atualizar o repositório.
- [Ollama](https://ollama.com/) para os percursos de IA local.
- Tesseract com o idioma `por`, para páginas que necessitam de OCR.

As verificações locais foram realizadas em macOS. O arranque no Windows está
documentado abaixo, mas ainda não foi validado nesse sistema. Foi verificada a
resolução dos pacotes para Python 3.13 em Windows de 64 bits; isso não substitui
o teste da aplicação nesse computador.

## Arrancar no Windows — PowerShell

No primeiro terminal, a partir da pasta raiz `ContasClaras`:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Mantenha este terminal aberto. Execute o backend pelo Uvicorn: `main.py` isolado
apenas define a aplicação. Os comandos acima não exigem ativar o ambiente virtual.

Abra outro terminal na pasta raiz `ContasClaras`:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

`npm.cmd` evita depender da execução de scripts PowerShell. Abra o endereço
mostrado pelo Vite, normalmente `http://localhost:5173`.
Nas utilizações seguintes, execute apenas o comando Uvicorn no primeiro terminal
e `npm.cmd run dev` no segundo, mantendo o Ollama em execução quando necessário.
Utilize Ctrl+C em cada terminal para parar os servidores.

## Arrancar no macOS

No primeiro terminal, a partir da pasta raiz:

```sh
cd backend
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Noutro terminal, novamente a partir da pasta raiz:

```sh
cd frontend
npm ci
npm run dev
```

## IA e OCR locais

Depois de instalar e abrir a aplicação Ollama, descarregue o modelo e mantenha
o serviço em execução:

```sh
ollama pull qwen3:14b
ollama list
```

O backend contacta o Ollama em `127.0.0.1:11434`. As tabelas reconhecidas usam
leitores determinísticos; as funções de IA dependem deste modelo local.

### Percurso único: qualquer documento lido pela IA local

Por omissão, cada PDF ou Excel carregado é enviado à IA local (Ollama):

1. a IA identifica o tipo de documento, a entidade, o período e as páginas relevantes;
2. a aplicação vai buscar à base de regras (`backend/regras`, ver `LEIA-ME.md`) a ficha
   desse tipo: enquadramento legal em vigor na data de submissão, valores a extrair,
   contas a conferir e orientações da análise;
3. a IA extrai os valores, cada um com página (ou folha) e excerto;
4. o código procura cada número no documento (a começar pela página indicada pela
   IA) e retira do documento o excerto que se mostra; um número que não consta do
   documento fica por corrigir. Encontrar o número não prova que é o valor pedido:
   se a linha não tiver a designação, ou se o número for só parte de outro maior, um
   dado essencial fica assinalado e um complementar não é usado. Um valor trocado pela
   aplicação para uma conta coincidir também fica assinalado. Depois faz as contas e
   calcula os indicadores (a IA não faz contas);
5. a pessoa revê, corrige, acrescenta ou retira valores e confirma. Um dado essencial em
   falta tem de ser acrescentado. Antes de gerar a apresentação, a pessoa confirma
   explicitamente cada valor assinalado e cada conta que não coincide;
6. a IA escreve uma breve análise só com os valores confirmados (cada número é
   comparado com esses valores) e é gerada a apresentação.

A IA lê todas as páginas com conteúdo: as páginas principais e as da secção complementar
da ficha de regras e, depois, as restantes em blocos (mapas de detalhe, plano de
investimentos…), de onde tira outros valores relevantes (totais, investimentos,
compromissos). Ficam na revisão como «Outros valores do documento». Num documento de
20 a 30 páginas, a leitura demora alguns minutos; `CONTASCLARAS_LEITURA_COMPLETA=0` lê só
as páginas principais.

A aplicação também calcula, sem a IA: o tempo decorrido do ano e a execução da receita,
da despesa e do investimento face a esse tempo; as somas por tipo pelos códigos do
classificador económico (receita e despesa correntes e de capital, transferências,
receitas próprias, pessoal); o saldo do período sem o saldo anterior; a comparação com o
mesmo período do ano anterior (coluna n-1 da demonstração do desempenho orçamental).
Cada indicador tem uma leitura simples, definida na ficha de regras, que a IA usa na
análise. A análise é escrita para cidadãos e eleitos locais e, por omissão, com o modo de
raciocínio do modelo (`CONTASCLARAS_OLLAMA_PENSAR=0` desliga; fica mais rápida).

Ao gerar uma apresentação, os valores confirmados ficam guardados em `backend/historico`
(só neste computador, fora do Git). Num relatório seguinte da mesma entidade, a análise e
a apresentação comparam-no com o relatório anterior e com o do mesmo período do ano anterior.

A resposta da IA tem um campo fixo por valor e por lista da ficha do tipo, e um
limite de tamanho, para que um modelo pequeno não invente identificadores nem
escreva até encher o contexto.

Tipos com ficha: execução orçamental / situação financeira, orçamento inicial e
balanço. Outros documentos seguem a ficha `generico` (a IA escolhe os valores e a
apresentação avisa que não houve regras específicas). Num Excel com uma linha por
entidade, a aplicação pede a entidade a analisar. As respostas da IA ficam em
`backend/.cache-ia-local`: o mesmo documento não é lido duas vezes.

Com o Ollama fechado, a leitura termina com uma mensagem a pedir para o abrir. O
percurso anterior (leitura por regras, por tipo de documento) continua disponível
na caixa «Usar o percurso anterior», enquanto o novo é testado com documentos reais.

### Experimentar outro modelo local

O modelo é configurável sem mexer no código. Em `backend/.env` (não vem no Git):

```sh
CONTASCLARAS_OLLAMA_MODELO=qwen3.8:27b
CONTASCLARAS_OLLAMA_TEMPO=900
```

O primeiro valor escolhe o modelo (por omissão `qwen3:14b`); o segundo, opcional,
aumenta o tempo de espera em segundos para modelos mais lentos. São lidos em cada
pedido. `CONTASCLARAS_OLLAMA_CONTEXTO` (por omissão 16384 tokens) define quanto texto
do documento cabe num pedido; aumente-o só se a placa gráfica tiver memória para isso.

Numa placa de 12 GB (por exemplo, RTX 5070), o `qwen3:14b` só cabe inteiro na placa
com a cache do contexto em 8 bits: variáveis do Ollama `OLLAMA_FLASH_ATTENTION=1` e
`OLLAMA_KV_CACHE_TYPE=q8_0`, e reabrir o Ollama. Em alternativa, use
`CONTASCLARAS_OLLAMA_CONTEXTO=12288`. Modelos de 27B ou maiores precisam de uma placa
de 24 GB. O modelo tem de estar descarregado (`ollama pull qwen3.8:27b`); o
qwen3.8:27b tem cerca de 17 GB e precisa de uma versão recente do Ollama.

Para comparar modelos com os documentos de teste, na pasta `backend`:
`python avaliar_modelo_local.py qwen3:14b qwen3.8:27b` (acrescente `--todos` para
usar todos os documentos). Cada modelo faz o percurso único completo e o resultado
é comparado com uma leitura ideal tirada da leitura por regras: tipo identificado,
valores certos, contas que coincidem, valores recusados, tempo e parte do modelo na
placa gráfica. O relatório fica em `backend/avaliacao-modelo-local.txt` e o detalhe
de cada documento (pedidos, tokens, respostas do modelo e valores recusados) em
`backend/avaliacao-respostas`.

Instale o Tesseract segundo a [documentação oficial](https://tesseract-ocr.github.io/tessdoc/Installation.html)
e confirme que `tesseract --list-langs` inclui `por`. No Windows, a pasta que contém
`tesseract.exe` deve estar no `PATH` do terminal que inicia o backend.
O idioma pode estar instalado no sistema ou em `backend/.ocr/tessdata/por.traineddata`;
esta pasta local é detetada automaticamente e não vem no Git. Em alternativa,
`OCR_TESSDATA_DIR` deve apontar para a pasta que contém o modelo, não para o ficheiro.
Reinicie o backend depois de alterar estas variáveis. Consulte [OCR.md](backend/OCR.md)
para os comandos e o [modelo português oficial](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/por.traineddata).

## Verificar a instalação

Com o backend iniciado, consulte `http://127.0.0.1:8000/docs` e
`http://127.0.0.1:8000/estado-ocr`. Para páginas digitalizadas, o segundo deve
indicar `disponivel: true`. A interface abre no endereço apresentado pelo Vite.

Na pasta `backend`, Windows: `.\.venv\Scripts\python.exe -B -m unittest discover -s .`.
No macOS: `.venv/bin/python -B -m unittest discover -s .`.
Os testes que dependem dos documentos privados são ignorados quando estes faltam.
Na pasta `frontend`, execute `node --test`, `npm.cmd run lint` e
`npm.cmd run build` no Windows; no macOS, use `npm` em vez de `npm.cmd`.

O frontend encaminha `/api` para `127.0.0.1:8000`; mantenha o backend nessa porta
ou ajuste explicitamente `frontend/vite.config.js`. `backend/requirements.txt`
fixa as dependências Python diretas; não é um lock completo das transitivas.
Consulte [o contexto do projeto](CONTEXTO_PROJETO.md) e [o guia do frontend](frontend/README.md)
para formatos suportados, funcionamento, limites e verificações anteriores.
