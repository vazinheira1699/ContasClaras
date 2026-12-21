# ContasClaras — contexto para continuar no Codex

Atualizado em 21 de dezembro de 2026.

## Novos formatos de relatórios de execução — 20 de novembro

Relato do Gabriel: erros na leitura e impossibilidade de chegar ao PowerPoint.
Os documentos de Samora Correia continuavam a funcionar; o bloqueio vinha de
relatórios de outras freguesias, com organização diferente. Branch
`fix/leitura-novos-relatorios`, criada em `feat/estilos-apresentacao` depois de
guardar os estilos de 11 de novembro num commit próprio.

- **Freguesia de Cano** (`RF 24102025.pdf`, programa FreSoft): o quadro de
  receitas do resumo começa na página 2 e termina na 3. `identificacao.py` aceita
  uma página com o cabeçalho e capítulos com código, ainda sem o total, como
  primeira parte do quadro; páginas consecutivas do mesmo quadro formam uma única
  seleção (receitas [2, 3]). O mesmo para despesas. Sem a continuação com o total,
  continua bloqueado.
- **Datas NCP26 com hífenes** («Final: 31-10-2025»): aceites em
  `referencia_data` e `ler_mapa_ncp26`, com o mesmo separador nas três partes.
  Separadores misturados continuam recusados.
- **Mapas com data final diferente da do relatório** (Cano: relatório a
  24/10/2025, mapas até 31/10/2025). Decisão do Gabriel: aviso e exportação só
  depois de confirmar. Na preparação automática, se os dois mapas indicam a mesma
  data final, no mesmo ano, os montantes são comparados com essa data
  (`MapaNCP26.data_final_publicada`). Totais coincidentes: alerta bloqueante
  `data_mapas_diferente` com decisão explícita (exigida por `conferir_revisao`).
  Totais diferentes: pendência. As datas das páginas dos mapas deixam de contar
  para o período único do relatório; são conferidas na conferência dos mapas. A
  apresentação usa a data do relatório; «Fontes e limites» e as notas indicam a
  data dos mapas e a confirmação. O percurso manual continua a recusar datas
  diferentes (`comparar_mapas(..., aceitar_data_mapa=False)`). Editar valores
  refaz o alerta a partir da nova comparação.
- **Quinta do Conde, maio de 2026** (`RF 31052026.pdf`): a página «Execução da
  Despesa segundo a Classificação Funcional» fica entre a tabela de despesas e o
  resultado. Passa a ser uma página intermédia reconhecida (só nessa posição, com
  esse título, a mesma entidade e data e sem linhas de quadro) e não entra na
  seleção: resumo [2, 3, 4, 6]. Outras páginas desconhecidas continuam a cortar o
  resumo. A prosa desta página fala da «execução total das despesas»: só se
  recusam linhas que comecem por «Total das …».
- Frontend: `ExecucaoAutomatica.jsx` mostra as decisões como no orçamento, com
  as fontes; a confirmação final e a exportação ficam bloqueadas até à decisão.
  `decisoesPendentesExecucaoAutomatica` em `execucaoAutomaticaProjeto.js`.
- Testes com o PDF privado de Sousel: identificavam-no pelo nome
  `RF 31-08-2026`, que o novo relatório da Quinta do Conde também tem. Passam a
  reconhecê-lo pelo conteúdo (`e_referencia_sousel`).

Verificação: 149 testes backend (16 novos em `test_relatorios_novos_formatos.py`;
os 11 das novas capacidades falham com o código anterior) e 32 JavaScript (1
novo), lint e build. Os 8 relatórios de execução de `documentos-teste` (Samora
Correia 2024–2025, Cano, Quinta do Conde maio e agosto de 2026) ficam preparados;
o Orçamento Inicial 2024 não muda. No Chrome, percurso completo com Cano (decisão
obrigatória, confirmação bloqueada até à decisão, PowerPoint descarregado) e com
Quinta do Conde maio (sem decisão). Diapositivos revistos como imagem
(LibreOffice); não aberto no PowerPoint nativo nesta etapa.
`Finanças_da_Freguesia_de_Sousel.pdf` é a apresentação de referência do design,
não um documento de entrada.

## Estilos da apresentação — 11 de novembro

Pedido do Gabriel: várias opções de estilo para o PowerPoint, com as cores do
município/freguesia identificado, para apresentar numa assembleia de freguesia
(design alegre e comunicativo, mas sóbrio). O estilo predefinido deve ser neutro.
Branch `feat/estilos-apresentacao`, criada em `chore/preparar-instalacao` (`18dfc2c`).

- Três estilos, escolhidos na lista «Estilo da apresentação» junto ao botão de
  gerar, em todos os percursos (Orçamento e Execução automáticos e manuais,
  Balanço Excel): **Neutro** (predefinido: ardósia, pedra e areia, sem cores
  associadas à entidade ou a partidos), **Cores da autarquia** e **Clássico**
  (o design anterior da referência, sem alterações).
- `backend/identidade_visual.py` e POST `/identidade-visual`: procura, nas seis
  primeiras páginas, uma imagem pequena na capa ou no cabeçalho (preferindo a que
  se repete) e calcula até três cores dominantes, ignorando brancos, pretos e
  cinzentos. Leitura local, sem serviços externos nem nomes de entidades. Devolve
  miniatura, cores e página. Heurística: o utilizador vê a imagem e pode mudar,
  acrescentar ou retirar cores. Nos PDF de Samora Correia encontra o brasão e as
  cores vermelho, ouro e verde. O XLSX não tem logótipo: a cor é escolhida à mão.
- `backend/temas.py`: modelo `EstiloApresentacao` (`tema`, `cores` #RRGGBB até
  três, `logotipo`), validado no servidor (400 se inválido). Ausente = Neutro.
  A paleta da autarquia suaviza a saturação, trata o ouro para não ficar
  azeitona, escurece as cores de texto até contraste ≥ 4,5:1 e, quando a cor
  principal é vermelha, mostra os montantes em cinzento-escuro (vermelho em
  finanças sugere valores negativos). Sem cores cromáticas usa a paleta neutra.
- `backend/powerpoint_moderno.py`: Neutro/Autarquia com fundo branco, capa com
  bloco de cor (brasão num cartão branco, se existir e estiver escolhido),
  marcador no título, faixa de três cores no rodapé, cartões arredondados,
  cabeçalhos de tabela na cor principal e gráficos com a paleta do estilo.
- `painel()` passou a marcar só a posição (`cc-painel`); o estilo desenha-o
  (bordas da referência no Clássico, cartão nos outros). Os geradores não mudaram
  o conteúdo: textos, notas, valores de gráficos e tabelas são iguais em todos os
  estilos (verificado por testes). Nos pedidos com PDF, o logótipo é sempre lido
  do PDF no servidor; as cores enviadas pelo cliente só alteram a aparência.
- Frontend: `EstiloApresentacao.jsx` e `estiloApresentacaoProjeto.js`; o estilo fica no
  estado da `App`, mantém-se ao mudar de documento, mas as cores do documento
  anterior são limpas. Não é guardado nos projetos JSON (escolhe-se ao exportar).

Verificação: 133 testes backend (11 novos) e 31 JavaScript (3 novos), lint e
build. Apresentações de orçamento, execução e balanço geradas com os documentos
reais nos três estilos e revistas como imagem (LibreOffice). No browser, o
percurso completo com o relatório de 30/09/2025 descarregou os três estilos.
Não foi aberto no PowerPoint nativo nesta etapa; confirmar antes de integrar.

## Preparar a instalação para um colega — 8 de novembro

Criados `backend/requirements.txt` e `README.md` na branch
`chore/preparar-instalacao`, a partir de `feat/documentos-variantes-automaticas`
(`ed951e2`), com estado Git inicialmente limpo. Não altera código da aplicação,
o modelo `qwen3:14b`, os formatos financeiros ou o tema das apresentações.

O requirements fixa as oito dependências Python diretas nas versões do ambiente
validado: FastAPI, HTTPX, Pydantic, PyMuPDF, python-multipart, python-pptx,
Starlette e Uvicorn. Inclui os pacotes necessários para os formulários e para
arrancar o servidor; não é uma cópia integral da `.venv` nem um lock das
dependências transitivas. Ollama/modelo e Tesseract/idioma `por` são instalados
separadamente. O frontend mantém `npm ci` e o `package-lock.json` existente.

O README documenta acesso ao repositório privado com a própria conta do colega,
branch completa, Python 3.13, Node 26, instalação e arranque em Windows/PowerShell
e macOS, OCR/IA, verificações e partilha separada dos documentos privados.
Conserva os recursos do tema; não se transferem `.venv` ou `node_modules` entre
sistemas. No Windows, os comandos usam o Python da `.venv` e `npm.cmd`, sem
exigir alterações à política de execução do PowerShell.

Verificação: instalação pelo requirements num ambiente temporário novo em
macOS/Python 3.13.7, `pip check` sem conflitos, Uvicorn disponível e os 122 testes
backend aprovados nesse ambiente. Resolução dos pacotes binários para Windows
64 bits/Python 3.13 também aprovada por `pip --dry-run`; a execução real em
Windows continua por validar no computador de destino. Ambiente original e
documentos preservados; ficheiros de verificação fora do Git. O comando
`node --test` documentado também passou os 28 testes JavaScript. `main` preservada.

## Novos documentos e seleção automática do leitor — 6 de novembro

O ContasClaras passa a escolher o percurso de leitura para PDF ou XLSX e alarga
as variantes financeiras reconhecidas. Trabalho na branch
`feat/documentos-variantes-automaticas`, iniciada em
`chore/limpeza-e-interface` (`a60d9f7`), preservando `main` e as alterações visuais
anteriores. O alargamento é feito nas regras e nos testes; não treina nem substitui
o modelo local `qwen3:14b`.

**Corpus PDF.** Foram reconhecidos e preparados os 14 novos PDFs: três Orçamentos
Iniciais de Samora Correia, de 2024, 2025 e 2026, e 11 relatórios de execução de
2024–2026. Os orçamentos mantêm capítulos, somas, fontes e comparações anuais
publicadas. O leitor também aceita a apresentação OCR inline das mesmas colunas,
recusando colunas adicionais, códigos ilegíveis e somas/percentagens divergentes.

Os relatórios de execução passam a aceitar percentagens com separadores de
milhares e a designação «Saldo da Gerência Anterior na posse». Quando o relatório
de março publica a rubrica 16 a zero e mantém o saldo transitado apenas no quadro
de resultado, os totais de receita são preservados sem lhes adicionar esse saldo.
Esse âmbito exige a prova literal das três colunas nulas da rubrica 16, os totais
publicados coerentes e a fonte separada do saldo no resultado. Não se confunde
ausência com zero nem se fabrica um total inclusivo. Os rótulos, taxas, equações,
mapas, interface e notas do PowerPoint apresentam o âmbito correto.

A identificação admite uma ou duas páginas estritamente narrativas entre as
tabelas de receita e despesa da mesma entidade e período, sem as incluir na
seleção financeira. Páginas desconhecidas, tabelas adicionais ou mudanças de
âmbito interrompem essa associação. Uma divergência entre a data no nome do
ficheiro e a data financeira do conteúdo gera um aviso; prevalece o conteúdo.

**Balanço XLSX.** `balanco_excel.py` reconhece o modelo das duas partes do balanço
e relaciona as entidades pelo NIF. O livro de teste contém 308 entidades e o ano
financeiro de 2025; a data de extração em 2026 não é usada como período financeiro.
O utilizador pesquisa e seleciona a autarquia. São apresentados oito campos de
síntese, nove conferências contabilísticas e fontes com folha/célula, código,
designação, valor e precisão original. Não se presume uma moeda quando o livro
não a identifica. Valores ausentes ou dependentes de fórmulas ficam por resolver.

