# Base de regras

Um ficheiro JSON por tipo de documento. A IA local recebe a lista de tipos para
identificar o documento e, depois, as regras do tipo escolhido para extrair e
analisar os valores. As contas (`verificacoes`) e os indicadores são calculados
pelo código, nunca pela IA.

Campos de cada ficheiro:

- `id`, `nome`, `descricao`, `indicadores_tipo` — identificação do tipo.
- `revisto_em` — data da última revisão desta regra (mostrada na aplicação e na apresentação).
- `enquadramento` — diplomas e disposições, com `em_vigor_desde` e `em_vigor_ate`
  (vazio = em vigor). Só entram na leitura as entradas em vigor na data em que o
  documento é submetido.
- `valores` — valores a extrair (`id` em minúsculas com `_`), com `obrigatorio` e, opcionalmente, `designacao`:
  palavras que têm de constar imediatamente antes do número no documento (entre as últimas 8 palavras; por
  exemplo `["receita", "corrente"]`). Um valor facultativo sem elas não é usado; um obrigatório fica por corrigir.
  Quando uma conta das `verificacoes` não coincide, a aplicação procura no documento, numa linha com a
  designação, o número que a faria coincidir, e troca o valor se a hipótese for clara (com aviso na revisão).
  Com `secao`, o valor é pedido num pedido à parte (ver `secoes`).
- `grupos` — listas de linhas de um quadro (por exemplo, um capítulo por linha). Com `colunas`, cada linha traz
  um valor por coluna (por exemplo, previsto e cobrado) e cada coluna é uma lista nas fórmulas, com o `id` da
  coluna. Com `classificacao` (`receita` ou `despesa`), a aplicação lê o código do classificador económico de
  cada linha (Decreto-Lei n.º 26/2002).
- `secoes` — pedidos à IA para valores de outras páginas: `procurar` são frases que escolhem as páginas a enviar;
  com `@ultima` no fim, só a última página com a frase (por exemplo, o total de um quadro com várias páginas).
- `agregados` — somas de uma lista pelos códigos do classificador (por exemplo, receita corrente = capítulos
  01 a 08). Só são calculadas se todas as linhas da lista tiverem código.
- `verificacoes` — contas com `=`: termos com `+`/`-`, ids de valores e `soma(grupo)`.
- `indicadores` — fórmulas com `+ - * /`, calculadas a partir dos valores confirmados, dos `agregados` e de
  `tempo_decorrido` (percentagem do ano decorrida na data de referência). `explicacao` diz em linguagem simples
  o que o indicador mede; `faixas` dão a leitura do valor (a primeira faixa cujo limite `ate` não é ultrapassado).
- `obrigatorio` marca os dados essenciais: só a falta de um dado essencial (ou um essencial que não se confirma no
  documento) dá erro e impede a apresentação. Os outros, se não constarem ou não se confirmarem, não são usados e
  aparecem num só aviso («Dados complementares não encontrados»).
- `faixas` podem ter `tom` (`positivo`, `neutro` ou `atencao`): a análise começa pelos pontos positivos e refere os
  de atenção de forma serena.
- `finalidades` — para que serve cada agrupamento da despesa (por código), para a análise apresentar a despesa pelo
  que permite fazer pela população.
- `analise` e `cuidados` — orientações para a análise escrita pela IA (para cidadãos e eleitos locais). Uma
  orientação pode ser `{"texto": …, "requer": [ids]}`: só entra se existir pelo menos um desses dados.

Manutenção: quando a lei mudar, acrescente a nova entrada em `enquadramento`
(com a data de entrada em vigor), preencha `em_vigor_ate` na anterior e atualize
`revisto_em`. A aplicação não verifica sozinha se a lei mudou.

1.ª versão: 10 de dezembro de 2026, com base no Diário da República (ligações em cada entrada).
2.ª versão: 11 de dezembro de 2026 — listas com colunas, secções, somas por código, tempo decorrido e leituras.
