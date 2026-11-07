# Interface ContasClaras

Interface React para carregar documentos autárquicos, rever valores e fontes e
exportar apresentações. Seleciona o percurso de PDF ou Excel XLSX a partir do
ficheiro, mantendo Orçamento Inicial, Execução Orçamental e balanço patrimonial.

## Desenvolvimento local

Na pasta `frontend`:

```sh
npm ci
npm run dev
```

O Vite apresenta o endereço local no terminal. Os pedidos `/api` são encaminhados
para o backend em `http://127.0.0.1:8000`, configurado em `vite.config.js`.
O backend deve estar iniciado; a interface não contacta o Ollama diretamente.

## Verificação

```sh
node --test src/*.test.js
npm run lint
npm run build
```

O build é criado em `dist/`, ignorado pelo Git e regenerável. `package-lock.json`
é mantido no repositório. Para instalar dependências usa-se `npm ci`.

## Interface e privacidade

`CabecalhoProjeto.jsx` contém a identidade e as etapas da análise; `index.css` e
`App.css` definem os estilos, a adaptação a ecrãs pequenos e o movimento reduzido.
Ícones SVG, tipografia do sistema e estilos são locais, sem fontes ou recursos
obtidos de serviços externos. A área de carregamento aceita seleção ou arrastar
um único PDF ou XLSX. A entrada verifica extensão, tamanho e assinatura do ficheiro;
o backend confirma a estrutura e o formato financeiro. As etapas indicam navegação
e atividade, não certificação dos dados.

Nos PDFs, a aplicação escolhe texto nativo ou OCR local quando necessário. Os
formatos reconhecidos são preparados automaticamente, com fontes por página;
outras disposições podem exigir o percurso manual. Totais previstos, receita
cobrada, despesa paga e saldo anterior mantêm âmbitos distintos. A data financeira
do conteúdo prevalece sobre o nome do ficheiro, com aviso quando divergem.

`BalancoExcel.jsx` apresenta XLSX de balanço reconhecidos, com pesquisa e seleção
da entidade pelo nome/NIF, fontes por folha/célula e conferência contabilística.
O ano financeiro provém do conteúdo, sem o confundir com a data de extração.
A unidade monetária é apresentada como não confirmada quando não consta do livro.
Não são executadas fórmulas, macros ou ligações externas. Este leitor não abrange
qualquer modelo Excel nem converte balanços em execução orçamental.

As apresentações exigem dados conferidos e confirmação humana. Resolver alertas,
editar dados, mudar de entidade ou reabrir um projeto pode exigir nova validação
e confirmação. Os JSON de balanço usam a versão 10; reabrir relê o original e
recupera a seleção da entidade, sem restaurar provas ou confirmações antigas.
Os projetos e percursos PDF anteriores mantêm compatibilidade.

Os documentos de teste e os ficheiros financeiros gerados permanecem fora do Git.
Consulte `../CONTEXTO_PROJETO.md` para formatos suportados, verificações e limites.
