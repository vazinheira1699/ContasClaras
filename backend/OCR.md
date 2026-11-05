# OCR local em português

A aplicação utiliza o Tesseract instalado no computador, com o idioma `por`.
Não usa Ollama para reconhecer caracteres e não envia documentos para a Internet.
O modelo de interpretação financeira mantém-se `qwen3:14b` no Ollama local.

## Preparação no macOS

Se o Tesseract ainda não estiver instalado:

```bash
brew install tesseract
```

Para instalar apenas o modelo português dentro do projeto, executar na pasta
`ContasClaras`:

```bash
mkdir -p backend/.ocr/tessdata
curl --fail --location https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/por.traineddata --output backend/.ocr/tessdata/por.traineddata
tesseract --tessdata-dir backend/.ocr/tessdata --list-langs
```

Este comando descarrega apenas o modelo público do projeto Tesseract; não envia
documentos. A pasta `.ocr/` está excluída do Git. Não há descarga automática pela
aplicação. Em alternativa, pode usar uma instalação do sistema com português,
ou definir `OCR_TESSDATA_DIR` para uma pasta que contenha `por.traineddata`.
Confirmar a configuração em «Voltar a verificar o OCR» na aplicação.

Documentação: [Tesseract](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html)
e [modelos oficiais tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast).

## Utilização

1. Carregar o PDF com «Ler PDF» e consultar as páginas no visualizador.
2. Indicar páginas físicas, por exemplo `16,21,33-34`. Também podem ter texto
   parcial: algumas tabelas são imagens mesmo quando o cabeçalho é texto.
3. Escolher «Criar cópia com OCR» e descarregar a cópia.
4. «Carregar cópia e iniciar nova análise» limpa as extrações e verificações
   anteriores, após conseguir ler a nova cópia. Uma falha de leitura mantém a
   análise anterior. Conferir o texto com a imagem e voltar a extrair/verificar.
5. Guardar o PDF com OCR juntamente com o projeto JSON. Para reabrir esse JSON,
   carregar essa mesma cópia: o SHA-256 é diferente do original. A partir da
   cópia podem ser processadas mais páginas, até oito em cada operação.

## Limites

- PDF de entrada e saída até 60 MB; uma operação de cada vez; até oito páginas
  por operação, 60 segundos por página e 180 segundos no conjunto.
- Páginas selecionadas são renderizadas a até 250 dpi, limitadas a 4000 píxeis
  no maior lado, e substituídas na cópia por imagem com texto pesquisável.
  Mantêm dimensão visual, orientação e número físico. As restantes páginas
  são copiadas sem OCR, com o seu conteúdo. O índice de páginas é conservado.
- Os ficheiros temporários de imagens/OCR são eliminados no fim da operação,
  incluindo em caso de erro. Não se guarda um histórico de documentos no servidor.
- Não substitui o original: a cópia não conserva a validade das assinaturas
  digitais nem a interatividade/anotações das páginas renderizadas. Deve ser
  usada para análise; o original mantém-se necessário para autenticidade.
- Não corrige montantes, sinais, pontuação nem colunas automaticamente. O OCR
  pode errar mesmo quando uma soma coincide. Os validadores de fontes/cálculos
  e a revisão humana continuam obrigatórios. A ordem de leitura de uma tabela
  reconhecida pode não ser compatível com a conferência estrita dos mapas NCP26.
- Os metadados indicam páginas processadas e o hash de origem declarado. São
  informação de proveniência, não prova de autenticidade ou exatidão.
- O OCR não acrescenta suporte a Excel ou balanços patrimoniais. Esses documentos
  exigem modelos e verificações próprios, separados dos fluxos orçamentais.
