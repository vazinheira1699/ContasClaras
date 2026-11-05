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

## Utilização automática

1. Selecionar o PDF. A aplicação começa a preparação sem exigir escolha de OCR.
2. Acompanhar o progresso: primeiro examina as páginas, depois reconhece texto
   apenas onde encontra sinais de conteúdo visual sem texto suficiente.
3. Rever os dados e as fontes. O tipo de análise e as páginas são preenchidos
   quando existe uma única sugestão reconhecida; casos ambíguos ficam por decidir.
4. Guardar o projeto JSON como antes. O ficheiro associado continua a ser o PDF
   original: não é necessário descarregar ou voltar a carregar uma cópia OCR.

As páginas com texto nativo suficiente conservam esse texto, sem OCR. A deteção
também procura imagens com pouca cobertura textual e caracteres desenhados como
curvas, que não aparecem como texto nem como imagens no PDF. É uma heurística,
não uma garantia de leitura universal ou completa. O resultado identifica o método
usado por página; páginas com falhas são assinaladas e não podem ser usadas para
extração/conferência até uma leitura bem-sucedida. As restantes continuam disponíveis.

O fluxo normal mantém os bytes, assinaturas, anotações e SHA-256 do PDF original:
só prepara texto para análise. O visualizador continua a mostrar esse original.
Os validadores de fontes usam a mesma leitura preparada que a extração.

## Funcionamento e limites

- Até 60 MB e 500 páginas. Uma preparação de cada vez, com lotes de quatro
  processos OCR em paralelo, até 60 segundos por página e duas threads por
  processo. As chamadas PyMuPDF são sequenciais; os workers recebem apenas PNG.
- Renderização até 250 dpi/4000 píxeis no maior lado, preservando a numeração
  física. Não há um limite de oito páginas no percurso automático.
- `/preparar-pdf` recebe multipart e transmite progresso e resultado em NDJSON.
  `/ler-pdf` conserva a resposta JSON anterior, com informação de leitura adicional.
  As extrações e a conferência NCP26 reutilizam o leitor automático.
- O texto preparado fica temporariamente em memória, por SHA-256: até três
  documentos/24 MB serializados, com validade de 30 minutos; entradas expiradas
  são removidas na consulta seguinte. Não se guarda o PDF nesse cache nem se
  escreve texto reconhecido em disco. Reiniciar o servidor elimina esse estado.
  Uma entrada nunca serve outro conteúdo ou outro resultado financeiro.
- Leituras incompletas não são guardadas no cache. «Ler novamente» permite tentar
  outra vez, por exemplo depois de configurar o idioma português. A ausência de
  OCR não impede analisar as páginas que têm texto nativo suficiente.
- As imagens temporárias são eliminadas em sucesso/erro. Cancelar o pedido não
  aplica resultados parciais; processos OCR já em curso podem terminar antes da
  libertação dos recursos. Não há validação financeira automática por terminar OCR.
- O OCR pode trocar algarismos, sinais, pontuação e ordem das colunas. Não se
  corrigem montantes automaticamente nem se flexibilizam os mapas NCP26 para
  aceitar texto incompatível. Mantêm-se revisão humana e verificações existentes.
- Não acrescenta suporte a Excel ou balanços patrimoniais: exigem um percurso próprio.

## Ferramentas avançadas

A criação manual de uma cópia pesquisável permanece nas «Ferramentas avançadas
do PDF», para casos excecionais. Esse percurso tem o limite anterior de oito
páginas/180 segundos por operação e permite descarregar a cópia. Ao optar por
analisar essa cópia, o JSON fica associado a ela; a cópia não conserva a validade
de assinaturas digitais nem a interatividade das páginas renderizadas. Os seus
metadados de OCR são apenas informação declarada, não prova de autenticidade.