A leitura é local e limitada a XLSX reconhecidos; não executa fórmulas, macros,
consultas ou código externo e recusa funcionalidades ativas não suportadas.
Verifica tamanho, estrutura do arquivo e limites de folhas/XML/células. A entrada
da aplicação valida extensão, tamanho e assinatura antes de selecionar o leitor.
Não se aplica o percurso orçamental a um balanço patrimonial.

POST `/preparar-balanco-excel` lê o livro e prepara a entidade selecionada;
POST `/gerar-balanco-excel` relê o original e exige assinatura atual, conferências
coincidentes e confirmação humana. O PowerPoint do balanço tem cinco diapositivos
e três tabelas editáveis. JSON versão 10 associa ficheiro e entidade; reabrir
repete a leitura e retira provas e confirmações guardadas. Mudar de entidade
também invalida a confirmação. Os formatos anteriores dos dois percursos PDF
continuam disponíveis.

**Revalidação da execução manual.** O novo âmbito de saldo não integrado não é
aceite na exportação JSON sem PDF. POST `/gerar-powerpoint-execucao-com-fonte`
recebe o original e a revisão, confere SHA-256/nome, páginas/leitura, período,
fontes e capítulos e reconstitui os mapas a partir do PDF. Não reutiliza alegadas
provas do cliente nem permite omitir capítulos zero. A exportação automática já
refaz a análise da fonte. Projetos legados mantêm o âmbito anterior por defeito e
exigem nova conferência quando as verificações deixam de corresponder aos dados.

**Verificação e limites.** Passaram 122 testes backend, 28 JavaScript, lint e build.
Foram testadas as variantes reais e sintéticas, provas falsas, fontes/períodos
trocados, omissões, divergências, ficheiros incompatíveis e confirmação obrigatória.
No Firefox, revistos o PDF de março e o XLSX, incluindo seleção, fontes, bloqueio
da exportação sem confirmação e limpeza dos dados ao trocar o ficheiro. A recuperação
JSON sem provas antigas e a associação à entidade foram verificadas por testes.
As APIs geraram as apresentações de
execução e balanço, com seis e cinco diapositivos. Ambas abriram no PowerPoint
nativo sem reparação; foram revistas integralmente após exportação local para PDF
com a opção de impressão, com fontes, tabelas, gráficos e avisos legíveis. Os
ficheiros de QA foram fechados, preservando a apresentação original do utilizador.

O suporte continua limitado aos formatos reconhecidos, com revisão humana; não
constitui uma auditoria global nem um leitor universal de folhas de cálculo.
PDFs/XLSX privados e artefactos de QA permanecem fora do Git. Os percursos de
Orçamento Inicial, execução anteriores, tema e animações existentes são mantidos.

## Confirmação e alertas na exportação do orçamento — 5 de novembro

Relato do utilizador: no PDF de Castelo Branco, assinalar «Confirmei no PDF» não
disponibilizava a apresentação. Reproduzido no ficheiro original: preparação
válida, sem pendências de dados, com dois alertas bloqueantes de diferenças entre
gráficos e quadros nas páginas 14 e 16. A confirmação global não substitui as
decisões explícitas exigidas para cada alerta. Os controlos estavam afastados da
confirmação e o motivo do bloqueio era pouco claro.

- `OrcamentoAutomatico.jsx` mostra a contagem de decisões em falta e um atalho
  para as resolver. Os alertas bloqueantes, as respetivas fontes e decisões passam
  a estar agrupados junto da exportação. Os avisos informativos permanecem na
  leitura dos resultados; nenhum alerta é eliminado ou aceite automaticamente.
- A confirmação final só fica disponível quando os dados estão preparados e
  todas as decisões estão registadas. Alterar uma decisão retira a confirmação
  anterior. Uma confirmação antiga não permite saltar alertas. A área de geração
  apresenta uma lista das pendências e uma ligação direta aos controlos em falta.
- A decisão mantém o âmbito existente: usar os quadros conferidos e omitir a
  comparação entre anos. Backend, assinaturas, validações e conteúdo financeiro
  não foram flexibilizados; o servidor continua a exigir todos os códigos de
  decisão e a confirmação. Não se presumiu a causa das diferenças dos gráficos.

Verificação: 90 testes backend, 24 JavaScript, lint/build e diff sem erros. Nova
regressão com dois alertas: sem decisões ou com apenas uma, exportação bloqueada;
ambas sem confirmação também bloqueiam; com ambas e revisão, gera e conserva as
fontes dos dois alertas nas notas. Teste com o PDF real pela API local: 400 com
zero/uma decisão, 200 com ambas e confirmação; PPTX de cinco diapositivos e duas
tabelas em `/private/tmp/contasclaras-castelo-exportacao`, fora do Git. Foi repetida
a leitura OCR integral do original nesta verificação.

No Firefox, testado o mesmo PDF de 188 páginas: contagem 2 → 1 → 0, confirmação
inicialmente indisponível, disponível após ambas as decisões e botão de gerar
disponível apenas depois da confirmação final. Desmarcar uma decisão voltou a
retirar a confirmação e a bloquear. Separador de teste fechado, restantes
preservados. Continuação na branch `chore/limpeza-e-interface`; main preservada.

## Limpeza e renovação da interface — 5 de novembro

Pedido: remover o que fosse dispensável e melhorar o design da página, mais
adequado às finanças autárquicas e com maior dinamismo. Branch solicitada
`chore/limpeza-e-interface`, criada em `main` limpo (`01a25e0`). Esta etapa é
guardada na branch para revisão visual; `main` conserva a versão anterior.

- Removidos quatro recursos do template sem referências no código:
  `frontend/src/assets/hero.png`, `react.svg`, `vite.svg` e
  `frontend/public/icons.svg`. O favicon do template foi substituído por
  `frontend/public/contasclaras.svg`, SVG local coerente com a nova marca.
- O README genérico React/Vite foi substituído por instruções específicas do
  frontend: execução, proxy, verificações e organização dos estilos. O HTML
  passa a usar `pt-PT`, título ContasClaras e descrição adequados ao projeto.
- Limpos `.DS_Store`, cache Python `backend/__pycache__` e build regenerável
  `frontend/dist`. Ambientes/dependências instalados, modelos OCR, documentos de
  teste, testes, contexto, lockfile e todos os recortes do PowerPoint são mantidos:
  continuam necessários. A limpeza não altera o histórico Git.
- `CabecalhoProjeto.jsx` acrescenta marca, introdução editorial, resumo do PDF
  efetivamente carregado e navegação Documento → Revisão → Apresentação.
  A atividade de geração usa o estado real da aplicação; as etapas não afirmam
  que os dados financeiros estão certificados. Sem documento, os atalhos das
  etapas seguintes não estão disponíveis.
- Estilos consolidados em `index.css`/`App.css`: fundo creme, verde profundo,
  tipografia do sistema e título serifado, cartões de valores legíveis, tabelas,
  alertas, fontes e área de confirmação/exportação com hierarquia mais clara.
  Sem bibliotecas, fontes externas ou serviços adicionais. Hover, foco, navegação
  suave e indicador de atividade respeitam a preferência por movimento reduzido.
- A área de upload aceita arrastar/largar um único PDF, reutilizando `lerPDF`
  e a leitura automática existente; seleção nativa e reler continuam disponíveis.
  O seletor mantém o ficheiro largado e documentos inválidos/múltiplos são
  rejeitados sem substituir o trabalho atual. Há um atalho de teclado para saltar
  diretamente para o carregamento. O seletor de modo permanece disponível.
- Leitura/identificação passam a uma disposição conjunta; ferramentas e percursos
  manuais são conservados. As duas preparações automáticas ganham âncoras de
  revisão e apresentação. Mantêm-se edição, JSON, fontes, confirmação obrigatória
  e bloqueios; backend, cálculos, modelo `qwen3:14b` e design do PPTX inalterados.

Verificação: 89 testes backend, 23 JavaScript, lint/build e diff sem erros. No
Firefox local, revistos a página inicial, o carregamento/identificação de Sousel
e Quinta do Conde, valores/fontes, navegação por âncoras, bloqueio da geração sem
confirmação e consulta real de página do PDF. Revisto o formulário em 320 × 480;
ajustada a tipografia móvel após inspeção. Arrastar/largar usa o mesmo leitor,
mas não foi feito um arrasto físico entre janelas nesta verificação. O separador
de teste foi fechado, preservando os restantes. O build pode ser recriado com
`npm run build`; `dist` fica fora do Git.

## Edição no painel automático de execução — 5 de novembro

Pedido explícito: permitir editar valores antes da apresentação diretamente no
painel automático. Branch `feat/editar-execucao-automatica`, a partir de `main`
limpo (`cbeff26`). Mantém Orçamento Inicial, percursos manuais, `qwen3:14b` local
e o gerador/design/animações existentes.

- Os oito valores do resumo e as colunas previsto/cobrado ou dotações/pago dos
  capítulos passam a campos editáveis, com vírgula decimal. Também é possível
  corrigir página e excerto literal, dentro das páginas reconhecidas da tabela.
  Entidade, período, códigos, designações e mapas não são alterados pelo cliente.
- Qualquer edição retira a confirmação humana e invalida cálculos, somas e mapas.
  Resultados antigos deixam de ser apresentados como válidos. O botão «Validar
  valores e fontes editados» volta a conferir tudo no servidor; depois é necessária
  nova confirmação. É possível repor explicitamente os valores extraídos.
- POST `/validar-execucao-automatica` recebe PDF, assinatura da análise original
  e edição tipada dos valores/fontes. Relê a origem, verifica a presença literal
  dos excertos/montantes e reutiliza os limites, equações e validadores de capítulos.
  Exige todos os campos/códigos, incluindo zeros. Recalcula a associação e a
  comparação dos mapas lidos no servidor, sem aceitar mapas ou provas do cliente.
- A revisão passa a ser manual: presença literal e somas não certificam por si
  só a interpretação da coluna/rubrica. Esta limitação é indicada no painel e
  nas notas da apresentação quando há alterações. Valores sem evidência ou
  diferenças por resolver continuam a bloquear a geração.
- A exportação automática aceita a edição, volta a validá-la e compara a assinatura
  do resultado revisto. Usa os valores revistos na apresentação; não os substitui
  silenciosamente pelos extraídos. Mudanças posteriores da fonte ou da edição
  exigem nova validação. Pedidos anteriores sem edição continuam compatíveis.
- JSON versão 9 conserva valores/fontes editados como rascunho, associados ao PDF
  original. Reabrir relê a origem, recupera apenas a edição e exige nova validação
  e confirmação; nunca restaura provas ou metadados guardados. Continua a aceitar
  versão 8. Orçamento v7 e projetos manuais anteriores permanecem inalterados.

Verificações: 89 testes backend e 23 JavaScript, lint/build e diff sem erros.
Cobrem correção com retificação literal exportada no PPTX e anotada nas notas,
fontes/montantes inventados, campos/códigos/metadados indevidos, limites, edição
após validação, divergências nos mapas e recuperação de JSON sem provas antigas.
No Firefox local, Sousel apresentou os campos editáveis: editar retirou a
confirmação e os resultados anteriores; um cêntimo sem fonte foi rejeitado;
repor o montante e validar recuperou cálculos/mapas, mantendo nova confirmação
obrigatória. Capítulos editáveis observados no navegador. A recuperação v9 foi
verificada por testes JavaScript; o seletor nativo impediu concluir essa observação
gráfica. Ficheiros de teste em `/private/tmp`, fora do Git.

## Preparação automática da execução orçamental — 5 de novembro

Continuação autorizada pelo utilizador. Branch `feat/execucao-automatica`, iniciada
em `main` limpo (`ff3e28f`). Estende a preparação automática ao relatório de Sousel,
preservando o Orçamento Inicial, o modelo local e os percursos anteriores.

