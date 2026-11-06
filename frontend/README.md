# Interface ContasClaras

Interface React para carregar PDFs autárquicos, rever os valores e as fontes e
exportar apresentações. Inclui Orçamento Inicial e Execução Orçamental.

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
um único PDF. As etapas indicam navegação e atividade, não certificação dos dados.

Os documentos de teste e os ficheiros financeiros gerados permanecem fora do Git.
Consulte `../CONTEXTO_PROJETO.md` para formatos suportados, verificações e limites.
