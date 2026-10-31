# Começar no VS Code

1. Abra no VS Code a pasta ~/Desktop/estagio/ContasClaras (a pasta que contém backend e frontend).
2. Coloque CONTEXTO_PROJETO.md nessa pasta principal.
3. Crie uma pasta documentos_teste dentro do projeto e copie para lá os PDFs de Sousel e da Quinta do Conde, se disponíveis. Não colocar PDFs em .venv.
4. Nas Extensões do VS Code (Command+Shift+X), procure Codex e confirme que o editor/publicador é OpenAI antes de instalar a extensão oficial.
5. Abra o painel Codex e use a opção de iniciar sessão com a conta ChatGPT, se disponibilizada. O acesso e os limites dependem da conta; este guia não garante uma quota. Se aparecer apenas uma configuração de API ou pagamento, confirme as opções antes de prosseguir.
6. Comece com a mensagem de inspeção abaixo. A conversa anterior não deve ser presumida como disponível no editor.
7. Depois de rever a análise, peça a implementação por etapas e examine as alterações no controlo de versões.

A documentação oficial não pôde ser consultada na preparação deste guia. Os nomes exatos dos botões podem variar. Referência para verificar: https://developers.openai.com/codex/ide/

## Primeira mensagem — inspeção

Leia CONTEXTO_PROJETO.md e examine os ficheiros reais deste projeto, incluindo backend/main.py, frontend/src/App.jsx, os estilos e a configuração do Vite. Confirme que o modelo atual é qwen3:14b e verifique o estado Git. Analise os PDFs disponíveis em documentos_teste. Ainda não altere ficheiros. Explique resumidamente o estado atual, as diferenças entre os dois tipos de documento e as alterações necessárias para suportar a execução orçamental de Sousel mantendo o orçamento inicial. Identifique qualquer informação em falta.

## Segunda mensagem — implementação, depois de rever a inspeção

Implemente o suporte a execução orçamental descrito em CONTEXTO_PROJETO.md, preservando o modo orçamento inicial e as funcionalidades existentes. Trabalhe por etapas, começando pelo esquema de dados, extração e validação do resumo de Sousel nas páginas 2–5. Depois adapte a interface e o PowerPoint. Mantenha qwen3:14b local e linguagem formal em português de Portugal. Edite os ficheiros diretamente, execute verificações pertinentes e indique os testes manuais necessários. Não publique nem envie PDFs a serviços externos. Não use valores fixos do PDF no código de produção; os valores de referência destinam-se a testes.

## Guardar uma versão antes de alterar

Se Git ainda não estiver configurado, pode pedir ao Codex:

«Verifique se existe um repositório Git. Prepare um .gitignore adequado a Python e React, incluindo .venv, node_modules, ficheiros .env com segredos e documentos_teste. Mostre quais os ficheiros que serão incluídos antes de criar um primeiro commit. Não publique o projeto.»

Também pode guardar uma cópia da pasta com o código, excluindo .venv e node_modules, antes de começar.

## Separar as duas IAs

O Codex ajuda a desenvolver o código no editor. O Ollama executa qwen3:14b para a análise dos documentos dentro da aplicação. Instalar a extensão não muda o modelo da aplicação. As operações do Codex não são necessariamente locais: envie apenas código/documentos que pode partilhar, não chaves ou dados confidenciais.