- `backend/execucao_automatica.py` acrescenta POST `/preparar-execucao-automatica`.
  Identifica uma única sequência de resumo, entidade e data de referência; lê
  tabelas reconhecidas nas colunas previsto/cobrado ou dotações/pago/saldo e
  percentagens, incluindo linhas nativas ou OCR inline. Não usa páginas ou valores
  privados fixos. Recusa cabeçalhos/colunas desconhecidos e códigos ilegíveis.
- Extrai os oito campos existentes com fontes literais. A rubrica 16 identifica
  o saldo anterior, conferido nas duas colunas e no quadro de resultado, ficando
  fora dos capítulos de receita do período. Confere saldo de cada linha, graus
  de execução com base não nula e a correspondência do quadro de resultado com
  as tabelas. Sinal positivo explícito conserva-se na fonte; o valor é formatado
  sem alterar dígitos. Mantém saldo de execução negativo quando sustentado.
- Reutiliza `conferir_fontes`, `validar_execucao`, os modelos e validadores dos
  capítulos e os leitores/validadores NCP26 existentes. Conserva capítulos de
  valor zero, recusa duplicados/dados incompletos, confere ambas as somas e evita
  juntar entidades/períodos distintos. Não altera os validadores anteriores.
- Se forem identificados mapas, confere-os automaticamente com as 13 colunas,
  classificação completa, datas, totais e saldo anterior. Falhas ou diferenças
  bloqueiam a preparação; não se retiram mapas para permitir exportar. Se nenhum
  par de mapas reconhecidos for identificado, o resumo/capítulos podem ser
  apresentados com aviso explícito de que essa conferência adicional não foi feita.
- Em Sousel, reproduz páginas 2–5, oito capítulos de receita (sem saldo anterior),
  cinco de despesa e mapas 10–13/15–19. Apresenta as três taxas do resumo com as
  bases explícitas. Mantém 40,79% publicado/período corrente separado de 41,06%
  com pagamentos totais, sem chamar erro a uma diferença de base. Não inventa
  a data inicial que está por preencher nos mapas.
- `ExecucaoAutomatica.jsx` inicia após selecionar o modo de execução, normalmente
  já identificado no carregamento. Mostra campos/fontes, equações, taxas, gráficos,
  capítulos e a conferência dos mapas em leitura. O componente `MapasExecucao`
  ganhou uma opção de leitura sem os controlos manuais; o comportamento anterior
  permanece por defeito. O percurso anterior fica em «Extração e revisão manual
  da execução e projetos anteriores», mantendo os JSON 4/5/6 e a edição existentes.
- JSON versão 8, modo `execucao_automatica`, associado ao SHA-256 do PDF original.
  Guarda análise para consulta, mas reabrir recalcula resumo, capítulos e mapas e
  descarta provas e confirmações antigas. Versão 7 do orçamento permanece igual.
- POST `/gerar-execucao-automatica` recebe PDF e revisão, repete a preparação e
  confere assinatura/confirmacão. Não usa valores nem mapas fornecidos pelo
  cliente. Exporta com o gerador de execução existente: seis diapositivos,
  tema/animações, gráficos e tabelas editáveis, notas e fontes preservados.
  Não houve alteração de design nem de fornecedor/modelo (`qwen3:14b` local).
- Estes formatos são extraídos deterministicamente; a IA continua disponível
  no percurso manual para outros formatos. A preparação não é uma auditoria de
  todas as sub-rubricas e mantém obrigatória a revisão humana antes do PowerPoint.

Verificação: 86 testes backend, 21 JavaScript, lint/build e diff sem erros. Casos
de páginas deslocadas, zeros, saldo negativo/positivo explícito, códigos repetidos
ou ilegíveis, colunas incompletas/adicionais, períodos/entidades diferentes,
resultado inconsistente, mapas em falta ou divergentes, confirmação obrigatória,
assinatura alterada e montantes falsificados. Teste real de Sousel reproduz os
valores e bases esperados; a API local preparou e gerou seis diapositivos com
capítulos e mapas conferidos. O gerador visual existente foi reutilizado.

No navegador local, revista a preparação automática e a separação das taxas.
Sem confirmação, gerar estava bloqueado; após confirmar ficou disponível.
Reabrir um JSON v8 de teste com confirmação guardada voltou a desmarcá-la e a
bloquear geração. A ligação gráfica do Chrome falhou nesta sessão; a verificação
foi concluída num novo separador de Firefox, fechado sem alterar os existentes.
Ficheiros de QA permanecem em `/private/tmp`, fora do Git. Novos layouts podem
exigir o percurso manual. Balanços Excel continuam pendentes.

## Preparação financeira automática do Orçamento Inicial — 5 de novembro

Pedido: automatizar a extração/verificação após a leitura, começando pelo orçamento
de Castelo Branco e preservando Quinta do Conde, execução de Sousel e os percursos
anteriores. Branch `feat/preparacao-financeira-automatica`, a partir de `main` limpo
em `06a61e7`. A integração em main segue a autorização Git existente.

- `backend/orcamento_automatico.py` acrescenta POST
  `/preparar-orcamento-automatico`: usa a leitura correspondente ao PDF original,
  identifica ano/entidade únicos e quadros reconhecidos. Confere capítulos por
  código, montantes, percentagens, total publicado, igualdade receita/despesa e
  a síntese de totais quando existe. Cada valor tem página física e excerto literal.
- Reconhece as tabelas nativas da Quinta do Conde e os quadros municipais após
  OCR (incluindo rótulo, valor e percentagem na mesma linha). Não soma subtotais
  com capítulos, conserva zeros e bloqueia códigos repetidos, linhas não
  reconhecidas, anos/entidades incompatíveis e somas/percentagens divergentes.
  Espaços OCR na coluna monetária podem ser normalizados, sem mudar dígitos;
  a evidência literal é conservada. Não contém montantes/páginas privados fixos.
- A extração destes formatos é determinística, sem chamada à IA. `qwen3:14b`
  local permanece nos percursos de IA existentes; não foi substituído nem foi
  introduzido um serviço externo. Formatos não reconhecidos ficam por resolver
  e podem usar o percurso manual/IA, sem inventar rubricas ou fontes.
- A comparação anual é opcional e exige uma referência explícita a orçamentos
  iniciais com total atual coerente. Nunca se usa execução anterior, um valor
  ausente como zero, nem uma soma de parcelas sem âmbito confirmado para fabricar
  um orçamento anterior. Há decisão explícita quando comparações/gráficos
  reconhecidos divergem dos quadros ou apresentam bases incompatíveis.
- Castelo Branco: quadros das páginas 21/16, 11 capítulos por natureza e totais
  coincidentes. A leitura dos gráficos nas páginas 14/16 apresenta diferenças
  face aos quadros, sem causa determinada (pode haver âmbito distinto ou erro
  de leitura). A exportação exige aceitar usar os quadros conferidos e omitir
  comparação; a decisão e os limites ficam na apresentação. Não se corrige a fonte.
- Quinta do Conde: preserva 2026/2025, totais e variação de 0,82%. O rótulo
  «Total das Receitas» no quadro de despesas é assinalado; o âmbito é conferido
  com a tabela, a síntese e a soma dos capítulos. A execução de Sousel não usa
  este preparador e mantém os seus modelos/validações.
- `OrcamentoAutomatico.jsx` inicia a preparação quando se abre o modo Orçamento
  Inicial. Apresenta totais, fontes, capítulos expansíveis, comparação e alertas.
  A confirmação humana nunca é automática. Divergências bloqueantes exigem decisão
  e alterar uma decisão invalida a confirmação. O percurso anterior está em
  «Preparação manual do orçamento e projetos anteriores», sem remoção dos dados
  ou das funcionalidades de revisão/exportação/importação anteriores.
- JSON versão 7, modo `orcamento_automatico`, associado ao SHA-256 do PDF
  original. Guarda análise para consulta. Reabrir recalcula a preparação a partir
  do PDF e descarta provas, decisões e confirmação guardadas. Versões anteriores
  continuam a abrir nos percursos anteriores; não são convertidas silenciosamente.
- POST `/gerar-orcamento-automatico` recebe o PDF e a revisão (assinatura da
  análise, confirmação, códigos de decisão e opção de animação). O servidor
  confere o conteúdo original e repete a análise correspondente: não aceita
  montantes enviados pelo cliente. Uma análise alterada exige nova revisão.
  A assinatura liga o resultado à leitura; não é certificação de autenticidade.
- `orcamento_automatico_ppt.py` mantém python-pptx e o tema existente. Totais,
  tabelas e gráficos nativos/editáveis, notas com evidências, barras com base
  zero e paginação de capítulos longos. Cinco diapositivos sem comparação ou
  seis com comparação, podendo aumentar para quadros extensos. Sem comparação
  não se inventa um orçamento anterior para satisfazer o modelo antigo.
- Projetos financeiros gerados `contasclaras-*.json` passam a ser ignorados pelo
  Git, juntamente com PDFs, apresentações e modelos OCR. `package-lock.json` e
  documentos de contexto continuam versionados.

Limites: não é um leitor universal de todas as tabelas nem uma auditoria completa
do documento. Reconhecimento geométrico/OCR pode errar; fontes e decisões precisam
de revisão. Esta etapa automatiza o Orçamento Inicial reconhecido. A extração de
execução mantém o percurso existente; balanços Excel continuam pendentes.

Verificações desta etapa: 79 testes do backend e 19 JavaScript; lint, build e
`git diff --check`. Regressão dos orçamentos/executado anteriores, fontes literais,
capítulos/zeros/percentagens/síntese, conflitos de ano/entidade/comparação,
confirmação e decisões obrigatórias, alteração da fonte e tentativa de enviar
montantes falsificados. Verificada a exportação nativa/editável com/sem comparação
e a paginação de capítulos extensos.

No Chrome local, o PDF original de Castelo Branco completou leitura e preparação
sem selecionar páginas; foram revistos os totais, alertas, decisões e bloqueios.
Confirmar a revisão sem resolver divergências manteve o botão bloqueado; alterar
uma decisão desmarcou a confirmação. Reabrir um JSON de teste com confirmações
guardadas voltou a desmarcar tudo e a bloquear exportação. No PowerPoint, amostras
de Castelo Branco (5 diapositivos) e Quinta do Conde (6) abriram sem reparação.
Exportadas para PDF apenas localmente, com «Otimizado para impressão», e todos
os diapositivos inspecionados; revistos novamente cabeçalhos e comparação após
um ajuste visual. As amostras/JSON/PDF de QA ficaram em `/private/tmp`, fora do Git.

## Leitura automática — substitui o percurso manual como padrão

Pedido do utilizador: basta carregar um PDF; a aplicação deve escolher como o
interpretar, sem exigir que o utilizador identifique imagens ou selecione OCR.
Branch `feat/leitura-automatica-pdf`, iniciada em `main` limpo (`02c8e78`).

- `backend/leitura_pdf.py` centraliza leitura local por página. Usa texto nativo
  suficiente sem alterações; deteta ausência/texto corrompido, imagens sem cobertura
  textual suficiente e letras desenhadas como curvas. Não confundir as grelhas de
  tabelas nativas com esses caracteres. São heurísticas, sem valores/páginas fixos.
- Inspeção seguida de reconhecimento em lotes de quatro processos Tesseract,
  português `por`, 250 dpi/4000 píxeis, 60 segundos por página, PDF até 60 MB/500
  páginas. As imagens são renderizadas sequencialmente e só PNG passa aos workers,
  evitando partilhar objetos PyMuPDF entre threads. Temporários são eliminados.
- POST `/preparar-pdf` transmite progresso e resultado NDJSON. O frontend começa
  automaticamente ao selecionar o ficheiro, mostra progresso e permite cancelar.
  Só aplica o documento após conclusão válida e correspondência do SHA-256.
  A resposta `/ler-pdf` mantém o contrato JSON e acrescenta `pdf_sha256`, `leitura`
  e método/aviso em cada página. O OCR de cópias antigas continua identificado.
