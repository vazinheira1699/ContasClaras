# ContasClaras — contexto para continuar no Codex

Atualizado em 30 de outubro de 2026.

## Objetivo

Aplicação que recebe PDFs financeiros de autarquias portuguesas e produz apresentações PowerPoint editáveis, claras para pessoas sem formação contabilística. Deve preservar fontes, permitir revisão humana e distinguir orçamento previsto de execução. A apresentação deve usar linguagem formal em português de Portugal, sem tratar o utilizador por «tu» ou «você».

Objetivo de experiência: carregar PDF → identificar tipo, entidade, período e páginas relevantes → extrair e verificar → rever dados e alertas → descarregar apresentação.

## Ambiente do utilizador

- macOS, MacBook Pro M1 Pro (CPU 10 núcleos, GPU 16 núcleos), 32 GB de memória unificada.
- Pasta: ~/Desktop/estagio/ContasClaras
- Python 3.13.7; Node v26.13.0; npm 11.20.0; Ollama 0.40.13, versões reportadas pelo utilizador.
- Modelo atual: qwen3:14b, local através do Ollama. Preservar esta configuração.
- O projeto veio de Windows; .venv e node_modules foram recriados no Mac.
- Não existe integração Gemini/OpenAI/Claude na aplicação. Foram apenas discutidas possibilidades. Não enviar documentos para APIs externas sem autorização explícita.

## Tecnologias e estrutura

- backend/main.py: FastAPI, Pydantic, httpx, PyMuPDF e python-pptx. Código principal num único ficheiro.
- backend/.venv: ambiente Python, nunca guardar código aí.
- frontend/src/App.jsx: React com Vite; interface, revisão, JSON, gráficos e coordenação das operações.
- frontend/src/App.css: estilos existentes; preservar.
- Vite encaminha /api para http://127.0.0.1:8000, retirando /api.
- Ollama em http://127.0.0.1:11434.
- Não assumir que este documento substitui a leitura dos ficheiros reais. Inspecionar primeiro as versões presentes na pasta.

## Iniciar e parar

Backend, num terminal:

```bash
cd ~/Desktop/estagio/ContasClaras/backend
source .venv/bin/activate
python -m uvicorn main:app --reload
```

Frontend, noutro terminal:

```bash
cd ~/Desktop/estagio/ContasClaras/frontend
npm run dev
```

Manter a aplicação Ollama aberta. Frontend normalmente http://localhost:5173; usar o endereço efetivamente mostrado pelo Vite. Backend: http://127.0.0.1:8000/docs.

Diagnóstico do Ollama:

```bash
ollama list
ollama ps
```

Para parar, Control+C em cada terminal. Para desativar o ambiente Python: deactivate.

## Estado funcional confirmado pelo utilizador

- Leitura de PDFs com texto extraível e seleção de páginas.
- Explicação de uma página por IA local.
- Extração de totais, entidade, anos e tipo do documento.
- Revisão manual de campos; edição invalida verificações dependentes.
- Extração de receitas e despesas por capítulos, separadamente.
- Validação aritmética no Python, com Decimal.
- Verificação de correspondência do ano e exigência de evidência textual da extração de categorias.
- Gráfico de comparação entre orçamentos iniciais de dois anos.
- Exportação PowerPoint: quatro diapositivos sem categorias; seis com ambas as categorias verificadas. Gráficos/tabelas editáveis e notas de apresentação.
- Guardar e importar projeto JSON. Versão 3 associa ao SHA-256 do PDF; importação descarta verificações antigas e exige recalcular.
- Botão Preparar apresentação: seis etapas sequenciais (extrair/validar totais, receitas e despesas). Exige indicação prévia do ano e das páginas; preserva resultados parciais se uma etapa falhar.
- Textos estáticos revistos para linguagem formal; prompts pedem o mesmo às novas respostas da IA.

## Endpoints existentes a preservar

GET /; POST /ler-pdf; /testar-ia; /analisar-pagina; /extrair-totais; /validar-totais; /extrair-categorias; /validar-categorias; /gerar-powerpoint.

Ler assinaturas reais antes de alterar contratos. As extrações recebem ficheiro multipart. As verificações e a geração de PowerPoint recebem JSON.

## Regras e problemas já resolvidos

- Trocar de página não deve apagar totais ou categorias já extraídos.
- Trocar de PDF deve limpar resultados do documento anterior.
- Aceitar montantes portugueses como 624.422,81, 624 422,81 e 624422,81, distinguindo vazio de zero. Não aceitar formatos ambíguos silenciosamente.
- Não inventar ano nem substituir silenciosamente um ano extraído pelo ano esperado.
- No PDF original, o ano das categorias consta de separadores imediatamente anteriores. Há lógica específica de evidência que deve ser preservada ou substituída por uma solução demonstravelmente melhor.
- IA interpreta/extrai; Python calcula. Somas corretas não certificam a fonte, a coluna ou o período.
- Não duplicar subtotais e linhas de detalhe ao somar categorias.
- Uma categoria ausente não equivale a zero.
- Não inventar causas para variações.
- Não apresentar execução parcial como contas do ano completo.
- Não apagar verificações e proteções só para permitir uma exportação.
- Não presumir que o frontend tem de ser refeito: preservar funcionalidades existentes.

## Primeiro documento de referência: orçamento inicial

Orç Inicial.pdf, Freguesia da Quinta do Conde, 2026, 35 páginas.

