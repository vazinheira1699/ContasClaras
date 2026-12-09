import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ia_local


class TestIaLocal(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        p = patch.object(ia_local, 'PASTA', Path(self.pasta.name))
        p.start(); self.addCleanup(p.stop)
        e = patch.dict(os.environ, {}, clear=False)
        e.start(); self.addCleanup(e.stop)
        for nome in ('CONTASCLARAS_OLLAMA_MODELO', 'CONTASCLARAS_OLLAMA_TEMPO'):
            os.environ.pop(nome, None)

    def escrever_env(self, texto):
        (Path(self.pasta.name) / '.env').write_text(texto, encoding='utf-8-sig')

    def test_predefinido_sem_configuracao(self):
        self.assertEqual(ia_local.modelo(), 'qwen3:14b')
        self.assertEqual(ia_local.tempo_limite(300), 300)

    def test_env_e_variavel_de_ambiente(self):
        self.escrever_env('# comentário\nCONTASCLARAS_OLLAMA_MODELO = "qwen3.8:27b"\nCONTASCLARAS_OLLAMA_TEMPO=900\n')
        self.assertEqual(ia_local.modelo(), 'qwen3.8:27b')
        self.assertEqual(ia_local.tempo_limite(300), 900)
        os.environ['CONTASCLARAS_OLLAMA_MODELO'] = 'gemma4:26b'
        self.assertEqual(ia_local.modelo(), 'gemma4:26b')  # a variável de ambiente prevalece
        self.assertIn('ollama pull gemma4:26b', ia_local.erro_modelo())

    def test_tempo_invalido_usa_predefinido(self):
        for valor in ('abc', '0', '-5'):
            os.environ['CONTASCLARAS_OLLAMA_TEMPO'] = valor
            self.assertEqual(ia_local.tempo_limite(180), 180)

    def test_rotas_usam_o_modelo_configurado(self):
        import asyncio, httpx, json
        from unittest.mock import AsyncMock
        from main import app
        os.environ['CONTASCLARAS_OLLAMA_MODELO'] = 'qwen3.8:27b'
        resposta = httpx.Response(200, json={'message': {'content': 'Texto.'}}, request=httpx.Request('POST', ia_local.URL_CHAT))
        async def pedir():
            with patch('main.httpx.AsyncClient.post', new=AsyncMock(return_value=resposta)) as chamada:
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://teste') as c:
                    r = await c.send(c.build_request('POST', '/testar-ia'))
                return r, chamada
        r, chamada = asyncio.run(pedir())
        self.assertEqual(r.json()['modelo'], 'qwen3.8:27b')
        self.assertEqual(chamada.call_args.kwargs['json']['model'], 'qwen3.8:27b')


if __name__ == '__main__':
    unittest.main()