- O fluxo normal conserva o PDF original e o seu SHA-256: pré-visualização,
  extração, conferência de fontes e projeto JSON referem o mesmo ficheiro/páginas.
  Não há cópia a descarregar ou voltar a carregar. O JSON mantém os formatos
  anteriores; trabalhos feitos sobre cópias OCR antigas continuam a usar essas cópias.
- Leituras completas são reutilizadas em memória por hash, até três documentos e
  24 MB serializados/30 minutos de validade, com expiração na consulta seguinte.
  Não se guarda o PDF no cache nem se persiste texto reconhecido em disco. Não se
  guardam leituras incompletas. Reiniciar o servidor limpa o estado; pode exigir
  repetir a preparação. Alterações aos dicionários devolvidos não alteram o cache.
- O resultado distingue páginas com texto nativo, OCR, vazias e falhadas. As
  páginas falhadas conservam o texto parcial para consulta, mas são excluídas das
  sugestões e bloqueadas antes de chamar IA ou conferir fontes/mapas. As restantes
  páginas continuam utilizáveis. «Ler novamente» repete uma preparação incompleta.
- O tipo de análise é escolhido quando há um só tipo reconhecido. Ano/páginas dos
  dois modos são preenchidos apenas com candidatos únicos e válidos. Ambiguidades
  e secções desconhecidas ficam por decidir, sem usar os exemplos de Sousel/Quinta
  do Conde como páginas universais. Sugestões podem continuar a ser aplicadas e
  seleções manuais alteradas; dados financeiros não são extraídos só por ler o PDF.
- A ferramenta anterior de criar cópia OCR fica recolhida em «Ferramentas avançadas
  do PDF», mantendo compatibilidade. Limite de oito páginas aplica-se a essa
  ferramenta, não à leitura automática. `backend/OCR.md` descreve o fluxo atual.
- Totais/subtotais identificados literalmente na fonte também podem ser excluídos
  das categorias quando OCR coloca rótulo e colunas numéricas na mesma linha;
  comunica-se a exclusão sem alterar montantes nem remover rótulos adivinhados.
- Modelo `qwen3:14b`, português de Portugal, verificações financeiras, mapas NCP26,
  revisão humana e PowerPoint mantidos. OCR não certifica valores nem assegura
  todos os layouts; não apresentar a preparação concluída como validação financeira.
- Verificações: 70 testes do backend, 17 JavaScript, lint, build e diff sem erros.
  O PDF real de Castelo Branco foi inspecionado nas 188 páginas, com reconhecimento
  em 154 e sem falhas de leitura reportadas, em cerca de 245 segundos neste Mac.
  Identificou 2026/Orçamento Inicial e sugeriu receitas 21/despesas 16. Isto não
  certifica todos os montantes ou capítulos. Os dois PDFs de regressão mantiveram
  texto nativo exatamente igual, sem chamadas OCR adicionais.
- Conferência com Ollama local real: a leitura automática do original foi usada
  na extração de receitas da página 21. `qwen3:14b` devolveu 11 capítulos e a soma
  coincidiu com o total publicado. As três linhas de total/subtotal repetidas pela
  IA foram excluídas com observação explícita; não se misturaram com os capítulos.
- No Chrome local, selecionar um PDF misto de teste iniciou e concluiu a leitura
  sem outra ação; a página em imagem passou a mostrar texto com a indicação do
  método, conservando o original. Selecionar o relatório de Sousel escolheu
  Execução orçamental e preencheu as páginas 2–5, com data 31/08/2026.

As secções seguintes descrevem etapas anteriores; o fluxo manual aí descrito já
não é o percurso normal de carregamento.

## Continuação mais recente — OCR local e novos documentos

Branch de trabalho: `feat/ocr-local`, a partir de `main` limpo em `97bbec6`.
Integração em `main` após verificações, ao abrigo da autorização Git abaixo.

- Novos ficheiros privados inspecionados, sem alterar os originais:
  `documentos-teste/proposta_orcamental_cmcb_2026.pdf` (188 páginas, cerca de
  35 MB; proposta orçamental de Castelo Branco para 2026) e
  `BLC_2025_19.10.2026.xlsx` (balanço patrimonial de vários municípios em duas
  folhas). O Excel não é execução orçamental: importação/análise patrimonial
  continua pendente e exige um percurso próprio. Ambos permanecem ignorados.
- O PDF é misto: 54 páginas têm algum texto, 134 não têm texto extraível.
  Uma página com texto pode conter tabelas em imagem; as páginas 16 e 21 são
  exemplos. Não interpretar a presença de cabeçalhos como leitura completa.
- `backend/pdf_ocr.py`: GET `/estado-ocr` verifica Tesseract e idioma `por`;
  POST `/criar-pdf-ocr` recebe PDF multipart e seleção explícita `paginas`
  (números/intervalos físicos). Até oito páginas por operação, PDF até 60 MB,
  uma operação de cada vez, limite de 60 segundos por página/180 no conjunto.
  Renderização até 250 dpi/4000 píxeis; temporários eliminados em sucesso/erro.
  Sem cache de documentos nem envio para serviços externos. Tesseract instalado;
  modelo português oficial descarregado para `backend/.ocr/tessdata`, ignorado.
  Configuração e alternativas documentadas em `backend/OCR.md`.
- O resultado é uma cópia PDF pesquisável, com as mesmas páginas físicas,
  dimensões visuais, orientação e índice. As páginas selecionadas são imagens
  com texto OCR; as restantes são copiadas sem OCR. Não conserva a validade
  das assinaturas digitais, nem a interatividade das páginas renderizadas.
  O original fica intacto e continua necessário para autenticidade.
- `/ler-pdf` mantém os contratos anteriores e acrescenta `ocr` (ou null),
  com as páginas/idioma/hash de origem declarados nos metadados da cópia.
  Estes metadados não certificam conteúdo nem autenticidade. Passagens sucessivas
  conservam a indicação de páginas anteriores e podem acrescentar novas páginas.
- `OcrDocumento.jsx` permite criar/descarregar a cópia sem substituir a análise.
  Só «Carregar cópia e iniciar nova análise» a substitui, depois de concluir
  leitura/hash com sucesso, limpando extrações, cálculos e confirmações dos dois
  modos. Se falhar, conserva a análise atual. Mostra o PDF ativo e avisa para
  guardar a cópia: o JSON fica associado ao SHA-256 desta, não ao original.
  Mantêm-se os formatos/importações JSON anteriores, sem texto OCR injetado
  nem estado oculto que altere leituras posteriores do original.
- Pré-visualização passa de 30 para 60 MB, para aceitar o novo PDF.
  Avisos de páginas sem texto mostram contagem e lista expansível. O painel OCR
  fica recolhido por defeito em PDFs sem indícios de digitalização.
- Identificação reconhece a capa explícita de proposta orçamental e ano financeiro,
  sem usar datas de assinatura. Após OCR, sugere quadros municipais de capítulos
  de receita/despesa com ano explícito no cabeçalho, códigos de dois dígitos e
  Total Geral. Não infere páginas dos totais, nem herda anos de capas distantes.
  Não há números de página/valores privados codificados no identificador.
- Num teste real, a IA repetiu totais na lista de capítulos. A extração do
  Orçamento Inicial agora exclui apenas designações iniciadas por «Total» que
  constem como linha literal da fonte; comunica as exclusões em observações.
  Não altera montantes, não adivinha rótulos e mantém as verificações de soma,
  âmbito/ano e revisão humana. Outros casos de subtotal continuam a exigir revisão.
- Limites: o OCR pode trocar algarismos, sinais, separadores e ordem das colunas;
  uma soma coincidente não confirma os valores nem a completude. Não flexibilizar
  a conferência NCP26 para acomodar texto OCR incompatível. Há diferenças entre
  tabela e gráfico na página 16 do novo documento: não as corrigir nem conciliar
  silenciosamente; confirmar o âmbito e a versão no original antes de apresentar.
- Verificação local: OCR real das páginas 14/16/21; comparação visual antes/depois
  de 16/21; aplicação reconhece 2026 e sugere receitas 21/despesas 16. Ollama
  `qwen3:14b` real extraiu 11 capítulos de cada natureza; somas conferidas com
  os totais publicados. Não foi certificada uma apresentação completa deste PDF.
  PDFs anteriores de Quinta do Conde e Sousel continuam nos testes de regressão.
  Passaram 59 testes do backend, 14 testes JavaScript, lint, build e
  `git diff --check`. Interface verificada no Chrome local, incluindo leitura da
  cópia, indicação do PDF ativo e pré-visualização de origem na página 16.

Próximas etapas: reforçar extração/conferência em layouts municipais distintos,
resolver ambiguidades de totais/comparação no novo PDF com revisão explícita,
e desenhar suporte separado para balanços Excel, sem os confundir com execução.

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

Antes de alterações, verificar estado Git. Preservar trabalho não commitado. Não eliminar .venv, node_modules ou código sem necessidade. Não publicar a aplicação, instalar serviços pagos ou trocar fornecedor/modelo por iniciativa própria. Manter chaves e documentos de teste fora dos commits por defeito. Para commits, push e branches, aplica-se a autorização abaixo.

### Gestão Git autorizada pelo utilizador — 4 de novembro de 2026

O utilizador autorizou a gestão de commits, push e branches quando fizer sentido ao longo do desenvolvimento, sem precisar de pedir nova confirmação para cada etapa.

- Criar commits com alterações coerentes após concluir e verificar uma melhoria ou correção; fazer push regularmente para o repositório privado origin, preservando o histórico remoto.
- Usar branches separadas para funcionalidades maiores ou experimentais; escolher e mudar de branch conforme o trabalho, preservando sempre alterações pendentes. Manter a main com trabalho verificado.
- Antes de enviar, rever os ficheiros incluídos, verificar o .gitignore e possíveis credenciais, e executar as verificações adequadas à alteração. Para alterações apenas de documentação, a revisão do diff é suficiente.
- Consultar o remoto antes do push; não utilizar force push nem apagar ou reescrever histórico por iniciativa própria. Resolver divergências preservando o trabalho existente.
- Atualizar este contexto quando houver decisões ou funcionalidades relevantes e informar no final sobre commits, branch enviada e eventuais limitações.

Esta autorização aplica-se à gestão do repositório durante as sessões de desenvolvimento; não autoriza publicação pública, deployment ou envio de segredos/documentos privados. As etapas de mapas detalhados e identificação automática descritas mais abaixo foram consolidadas no commit e73a77b e enviadas para main. As notas sobre trabalho local nessas etapas descrevem o estado antes desse commit.

Este documento comunica contexto. A primeira tarefa no editor será de inspeção, sem alterações; implementar quando o utilizador der essa instrução.


## Implementação de 3 de novembro — primeira etapa de execução

- Git foi inicializado e a versão inicial enviada à branch main. Verificar sempre o estado atual antes de editar; esta etapa não cria commit nem push.
- backend/execucao.py acrescenta POST /extrair-execucao (multipart; parâmetro paginas separado por vírgulas) e POST /validar-execucao (JSON). Os contratos de Orçamento Inicial continuam inalterados.
- Extração de até oito páginas com texto; limite conjunto de 24 000 caracteres. Modelo local qwen3:14b, contexto de 16 384 tokens e timeout de 300 segundos. A chamada /testar-ia foi uniformizada para qwen3:14b.
- O resumo distingue oito montantes: receita prevista e cobrada sem saldo, saldo anterior, totais previstos e cobrados incluindo saldo, dotações, despesa paga e saldo de execução. Data e entidade têm fontes; cada montante tem página e excerto.
- A extração confere a presença textual das evidências, da entidade, da data e dos montantes. Isto não certifica a interpretação da coluna ou o âmbito; é obrigatória a revisão humana.
- A validação calcula duas relações de totais com saldo, a composição do saldo de execução e três taxas com numeradores e denominadores explícitos. Ausência não equivale a zero; saldo de execução negativo é permitido. Não verifica categorias nesta etapa.
- frontend/src/Execucao.jsx acrescenta o modo Execução orçamental, com páginas selecionáveis, revisão, fontes editáveis dos montantes e guardar/reabrir projeto. O estado dos dois modos é separado e é limpo ao carregar outro PDF.
- JSON de execução usa versão 4, modo execucao e SHA-256 do PDF. Tem importação própria; descarta verificações e exige recalcular. O modo Orçamento Inicial continua a guardar versão 3 e a ler versões 1–3.
- A pasta real de documentos é documentos-teste (com hífen), ignorada pelo Git.
- Na primeira etapa, categorias, gráficos e PowerPoint de execução ficaram pendentes. A segunda etapa abaixo acrescenta estas funcionalidades. O PowerPoint de Orçamento Inicial mantém o funcionamento de quatro/seis diapositivos.