- Página 5: totais e comparação.
- Página 8: categorias de receitas; ano no separador da página 7.
- Página 15: categorias de despesas; ano no separador da página 14.
- Receita e despesa previstas em 2026: 865 944,77 € cada.
- Orçamento inicial de 2025: 858 922,86 €.
- Diferença: 7 021,91 €; variação arredondada: 0,82%.
- Despesa com pessoal: 624 422,81 €.

Este é o cenário de regressão: continuar a funcionar após acrescentar execução orçamental. As páginas 5/8/15 são exemplos, nunca uma regra universal.

## Novo documento: execução orçamental

Ficheiro fornecido: RF 31-08-2026 (1).pdf.
Entidade: Freguesia de Sousel.
Título: Informação da Situação Financeira.
Data de referência: 31 de agosto de 2026.
25 páginas; texto extraível. Documento de execução parcial, não orçamento inicial nem prestação anual completa.

Páginas físicas do PDF:

| Páginas | Conteúdo |
|---|---|
| 2–3 | Receita prevista e cobrada; tabela continuada |
| 4 | Dotações e despesas pagas por capítulo |
| 5 | Resultado da execução orçamental |
| 8 | Demonstração do desempenho orçamental |
| 10–13 | Execução detalhada da receita |
| 15–19 | Execução detalhada da despesa |
| 21–22 | Execução do plano plurianual de investimentos |
| 24 | Execução das ações mais relevantes |
| 25 | Resumo de tesouraria |

### Valores de referência das páginas 2–5

| Indicador | Valor |
|---|---:|
| Receita prevista, excluindo saldo anterior | 263 012,30 € |
| Receita cobrada, excluindo saldo anterior | 144 862,48 € |
| Saldo da gerência anterior | 100 371,05 € |
| Total previsto incluindo saldo anterior | 363 383,35 € |
| Total cobrado apresentado incluindo saldo anterior | 245 233,53 € |
| Dotações da despesa | 363 383,35 € |
| Despesa paga | 149 218,17 € |
| Saldo de execução apresentado | 96 015,36 € |
| Taxa de execução da receita sem saldo anterior | 55,08% |
| Taxa apresentada incluindo saldo anterior | 67,49% |
| Taxa de execução da despesa | 41,06% |

Relação: 100 371,05 + 144 862,48 − 149 218,17 = 96 015,36.

O saldo anterior não é nova receita cobrada em 2026 e NÃO é «orçamento inicial anterior». As taxas de 55,08% e 67,49% usam âmbitos diferentes e não são intercambiáveis. Verificar as bases das percentagens do próprio documento em vez de copiar conclusões automaticamente.

Despesas pagas por capítulo (página 4): pessoal 66 613,26; bens e serviços 57 006,22; transferências correntes 19 448,67; outras despesas correntes 2 897,46; bens de capital 3 252,56. Soma: 149 218,17 €.

## Próxima etapa proposta

Acrescentar suporte a execução orçamental mantendo o modo orçamento inicial.

1. Inspecionar código e PDFs disponíveis; relatar lacunas antes de assumir estrutura.
2. Separar tipo de documento, período/data, valores previstos, cobrados e pagos, saldo anterior e fontes.
3. Começar pelo resumo de Sousel nas páginas 2–5, com suporte a extração de várias páginas. Manter revisão humana. Conferir posteriormente com mapas detalhados.
4. Acrescentar validações de somas, saldo e taxas com bases explícitas.
5. Adaptar interface e apresentação ao tipo. Não obrigar execução a ter comparação entre dois orçamentos iniciais.
6. Preservar importação/exportação JSON; se alterar esquema, versionar e manter leitura dos projetos anteriores.
7. Testar ambos os documentos; só depois generalizar a identificação automática de páginas e acrescentar OCR.

### Apresentação proposta para execução

- Identificação e período.
- Visão geral: receita cobrada, despesa paga e saldo anterior separado.
- Receitas: previsto vs cobrado e categorias.
- Despesas: dotações vs pago e categorias.
- Composição do saldo de execução, sem chamar lucro ao saldo.
- Fontes, limites e notas para apresentar em público.

### Critérios de aceitação

- Sousel identificado como execução até 31/08/2026.
- Totais de receitas obtidos mesmo com tabela repartida entre páginas 2 e 3.
- Valores de referência acima reproduzidos com páginas de origem.
- Saldo anterior não confundido com receita do período nem com orçamento anterior.
- Gráficos/textos distinguem previsto de executado e período parcial de ano completo.
- Alterações manuais invalidam cálculos dependentes.
- Exportação editável coerente com o tipo; nenhum número sem fonte ou cálculo rastreável.
- Orçamento da Quinta do Conde mantém o funcionamento anterior.
- Verificar sintaxe/build e testes pertinentes às regras; declarar o que não foi possível executar com Ollama/PowerPoint.

## Forma de colaboração

O utilizador está a aprender e prefere instruções curtas, por etapas. No VS Code, editar diretamente os ficheiros autorizados e explicar o que mudou, como verificar e quais os limites. Se entregar ficheiros fora do editor, entregar versões completas, não apenas trechos para substituir.

Antes de alterações, verificar estado Git. Preservar trabalho não commitado. Não eliminar .venv, node_modules ou código sem necessidade. Não publicar, fazer push, instalar serviços pagos ou trocar fornecedor/modelo por iniciativa própria. Manter chaves e documentos de teste fora dos commits por defeito.

Este documento comunica contexto. A primeira tarefa no editor será de inspeção, sem alterações; implementar quando o utilizador der essa instrução.
