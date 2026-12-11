"""Rotas do percurso único (qualquer documento lido pela IA local)."""
import json
from datetime import date

from fastapi import File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

import documento_ia as d

MAX_PDF = 60 * 1024 * 1024
MAX_XLSX = 10 * 1024 * 1024


async def ler_ficheiro(ficheiro):
    nome = ficheiro.filename or ''
    baixo = nome.lower()
    if not (baixo.endswith('.pdf') or baixo.endswith('.xlsx')) or len(nome) > 180:
        raise HTTPException(400, 'Selecione um documento PDF ou Excel .xlsx (nome até 180 caracteres).')
    limite = MAX_PDF if baixo.endswith('.pdf') else MAX_XLSX
    conteudo = await ficheiro.read(limite + 1)
    if not conteudo:
        raise HTTPException(400, 'O ficheiro está vazio.')
    if len(conteudo) > limite:
        raise HTTPException(413, 'O ficheiro excede o tamanho máximo (PDF 60 MB, Excel 10 MB).')
    if baixo.endswith('.pdf'):
        from leitura_pdf import abrir_pdf

        def validar():
            with abrir_pdf(conteudo):
                pass
        await run_in_threadpool(validar)
    return nome, conteudo


def _sem_contexto(evento):
    return {k: v for k, v in evento.items() if k != '_ctx'}


def criar_rotas_documento_ia(app):
    @app.post('/documento-ia/ler')
    async def ler(ficheiro: UploadFile = File(...), entidade: str | None = Form(None, max_length=200)):
        nome, conteudo = await ler_ficheiro(ficheiro)
        hoje = date.today()

        def transmitir():
            try:
                for evento in d.etapas(conteudo, nome, (entidade or '').strip() or None, hoje):
                    yield json.dumps(_sem_contexto(evento), ensure_ascii=False, default=str) + '\n'
            except HTTPException as erro:
                yield json.dumps({'tipo': 'erro', 'mensagem': erro.detail}, ensure_ascii=False) + '\n'
            except Exception:
                yield json.dumps({'tipo': 'erro', 'mensagem': 'Não foi possível concluir a leitura. Tente novamente.'}, ensure_ascii=False) + '\n'
        return StreamingResponse(transmitir(), media_type='application/x-ndjson', headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})

    @app.post('/documento-ia/rever')
    async def rever(ficheiro: UploadFile = File(...), revisao: str = Form(..., max_length=400000)):
        nome, conteudo = await ler_ficheiro(ficheiro)
        a, _ = await run_in_threadpool(d.rever, conteudo, nome, d.ler_revisao(revisao))
        return a

    @app.post('/documento-ia/analise')
    async def analise(ficheiro: UploadFile = File(...), revisao: str = Form(..., max_length=400000)):
        nome, conteudo = await ler_ficheiro(ficheiro)
        r = d.ler_revisao(revisao)
        a, ctx = await run_in_threadpool(d.rever, conteudo, nome, r)
        if r.assinatura != a['assinatura']:
            raise HTTPException(409, 'Os valores mudaram desde a revisão. Volte a conferir antes de pedir a análise.')
        return await run_in_threadpool(d.escrever_analise, a, ctx['regra'])

    @app.post('/documento-ia/apresentacao')
    async def apresentacao(ficheiro: UploadFile = File(...), revisao: str = Form(..., max_length=400000)):
        nome, conteudo = await ler_ficheiro(ficheiro)
        r = d.ler_revisao(revisao)
        a, ctx = await run_in_threadpool(d.rever, conteudo, nome, r)
        d.conferir_exportacao(a, r)
        texto = d.conferir_analise(r.analise, a, ctx['regra'])
        from temas import criar_tema, ler_estilo, tema_do_pedido
        if a['formato'] == 'pdf':
            await ficheiro.seek(0)
            tema = await tema_do_pedido(r.estilo, ficheiro)
        else:
            tema = criar_tema(ler_estilo(r.estilo))
        from apresentacao_ia import construir
        import historico
        comparacoes = historico.comparar(a)
        pptx = await run_in_threadpool(construir, a, texto, r.animacoes, tema, comparacoes)
        try:
            historico.guardar(a)  # leitura confirmada: fica para comparar com os relatórios seguintes
        except OSError:
            pass
        entidade = ''.join(c for c in (a['identificacao']['entidade'] or 'documento') if c.isalnum() or c in ' -')[:40].strip().replace(' ', '-')
        return Response(pptx, media_type='application/vnd.openxmlformats-officedocument.presentationml.presentation',
                        headers={'Cache-Control': 'no-store',
                                 'Content-Disposition': f'attachment; filename="ContasClaras-{entidade or "documento"}-{a["data_submissao"]}.pptx"'})

    @app.get('/estado-ia-local')
    async def estado():
        import ia_local
        return {'modelo': ia_local.modelo(), 'contexto': ia_local.contexto()}