Verificações desta etapa:

```bash
cd backend
.venv/bin/python -B -m unittest -v
cd ../frontend
node --test src/execucaoProjeto.test.js
npm run lint
npm run build
```

Os testes cobrem os valores de referência de Sousel, ausência versus zero, bases percentuais, formato monetário, fontes, extração multipágina com resposta simulada, JSON associado ao PDF e regressão do orçamento inicial/PowerPoint. O teste que lê o PDF privado é omitido se este não estiver disponível. Não guardar PDFs nos commits.

O acesso inicial ao Ollama foi bloqueado pelo sandbox (Operation not permitted), não por ausência do serviço. Com execução autorizada fora da restrição, foi confirmada a presença de qwen3:14b e foram realizadas chamadas reais. Falta rever no navegador a associação entre campos, colunas e excertos. Os valores de referência existem apenas nos testes e neste contexto, nunca no código de produção.


### Correções após teste real com Ollama

- A IA devolve por vezes ponto decimal (263012.30). Apenas na saída da IA, números sem separadores de milhares e com exatamente duas casas após um único ponto são adaptados para vírgula. A conversão é registada nas observações e o valor continua sujeito à conferência com a evidência. A revisão manual mantém as regras portuguesas existentes.
- A comparação de montantes preserva limites entre linhas/colunas; não remove espaços globalmente do excerto. Distingue sinais, números maiores e percentagens.
- A IA pode omitir colunas intermédias ao citar uma linha. Só se recupera o trecho original quando há um único rótulo literal seguido do montante literal na mesma página, separados por até 200 caracteres exclusivamente numéricos/símbolos. Não se atravessam outros rótulos. O excerto substituto vem diretamente do PDF e a recuperação fica registada. Depois aplica-se a conferência normal de valor e fonte. Isto não certifica a escolha da coluna: continua necessária revisão humana.
- Erros de evidência indicam agora o campo e a página.

Teste real concluído com qwen3:14b local após estas correções: entidade Freguesia de Sousel, data 2026-08-31, os oito montantes e as páginas de origem coincidiram com a referência. As três relações de totais/saldo tiveram diferença zero; taxas calculadas 55,08%, 67,49% e 41,06%. Isto confirma esta execução do resumo; não substitui revisão humana nem garante todas as respostas futuras do modelo. A suite do backend passou 15 testes.


## Segunda etapa — capítulos, gráficos e PowerPoint de execução

Implementada em 3 de novembro de 2026, mantendo o trabalho local ainda sem commit. Não houve commit nem push nesta etapa.

- backend/execucao_categorias.py: POST /extrair-capitulos-execucao (ficheiro multipart; tipo receitas/despesas; paginas separadas por vírgulas; data_esperada obrigatória), POST /validar-capitulos-execucao (resumo + grupo em JSON).
- Os capítulos têm código, designação original, previsto e executado (cobrado/pago), página e excerto com ambas as colunas. Entidade e data são conferidas com o resumo. As fontes são verificadas no texto original do PDF, reutilizando as proteções do resumo.
- Nos mapas com códigos de capítulo de dez algarismos, a aplicação identifica os códigos existentes e exige ao qwen3:14b uma entrada por código. Os montantes e designações continuam a ser extraídos pela IA, sem valores de Sousel fixos no código de produção. A completude é também conferida antes da exportação, incluindo capítulos zero. Noutros formatos de código mantém-se a extração genérica com conferência das somas e revisão humana.
- O texto do gráfico repetido é retirado da entrada da IA quando há um cabeçalho Código/Descrição único. A fonte de verificação continua a ser a página completa. As páginas são selecionáveis; 2 para receitas e 4 para despesas são sugestões específicas de Sousel.
- Linhas artificiais da IA inteiramente preenchidas com a palavra null e código zero são descartadas com aviso. Um valor ausente num capítulo real mantém-se ausente e bloqueia a validação; não passa a zero. A linha de saldo anterior fica excluída do grupo de receitas e continua separada no resumo.
- A IA pode omitir a fonte da entidade/data apesar de devolver esses campos corretamente. A aplicação só recupera uma fonte diretamente da página se existir uma linha literal correspondente; nunca inventa a data ou a entidade.
- Validação das duas somas de cada grupo com Decimal, recusa duplicados por código/designação, capítulos de outro período/entidade e saldo anterior nas receitas do período. Somar corretamente continua a não certificar a coluna escolhida.
- frontend/src/CategoriasExecucao.jsx e GraficoExecucao.jsx: revisão, adicionar/remover capítulos, fontes editáveis e comparação previsto/executado com escala comum desde zero. Edições invalidam as verificações dependentes e a confirmação de revisão; mudar entidade ou data limpa os capítulos extraídos para o contexto anterior.
- JSON de execução passa a versão 5, incluindo categorias e códigos da tabela. Continua a ler versão 4 sem capítulos e descarta verificações antigas nas duas versões. O modo Orçamento Inicial mantém os seus contratos e JSON versões 1–3.
- backend/execucao_powerpoint.py: POST /gerar-powerpoint-execucao gera seis diapositivos editáveis: identificação/período; visão geral; receitas; despesas; composição do saldo; fontes/limites. Pode incluir só os totais ou ambos os grupos de capítulos. Se existirem capítulos, as quatro somas têm de coincidir. O servidor recalcula sempre as verificações; a revisão humana tem confirmação explícita na interface.
- Mantida a biblioteca python-pptx da aplicação existente. Gráficos e tabelas são nativos/editáveis; fontes e excertos completos ficam nas notas. Quando há mais de seis capítulos, os cinco de maior valor executado são apresentados separadamente e os restantes agregados; os capítulos completos e a composição do agregado ficam nas notas.

Verificações concluídas nesta etapa:

- 26 testes do backend e seis testes JavaScript, lint e build do frontend.
- Teste real com Ollama local: oito capítulos de receitas e cinco de despesas; previsto 263 012,30; cobrado 144 862,48; dotações 363 383,35; pago 149 218,17. As quatro somas coincidiram com o resumo, com diferença zero.
- PowerPoint temporário aberto e inspecionado no Microsoft PowerPoint: tabelas de receitas/despesas, gráficos e fontes legíveis. Verificação estrutural de seis diapositivos, dois gráficos editáveis, duas tabelas e notas completas. Também foi gerado um PPTX com os capítulos reais do Ollama.
- No navegador local foi testada a importação do JSON com capítulos reais, recálculo de totais e das quatro somas, gráficos, exportação bloqueada antes da revisão, disponibilização após confirmação e invalidação automática após uma edição de um cêntimo (valor de teste restaurado).
- Regressão automática do modo Orçamento Inicial, incluindo geração de quatro/seis diapositivos e bloqueio de categorias cuja soma não coincide.

Para experimentar: reiniciar o backend, carregar Sousel e o projeto JSON guardado ou voltar a extrair o resumo; escolher Execução orçamental; extrair receitas na página 2 e despesas na 4; rever, verificar ambas as somas, confirmar a revisão e descarregar o PowerPoint. As chamadas ao modelo local podem demorar alguns minutos.

Próximas melhorias: conferir sistematicamente o resumo com os mapas detalhados (receitas 10–13, despesas 15–19); generalizar deteção de páginas/tabelas e suportar PDFs sem texto com OCR. Estas melhorias não foram implementadas nesta etapa.


### Ajuste da confirmação de revisão — 4 de novembro

A caixa «Confirmei no PDF…» passou a registar a revisão humana independentemente do estado dos cálculos; só fica desativada enquanto há uma operação em curso. Assinalá-la não desbloqueia por si só a exportação: o resumo e as duas somas de ambos os grupos presentes continuam a ter de coincidir, com recálculo no servidor.

A secção Apresentação de execução mostra agora as pendências exatas e um botão «Verificar tudo para exportar», que verifica o resumo e os grupos já extraídos sem voltar a chamar a IA. Os resultados parciais são preservados se um grupo falhar; erros aparecem também junto da confirmação. As verificações, por não alterarem os valores, não apagam a confirmação humana. Edições, extrações e importações continuam a invalidá-la.

Verificações deste ajuste: sete testes JavaScript, lint, build e git diff --check passaram. Não houve alterações ao backend, commit ou push.


## Estilo visual e animações PowerPoint — 4 de novembro

O utilizador pediu um estilo inspirado no NotebookLM e escolheu «Mais visual: cores variadas e elementos gráficos».

- backend/powerpoint_estilo.py aplica um tema partilhado aos modos Orçamento Inicial e Execução: capa escura com destaque amarelo, fundo claro nas restantes páginas, hierarquia tipográfica e cores variadas, tabelas com cabeçalho escuro e linhas alternadas, gráficos com escala preservada e grelha suave.
- Os indicadores de execução usam cores por função: azul para receita, coral para despesa e roxo para saldo. O saldo é apresentado como um esquema visual de soma/subtração; nenhuma relação contabilística foi alterada. Mantêm-se tabelas/gráficos editáveis e fontes/excertos nas notas.
- Acrescentado animacoes: bool = True aos pedidos dos dois geradores, de forma compatível com os pedidos existentes. A interface oferece «Animações suaves no PowerPoint», ativado por defeito. É uma opção de exportação, não um campo financeiro nem uma verificação.
- Animações nativas PresentationML: Desvanecer/Aparecer com início automático «Com o Anterior», entradas escalonadas curtas e transição suave entre slides. O avanço para o diapositivo seguinte permanece manual. Não são animados montantes/percentagens como contadores: aparecem os valores finais exatos. Tabelas e gráficos entram como conjuntos.
- Desligar a opção retira animações e transições, mantendo o conteúdo e o tema visual. Não existem macros, áudio, vídeos ou dependências novas.
- A implementação mantém python-pptx da aplicação. A hierarquia XML dos efeitos foi comparada com uma amostra criada e guardada no Microsoft PowerPoint; o ficheiro gerado foi aberto sem reparação e os efeitos de texto, tabela e gráfico foram reconhecidos no painel como «Desvanecer/Aparecer — Com o Anterior». A reprodução dos efeitos foi testada no PowerPoint.
- Verificações: 28 testes do backend, sete testes JavaScript, lint, build e git diff --check passaram. Testes adicionais conferem alvos existentes, IDs de tempo únicos, ausência de avanço automático e preservação de textos/notas/dados dos gráficos ao desligar animações.

Para ver o novo resultado, gerar/descarregar um novo PowerPoint. Os ficheiros descarregados anteriormente mantêm o estilo antigo. As animações são visíveis em Apresentação de Diapositivos ou na pré-visualização do painel Animações; em edição os elementos são apresentados completos.

Não houve commit nem push nesta alteração.


## Conferência dos mapas detalhados NCP26 — 4 de novembro de 2026

O estado inicial desta etapa era limpo na branch main, após o commit e push eea0e00 (execução orçamental e apresentações visuais). As alterações desta etapa permanecem locais, sem novo commit ou push.

