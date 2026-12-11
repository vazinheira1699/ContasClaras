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
- `grupos` — listas de valores (por exemplo, um por capítulo); cada valor do grupo
  tem um `id` próprio e o campo `grupo`.
- `verificacoes` — contas com `=`: termos com `+`/`-`, ids de valores e `soma(grupo)`.
- `indicadores` — fórmulas com `+ - * /`, calculadas a partir dos valores confirmados.
- `analise` e `cuidados` — orientações para a análise escrita pela IA.

Manutenção: quando a lei mudar, acrescente a nova entrada em `enquadramento`
(com a data de entrada em vigor), preencha `em_vigor_ate` na anterior e atualize
`revisto_em`. A aplicação não verifica sozinha se a lei mudou.

1.ª versão: 10 de dezembro de 2026, com base no Diário da República (ligações em cada entrada).