- backend/execucao_mapas.py acrescenta POST /conferir-mapas-execucao: recebe o PDF e o resumo revisto em multipart, com paginas_receitas e paginas_despesas selecionáveis. Confere também as fontes do resumo com o PDF. É uma leitura estruturada complementar à IA; mantém-se qwen3:14b na extração do resumo e dos capítulos.
- O leitor reconhece o cabeçalho NCP26 de 13 colunas observado em Sousel. Confere entidade, ano, data final, eventual data inicial, âmbito de toda a classificação e ordem das colunas em cada página. Recusa layouts diferentes, períodos incompatíveis, Total ambíguo ou linha de saldo anterior ausente. Não soma simultaneamente capítulos e sub-rubricas; utiliza o Total publicado e a rubrica 1600000000 do saldo anterior.
- Compara os oito campos do resumo com os mapas, incluindo a retirada do saldo anterior das receitas previstas e cobradas. Confere separadamente o saldo apresentado nas cobranças e a relação períodos anteriores + corrente = total líquido. Usa Decimal e preserva páginas, cabeçalhos, linhas originais e fórmulas.
- Distingue a taxa publicada na coluna Período corrente de duas taxas calculadas: executado corrente / previsão ou dotação corrigida; executado total / a mesma base. Se nenhuma reproduzir a taxa publicada, mostra observação para revisão de eventuais ajustamentos; não inventa uma regra contabilística nem trata esse aviso como divergência dos montantes.
- Resultado real de Sousel: nove comparações monetárias e duas relações internas coincidentes. Receita: 67,49% em ambas as bases. Despesa: 981,18 € relativos a períodos anteriores + 148 236,99 € do período corrente = 149 218,17 € de total pago. A taxa publicada 40,79% coincide com o pagamento corrente / 363 383,35 €; 41,06% usa o total pago / a mesma dotação. Fonte dos totais: páginas físicas 13 (receita) e 19 (despesa). As datas iniciais estão por preencher; a aplicação não assume 1 de janeiro. A data final é 31/08/2026, distinta da impressão em setembro.
- frontend/src/MapasExecucao.jsx apresenta seleção de páginas (sugestões específicas de Sousel: 10–13 e 15–19), comparação dos montantes, componentes anteriores/corrente/total, taxas com bases e fontes consultáveis. Conferência opcional: mantém-se a exportação do resumo e capítulos sem mapas. Depois de pedida, erros ou edições exigem repetir a conferência ou retirá-la explicitamente; não se utiliza um resultado antigo para exportar.
- A conferência fica associada ao SHA-256 do PDF e à assinatura dos campos revistos do resumo. Editar o resumo ou a seleção dos mapas invalida o resultado. Na exportação, o servidor reinterpreta os cabeçalhos e linhas enviados, recalcula os montantes e exige coincidência, em vez de aceitar um booleano de validação do browser. Isto não constitui assinatura autenticada nem certificação contabilística das fontes.
- O PowerPoint mantém seis diapositivos, o estilo e as animações existentes. O último diapositivo identifica a inclusão ou ausência de conferência adicional; notas incluem páginas, cabeçalhos, excertos, fórmulas e as diferentes bases percentuais. O indicador da despesa identifica agora «total líquido», evitando confundi-lo com a coluna do período corrente.
- JSON de execução passa a versão 6, guardando seleção, pedido de conferência e resultados para consulta. Ao reabrir, conserva o resumo/capítulos e a seleção, mas descarta verificações e exige reler os mapas no PDF. Continua a ler versões 4 e 5; Orçamento Inicial mantém versões 1–3 e o funcionamento anterior.

Verificação: 34 testes do backend (incluindo leitura do PDF privado e geração pelo endpoint de PowerPoint), nove testes JavaScript, lint, build e git diff --check. No navegador local, testados importação de versão 5 com capítulos reais, conferência do PDF de Sousel, verificação conjunta e disponibilização da exportação após confirmação. Uma edição de um cêntimo invalidou os mapas, os cálculos e a confirmação, bloqueando a exportação; o valor original foi restaurado. Inspecionada a apresentação das taxas e fontes na interface.

Para experimentar: carregar o PDF de Sousel, escolher Execução orçamental, extrair ou reabrir o resumo, e usar «Conferir mapas no PDF». «Verificar tudo para exportar» repete também a leitura dos mapas se esta conferência tiver sido pedida. PDFs digitalizados, deteção automática de páginas e outros layouts continuam por implementar; esta etapa não audita cada sub-rubrica detalhada.


## Identificação local e sugestões de páginas — 4 de novembro de 2026

Continuação sobre as alterações locais da conferência NCP26, preservadas sem commit ou push.

- backend/identificacao.py acrescenta identificação por títulos e cabeçalhos do texto extraído. POST /ler-pdf mantém os campos anteriores e acrescenta identificacao: tipos sugeridos, entidades e referências com fonte literal, secções candidatas com páginas físicas/evidências e lista de páginas sem texto. Sem chamadas à IA, serviços externos ou novas dependências.
- Reconhece as análises de Orçamento Inicial (totais, receita e despesa) e separa o resumo de execução, capítulos e mapas detalhados NCP26. Não interpreta montantes nem substitui os validadores existentes. Não contém números de páginas ou montantes dos documentos de referência.
- Para execução, agrupa páginas consecutivas pelo mesmo âmbito: entidade/data e, nos mapas, datas inicial/final e classificação. O Total publicado marca o fim de uma sequência de mapa. Sugestões de resumo exigem as três partes reconhecidas (receitas, despesas e saldo); casos incompletos conservam seleção manual. Mapas parciais podem ser sugeridos por título; a conferência NCP26 continua a exigir Total, saldo e cabeçalhos válidos.
- As referências temporais provêm de cabeçalhos específicos. Não se usam datas de impressão, citações legais ou datas do plano plurianual como data de execução. O ano de uma tabela de orçamento sem ano explícito só é associado ao separador imediatamente anterior, do mesmo tipo (receita/despesa), com evidência dessa página.
- frontend/src/IdentificacaoDocumento.jsx mostra tipo, entidade, referências e fontes; avisa quando há várias entidades/referências ou quando o modo selecionado difere do sugerido. O seletor do modo foi colocado antes da preparação, próximo da identificação. Não se muda o modo automaticamente.
- «Páginas sugeridas» apresenta opções por secção e «Usar páginas…». A ação preenche apenas a configuração da próxima operação, mantendo as extrações e montantes revistos. Não inicia extração nem substitui resultados. No orçamento, aplicar a sugestão dos totais preenche também o ano explícito identificado. A seleção dos mapas reutiliza a invalidação da conferência existente. Mantêm-se seleção manual e importações JSON anteriores, sem alteração de formato.
- Sem sugestão reconhecida, a interface indica a necessidade de seleção manual. A identificação é limitada às estruturas reconhecidas em texto extraível; não é um classificador universal nem prova de completude. OCR continua pendente, com aviso para páginas sem texto.

Verificações: 40 testes do backend, incluindo ambos os PDFs reais através de /ler-pdf, páginas deslocadas, separação de períodos/entidades/âmbito, mapas consecutivos, fontes literais, ausência de texto e exclusão de datas de impressão/legais; 11 testes JavaScript; lint, build e git diff --check. No navegador local foram carregados os dois PDFs, revistas as identificações e opções e aplicado o preenchimento dos campos, sem iniciar a extração. Inspecionada a legibilidade das sugestões. O modelo local continua qwen3:14b; os seus prompts e contratos de extração não foram alterados nesta etapa.

Para experimentar: voltar a carregar o PDF com «Ler PDF» para obter a identificação atualizada; selecionar o modo, consultar os títulos/cabeçalhos das sugestões e usar as páginas pretendidas antes de extrair/preparar. Documentos ou layouts diferentes podem exigir seleção manual. Próximas melhorias possíveis: ampliar os formatos reconhecidos, pré-visualização da página de origem e OCR local.


## Pré-visualização local das páginas de origem — 4 de novembro de 2026

Branch de trabalho: feat/previsualizacao-pdf, criada a partir de main sem alterações pendentes. Esta etapa usa a autorização de gestão Git registada acima, com integração em main após as verificações.

- backend/pdf_visualizacao.py acrescenta POST /previsualizar-pagina (ficheiro multipart e página física em query). Renderiza apenas a página pedida com PyMuPDF, em PNG, sem guardar ou alterar o PDF e sem chamadas à IA ou serviços externos. A renderização decorre numa thread para não bloquear a execução assíncrona do servidor.
- Confere extensão, PDF válido, proteção por palavra-passe, página existente e limite de 30 MB para esta pré-visualização. Limita a imagem a cerca de 2800 píxeis no maior lado, preservando proporção, orientação e cores. Inclui Cache-Control: no-store e a página no cabeçalho da resposta. As funções de leitura/extração anteriores não mudaram os seus limites nem contratos.
- frontend/src/VisualizadorPdf.jsx apresenta uma janela modal com imagem, página física, navegação, ampliação de 100–300% e referência/excerto em revisão ao lado. Navegar não altera a página da fonte: mostra aviso e oferece regresso à fonte selecionada. Ampliação atua só na imagem já recebida. Não há marcação automática de montantes na imagem nem seleção de texto.
- Os botões «Ver página … no PDF» estão na seleção geral de páginas, sugestões e evidências de identificação, totais/categorias do Orçamento Inicial, entidade/data/montantes/capítulos de execução e fontes/taxas dos mapas detalhados. Contexto partilhado liga os botões ao PDF carregado, sem alterar os dados financeiros. Páginas de origem inválidas não abrem a visualização.
- Ao mudar de página ou fechar a janela, são cancelados pedidos pendentes e libertados os URLs temporários da imagem. Respostas antigas não são usadas depois do cancelamento. Mostra erros e permite tentar novamente. A janela fecha por botão ou Escape, mantém o foco dentro da modal e devolve-o ao botão de origem; a apresentação adapta-se a ecrãs estreitos.
- Abrir/fechar/navegar na pré-visualização não invalida valores/cálculos nem assinala a confirmação humana. Trocar de PDF limpa a janela. JSON, geração PowerPoint, modelos de dados financeiros e qwen3:14b permanecem inalterados. Não há dependências novas.

Verificação: 45 testes do backend, incluindo identificação por cores de páginas físicas diferentes, páginas fora do intervalo, PDF vazio/inválido/protegido, tamanho máximo, página sem texto, rotação e ambos os PDFs privados (páginas em retrato e paisagem). Mantidos 11 testes JavaScript; lint, build e git diff --check. No navegador local, revista a página inicial, o mapa de despesa na página 19 e a fonte do montante de despesa paga na página 4; testados navegação, ampliação a 200%, aviso de página diferente, Escape e regresso do foco. Após fechar, a confirmação humana continuou desmarcada e a exportação bloqueada no projeto importado por rever.

Para experimentar: carregar o PDF e usar «Ver página … no PDF» junto de uma sugestão ou fonte. A imagem tem resolução limitada e não permite copiar texto; para detalhe adicional permanece disponível o leitor habitual do PDF original. A pré-visualização permite consultar páginas digitalizadas, mas não acrescenta OCR nem as torna extraíveis automaticamente.


## Design segundo a apresentação fornecida — 4 de novembro de 2026

O utilizador acrescentou documentos-teste/Finanças_da_Freguesia_de_Sousel.pdf e pediu o mesmo design nas apresentações geradas. A referência foi localizada e os 13 diapositivos foram inspecionados. É um PDF de imagens, com proporção 1376 × 768, sem fontes ou objetos editáveis identificáveis. Branch de trabalho: feat/design-referencia-sousel.

- O gerador mantém python-pptx e os contratos da aplicação, com o novo tema aplicado aos dois modos. Não foi introduzido um serviço externo, outro modelo ou uma dependência de geração. qwen3:14b, validações e importação/exportação JSON permanecem inalterados.
- backend/powerpoint_estilo.py passa a usar fundo creme, tipografia Arial (aproximação visual, porque o PDF não identifica a fonte), paleta turquesa/coral/laranja/azul-escuro e cartões brancos com sombra. A capa reproduz as margens gráficas e o painel branco central da referência, com título e dados nativos sobrepostos. A proporção dos diapositivos passa a 43:24, igual à referência.
- backend/assets/tema_sousel contém apenas recortes decorativos sem texto das margens da capa e das bordas dos cartões. São reutilizados em partes para adaptar painéis a conteúdos diferentes, sem deformar os cantos. Não contêm valores, narrativas financeiras nem a marca do serviço da referência. O PDF original permanece privado e ignorado pelo Git; a aplicação funciona sem ele depois de obter os elementos incluídos no código.
- A execução mantém seis diapositivos e a distinção de receita, despesa, saldo anterior e fontes. A visão geral usa três cartões. Receitas e despesas usam barras de execução editáveis e, quando presentes, tabelas de capítulos mais largas. A barra representa o executado e a diferença positiva para o previsto, com valores e percentagens exatos identificados separadamente. Base zero é explicitada como taxa não calculável; execução superior ao previsto tem aviso próprio.
- A composição do saldo usa um diagrama financeiro editável em degraus, com ligações entre componentes e valores completos. A escala inclui zero e saldos negativos; não substitui um saldo negativo por zero. Mantêm-se as fontes e cálculos nas notas. Não foram copiadas as conclusões sobre saúde financeira ou qualidade de gestão da referência.
- Orçamento Inicial mantém quatro diapositivos sem categorias e seis com ambas as categorias. Usa a mesma capa, cartões de totais, gráficos nativos e tabelas. Nenhuma página adicional é criada apenas para reproduzir a contagem de 13 da referência: o pedido foi de design e o conteúdo continua limitado aos dados suportados pelo gerador.
- Textos, valores, tabelas, gráficos e diagrama do saldo são editáveis; só a decoração é rasterizada. As animações suaves opcionais mantêm-se, sem avanço automático dos diapositivos. Os textos da interface identificam o novo design.

Verificações: 48 testes do backend e 11 testes JavaScript, lint, build e git diff --check. Os testes novos verificam proporção, paleta, fontes, limites do canvas, valores das barras e casos de base zero, execução superior ao previsto e saldo negativo; os testes existentes continuam a conferir fontes/notas, validações e integridade das animações. Foram geradas amostras privadas e abertas no Microsoft PowerPoint sem pedido de reparação. Foi usada exportação PDF local para impressão, sem o serviço online, para inspecionar todos os diapositivos de execução com capítulos, Orçamento Inicial com capítulos e a variante de execução só com totais, comparando com a referência. Os exemplos temporários de teste não são apresentações finais para utilização pública.

Para ver o novo resultado, gerar/descarregar um PowerPoint novo na aplicação. Os ficheiros descarregados antes desta alteração não mudam. Limite: o PDF de referência não permite recuperar a fonte ou a estrutura nativa exata; o design foi reconstruído para preservar edição e as verificações financeiras do projeto.


## Modelo local configurável e comparação de modelos — 9 de dezembro de 2026

O projeto ficou separado em duas pastas: ContasClaras-local (só IA local, esta versão) e ContasClaras-local-nuvem (Claude Sonnet 5.5 + Ollama, branch feat/ia-claude). O utilizador escolheu continuar com a versão local e testar um modelo maior, o Qwen3.8-27B, recomendado para substituir o qwen3:14b. Branch: feat/modelo-local-configuravel.

- backend/ia_local.py: o modelo do Ollama e o tempo de espera passam a vir de `CONTASCLARAS_OLLAMA_MODELO` e `CONTASCLARAS_OLLAMA_TEMPO` (variável de ambiente ou backend/.env), lidos em cada pedido. Sem configuração, tudo fica como antes (qwen3:14b e os mesmos tempos limite). As seis chamadas ao Ollama (main.py, execucao.py, execucao_categorias.py) e as mensagens de erro usam esta configuração; a interface deixa de nomear o modelo.
- backend/avaliar_modelo_local.py: compara modelos nas extrações do percurso manual (resumo e capítulos da execução; totais e capítulos do orçamento) com os documentos de teste, usando como valores certos a leitura por regras. Mostra valores certos, respostas recusadas pelas conferências, tempo por pedido e parte do modelo na placa gráfica (api/ps do Ollama). Por omissão usa um documento por entidade.
- Fora do Git, na pasta acima: testar-modelo-local.cmd descarrega o qwen3.8:27b e corre a comparação com o qwen3:14b.

Verificação: testes do backend (incluindo test_ia_local.py) e do frontend, lint e build. A comparação foi testada com um Ollama simulado (modelo com respostas certas: 91/91; modelo com valores trocados: recusado pelas conferências). Limite: o desempenho real do qwen3.8:27b depende da placa gráfica do computador e só se mede ao correr o teste.


## Percurso único: qualquer documento lido pela IA local — 10 de dezembro de 2026

Pedido do utilizador: todos os documentos de autarquias (relatórios financeiros, orçamentos iniciais, execução orçamental, balanços, etc.), conhecidos ou não, são enviados à IA local, que identifica o tipo e extrai os valores relevantes desse tipo com página e excerto; a pessoa confirma; é gerada uma apresentação simples com breve análise. A extração e a análise devem respeitar as regras e leis em vigor em Portugal na data de submissão. Decisões: o conhecimento legal vem de uma base de regras local mantida pela equipa (a IA local não conhece a lei atual); o percurso anterior fica disponível até o novo provar com documentos reais. Branch: feat/ia-local-generica.

- backend/regras/*.json e regras_base.py: uma ficha por tipo (execução orçamental/situação financeira, orçamento inicial, balanço e genérico), com enquadramento legal e datas de vigência (Lei 75/2013, Lei 73/2013 art. 40.º, Lei 42/2026 até 31/12/2026, DL 192/2015 NCP 1 e 26, Portaria 218/2016, POCAL 3.3), valores a extrair, contas, indicadores e orientações da análise. Só entram as disposições em vigor na data de submissão.
- backend/documento_ia.py: leitura (PDF com OCR; Excel célula a célula, com escolha da entidade quando há uma linha por entidade), identificação e extração pela IA local, conferência de cada valor (excerto na página e valor no excerto), contas e indicadores por formulas.py (Decimal, sem a IA), revisão (corrigir, acrescentar, retirar; tudo reconferido), análise escrita com cada número comparado com os valores confirmados. Respostas em cache por documento, modelo e regras.
- backend/apresentacao_ia.py: capa, valores principais, indicadores, listas com gráfico, análise, contas conferidas e fontes, regras e limites, no estilo escolhido.
- backend/documento_ia_rotas.py: /documento-ia/ler (progresso em NDJSON), /rever, /analise, /apresentacao.
- frontend DocumentoIA.jsx e documentoIaProjeto.js: progresso, escolha da entidade, revisão dos valores com fonte, contas, análise editável, estilo e exportação. App.jsx usa este percurso por omissão; caixa «Usar o percurso anterior».
- avaliar_modelo_local.py passou a comparar modelos no percurso único contra uma leitura ideal tirada das regras; ia_local_simulada.py simula o Ollama nos testes.

Verificação: testes do backend (incluindo test_documento_ia.py: execução, orçamento, Excel com 308 entidades, valor inventado recusado e corrigido, análise com número não conferido, apresentação, Ollama fechado, tipo sem ficha) e do frontend, lint e build; percurso completo no browser com o Ollama simulado (PDF e Excel). Limite: a qualidade real depende do modelo local e só se mede com testar-modelo-local.cmd no computador do utilizador.

## Primeiro teste com o modelo real e correções — 10 de dezembro de 2026

Resultado do testar-modelo-local.cmd (qwen3:14b, contexto 16384, 84% na placa): tipo certo nos 5 documentos, mas nos PDF nenhum valor principal conferido (13 a 80 valores recusados por documento) e 5 a 23 minutos por documento; no Excel 3/8 principais e 4/4 contas. O qwen3.8:27b ficou a 50% na placa: erro do Ollama nos 4 PDF e 8 valores recusados no Excel. A cache temporária da avaliação foi apagada, por isso as respostas do modelo não ficaram guardadas; causas prováveis, pelo número de valores e pelo tempo: resposta sem limite (até 80 valores com excertos até 600 caracteres, a encher o contexto) e conferência que exigia o excerto copiado à letra.

- ancoragem.py: a conferência deixou de exigir o excerto copiado pela IA. O código procura o número no documento (aceita 1.234,56, 1 234,56 e 1234.56; colunas coladas pela leitura do PDF), escolhe a ocorrência que melhor corresponde à designação e aos números vizinhos (a página indicada só desempata) e retira do documento o excerto mostrado; no Excel junta os cabeçalhos da coluna e a entidade. Página diferente da indicada e valores repetidos sem designação ficam com aviso; zero e números pequenos sem designação são recusados.
- documento_ia.py: resposta da extração com um campo fixo por valor e por lista da ficha (máximo 20 linhas por lista, excertos até 200 caracteres); limites de resposta (1024, 4096 e 1536 tokens); orçamento de texto com 2,5 caracteres por token; páginas com mais números quando a IA não indica páginas com quadros; aviso quando o pedido ocupa o contexto quase todo.
- ia_local.py: o erro do Ollama passa a mostrar a mensagem do Ollama; resposta cortada pelo limite dá mensagem própria.
- avaliar_modelo_local.py: guarda em backend/avaliacao-respostas, por modelo e documento, os pedidos (tokens, tempo), as respostas do modelo, os valores e os recusados.
- Retiradas da apresentação as frases sobre a IA (diapositivo de fontes e notas das contas), como decidido antes.
- PC do utilizador: RTX 5070 (12 GB). O qwen3.8:27b não cabe (50% na placa); o qwen3:14b a 16384 tokens ficou a 84%. Recomendado: cache do contexto em 8 bits no Ollama (configurar-ollama.cmd, fora do repositório) ou contexto 12288. O índice da identificação e o texto da extração passam a depender do contexto configurado, para os pedidos caberem sempre.

## Segundo teste com o modelo real — 11 de dezembro de 2026

Com a cache do contexto em 8 bits (configurar-ollama.cmd) o qwen3:14b ficou 100% na placa e o tempo baixou de 643 s para 20 a 72 s por documento (o primeiro inclui o carregamento do modelo). Excel perfeito (8/8 valores, 4/4 contas); nos PDF, tipo certo mas valores errados (6/21 principais, 10/56 capítulos, 0/12 contas). O detalhe guardado mostrou a causa: todos os pedidos de extração dos PDF ficaram em 8194 tokens. Os pedidos tinham mais de 16384 tokens (o qwen lê os algarismos um a um) e o Ollama 0.40.21, sem avisar, guardou só metade do contexto (o fim do pedido). O corte levou as instruções e as regras, e o modelo leu os quadros sem saber o que procurar.

- Resposta da extração em 3072 tokens (listas até 17 linhas, excertos da IA até 120 caracteres); contexto mínimo 12288.
- ia_local.py marca o pedido que chegou ao limite (cortado) e não o guarda em cache; a identificação e a extração repetem com metade do texto e, se ainda assim não couber, a leitura termina com erro.
- PDF com camada de texto: os quadros vão para a IA em tabela, com o cabeçalho de cada coluna (PyMuPDF find_tables); fora dos quadros só seguem as linhas com letras (saem os eixos dos gráficos). A conferência continua sobre o texto lido.
- Numa lista, a mesma linha do documento só conta uma vez (alerta «Linhas repetidas»).
- Fichas de execução orçamental e orçamento inicial: descrições mais precisas (total sem saldo, coluna das dotações e da despesa paga, só linhas de capítulo nas listas).

## Terceiro teste: todos os valores certos — 11 de dezembro de 2026

qwen3:14b, 100% na placa: 5/5 tipos, 29/29 valores principais, 56/56 capítulos, 16/16 contas, nenhum valor recusado; 94 a 148 s por documento nos PDF e 19 s no Excel. Os primeiros pedidos de extração tinham 13 300 a 14 900 tokens (pedido + resposta acima do contexto) e repetiram com metade do texto; comparadas as duas respostas, a maior acertou os valores principais mas perdeu capítulos (9 a 12 de 14), a menor (7 500 a 8 000 tokens) acertou tudo.

- A regra «contexto − 2 × resposta» deduzida no segundo teste estava errada (coincidiu com metade do contexto). Regra correta: o pedido mais a resposta têm de caber no contexto; se o pedido não couber, o Ollama guarda só metade. ia_local.py marca como cortado o pedido em que pedido + resposta excedem o contexto ou que ficou em metade do contexto.
- Texto do documento na extração limitado a 10 000 caracteres (cerca de 1,4 caracteres por token nos quadros), o tamanho que acertou tudo; evita a segunda tentativa e baixa o tempo.
- Alerta de páginas não enviadas reescrito: sugere acrescentar na revisão o valor em falta.

## Primeiro uso na aplicação: saldo anterior errado — 11 de dezembro de 2026

Com o «RF 2024 31032024» (Samora Correia, março de 2024) a conta do saldo não coincidiu: calculado 137 448,96, apresentado 777 408,06. A IA tirou o saldo da gerência anterior da rubrica 16 do quadro da receita, que está a zero, em vez do quadro «Execução Orçamental» (Saldo Ano Anterior (1) = 639 959,10). Também preencheu valores facultativos com linhas erradas: receita corrente cobrada = Transferências correntes (334 904,34) e despesa corrente paga = total da despesa (224 920,18).

- Ficha da execução orçamental: o saldo anterior vem do quadro do resultado; a rubrica 16 só serve se tiver valor.
- Campo `designacao` nas fichas: palavras que têm de constar da linha do valor no documento (receita/despesa corrente e de capital). Um valor facultativo sem elas não é usado (alerta «Valores não usados»); um obrigatório fica por corrigir.
- testar-modelo-local.cmd passa a usar os 10 documentos de teste (inclui o de março de 2024).
- Segunda leitura do mesmo relatório (já com as regras novas): o qwen3:14b voltou a tirar o saldo da rubrica 16 (0,00), apesar da ficha; e a receita corrente passou na designação porque a frase dizia «receitas correntes» antes de «Transferências correntes … 334 904,34». Correções:
  - A designação conta só nas últimas 8 palavras antes do número.
  - Reconciliação (documento_ia.reconciliar): numa conta das regras que não coincide, para cada valor com designação calcula-se o número que a faria coincidir e procura-se no documento numa linha com essa designação; havendo várias hipóteses, prefere-se a da página com mais valores da mesma conta e a que substitui um zero; empate, não se corrige. O valor trocado fica com aviso e alerta «Valores corrigidos pela aplicação». Com a resposta real do modelo, o saldo passou a 639 959,10 (Saldo Ano Anterior (1), página 5), as 3 contas coincidem e a receita e a despesa correntes erradas deixaram de ser usadas.

## Análise mais útil para público e autarquias — 11 de dezembro de 2026

Pedido: a aplicação faz o pretendido, mas a análise era superficial (repetia os números) e extraía poucos valores. O utilizador escolheu as quatro melhorias (indicadores calculados, mais valores, comparação com relatórios anteriores, modelo a pensar) e pediu informação relevante para o público e para as autarquias.

- leituras.py: códigos do classificador económico (DL 26/2002) nas linhas, somas por tipo (agregados), tempo decorrido do ano, leitura dos indicadores por faixas.
- Ficha da execução orçamental: listas com duas colunas (previsto/cobrado, dotações/pago); secção complementar (demonstração do desempenho orçamental com a coluna n-1, total da execução da despesa NCP 26 com compromissos e obrigações por pagar, total de disponibilidades de tesouraria), escolhida por frases (`@ultima` para o total de um quadro com várias páginas); 15 indicadores com explicação e leitura (execução face ao tempo decorrido, saldo do período, transferências, receitas próprias, receita − despesa corrente, investimento, pessoal, variação homóloga, dotações comprometidas). Ficha do orçamento inicial: somas por tipo e indicadores de estrutura.
- Quadros enviados à IA sem colunas vazias ou só com zeros.
- historico.py: leituras confirmadas guardadas ao gerar a apresentação (backend/historico, fora do Git) e comparadas com o relatório anterior e o homólogo.
- Análise: para cidadãos e eleitos locais, até 6 pontos, com as leituras e o significado dos termos; modo de raciocínio do qwen3 (CONTASCLARAS_OLLAMA_PENSAR, por omissão ligado; se falhar, repete sem).
- Apresentação: «Leitura em números», tabela de indicadores com leitura, «Receita e despesa por tipo», quadros por capítulo com previsto/executado e execução, «Evolução».
- avaliar_modelo_local.py: conta os valores complementares e escreve uma análise por entidade e tipo (guardada no detalhe).
- Leitura completa (11/12/2026, pedido do utilizador: «se a app não ler e eu tiver de colocar por ela perde-se a essência da app»): depois da secção principal e da complementar, as restantes páginas com conteúdo (200 caracteres ou mais) vão à IA em blocos que cabem num pedido, com a lista dos valores já extraídos; a IA devolve até 8 outros valores relevantes por bloco (grupo «Outros valores do documento»), conferidos no documento como os outros (os que repetem um valor já extraído ou não constam do documento não são usados). Nos documentos de teste: 4 a 8 blocos por documento. CONTASCLARAS_LEITURA_COMPLETA=0 desliga. A revisão mostra as páginas lidas.
- Dados essenciais e tom da análise (11/12/2026, pedido do utilizador): só os dados essenciais (obrigatorio nas fichas: na execução, receita prevista e cobrada, saldo anterior, dotações e despesa paga; no balanço, ativo, património líquido e passivo totais; no orçamento, receita e despesa totais) dão erro se faltarem ou não se confirmarem. Os complementares que não se confirmam não são usados e ficam num só aviso; as notas da IA juntam-se num só aviso. A análise recebe só as orientações com dados (`requer`), os pontos positivos e de atenção (`tom` nas faixas) e, na despesa, para que serve cada agrupamento (`finalidades`); o tom é construtivo e positivo, sem omitir nem dramatizar os pontos de atenção e sem inventar resultados.
- Apresentação «para o público» (11/12/2026: «muito básica… a análise deve ser feita da perspetiva de um analista financeiro + funcionário da junta; simples, não básica, mas completa e interessante»). A análise passa a ser escrita por um «analista financeiro e técnico da junta», que interpreta cada número (o que significa para a autarquia e para a população), com título (mensagem principal), 3 a 5 mensagens-chave e um comentário por diapositivo (receita, despesa, execução, saldo, investimento, evolução, conclusão), todos editáveis e com os números conferidos. A apresentação ganha uma parte narrativa: «Em resumo» (números em destaque e mensagens), «De onde vem a receita» (anel: transferências, receitas próprias, outras), «Em que se aplica a despesa» (barras por agrupamento), «Execução do orçamento» (barras face ao tempo decorrido), «Saldo e tesouraria» (saldo anterior + receita − despesa = saldo; disponibilidades, compromissos, obrigações), «Investimento», «Evolução», «Em conclusão»; os quadros passam para «Anexos».

## Correções da revisão, integradas na versão de 11 de dezembro — 20 de dezembro de 2026

A 14 de dezembro, a revisão de `feat/ia-local-generica` (então `bb0ddde`) deu origem às
correções da branch `fix/conferencia-ia-local` (`0336952`). Entretanto o Gabriel juntou
7 commits à sua branch. A 20 de dezembro as correções foram aplicadas sobre a versão dele
(`78ef410`), na branch `fix/conferencia-ia-local-integrada`, adaptadas às suas regras.

- **Conferido não é o mesmo que certo.** Encontrar o número no documento não prova que é o
  valor pedido. `ancoragem.motivo_confirmar` explica porque a pessoa tem de confirmar: a
  linha não tem nenhuma palavra distintiva da designação (excluídas palavras comuns como
  «total») ou o número é só parte de outro maior (345 678,90 dentro de 12 345 678,90).
  `Localizador.localizar` devolve esse motivo em `confirmar`, ao lado do `antes` do Gabriel.
  - Dado essencial assinalado: fica «Confirmar no documento» e exige uma decisão explícita.
  - Dado complementar assinalado: não é usado e entra no alerta «Dados complementares não
    encontrados», como os outros complementares que não se confirmam (regra do Gabriel).
- **Valores trocados pela reconciliação.** `reconciliar` escolhe um valor para a conta
  coincidir, por isso essa conta deixa de o provar. O valor trocado fica com `confirmar` e
  exige decisão explícita. Exemplo (teste sintético): com a despesa paga trocada pela receita,
  a reconciliação trocou o saldo de execução, que estava certo, pelo saldo anterior, porque a
  designação do saldo de execução na ficha é só «saldo». A conta passou a coincidir sem prova.
- **Decisões antes de exportar.** `documento_ia.decisoes_exigidas`: cada conta que não
  coincide (como antes) e cada valor assinalado (`valor:<id>`). A exportação exige exatamente
  estas decisões. Nas notas da apresentação ficam os valores confirmados apesar do aviso.
  A confirmação dos valores obrigatórios em falta (`valores_em_falta`) foi retirada: na versão
  do Gabriel, um dado essencial em falta já é uma pendência que bloqueia.
- **Pedidos cortados em cache.** A resposta cortada (pedido acima do contexto) fica em cache
  com a marca `cortado`. Quem pede continua a repetir com menos texto. Assim, a revisão, a
  análise e a apresentação não voltam a enviar ao Ollama o pedido mais demorado só para o
  descartar. A identificação, a extração, as restantes páginas e a análise com raciocínio
  verificam a marca. O último pedido da análise (sem raciocínio) não a verificava: desde
  21 de dezembro, se for cortado, o texto aparece com um aviso e não fica em cache
  (`pedir_json(..., guardar_cortado=False)`), para se poder pedir de novo.
- Testes: os testes da leitura completa e dos dados essenciais, que dependem do PDF de Cano,
  passam a ser ignorados quando ele falta. Testes sintéticos: dado essencial trocado (com a
  reconciliação), complementar assinalado não usado, dado essencial em falta sem decisão que o
  dispense, revisão e análise sem reenviar o pedido cortado. O teste da reconciliação (Samora
  Correia, março de 2024) confirma que o saldo anterior corrigido exige decisão.

Avaliação com o Ollama simulado (ideal e descuidado) nos 17 documentos de teste que o
simulador lê (Sousel e o Excel não chegam ao fim, igual na versão do Gabriel), 988 valores
conferidos:
- relatórios de execução: nenhum valor assinalado; resultado igual ao da versão do Gabriel;
- orçamentos, só no modo ideal: «Despesa total prevista» assinalada nos 4 orçamentos de
  freguesias (3 de Samora Correia e 1 da Quinta do Conde), porque o excerto encontrado é a
  linha «Total das Receitas» (o mesmo número, por o orçamento estar equilibrado). Na proposta da CMCB ficam também assinalados os
  totais da receita e da despesa, porque «TOTAL GERAL 80 998 529 100%» se lê como um só número.

Verificação (macOS): 184 testes backend, todos aprovados exceto 15 ignorados por faltarem os
PDF de Cano e da Quinta do Conde; 39 testes JavaScript, lint e build.
Por verificar: os testes com os PDF de Cano e da Quinta do Conde (só no computador do Gabriel),
o ecrã «Confirmações necessárias» no browser e uma leitura real com o qwen3:14b.
Para o Gabriel decidir: se a designação do saldo de execução na ficha deve ser mais do que «saldo».
