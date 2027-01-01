"""Testa o contador do Vercel com um banco falso. NÃO usa a internet nem o Groq.

Rodar:  python site/testar_contador.py
"""
import http.client
import importlib.util
import io
import json
import os
import sys
import threading
import unittest
import urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import atendimento  # noqa: E402
import contador  # noqa: E402
import protecao  # noqa: E402
import servidor  # noqa: E402
from testar_site import Paginas, ia_com_erro, proibido, rastreio  # noqa: E402

PERGUNTA = "Cadê o PED-1001?"
SINTOMA = "O perfume do PED-1003 me deu coceira"


class BancoFalso:
    """Imita os comandos do Redis que o contador usa."""

    def __init__(self):
        self.dados, self.validade, self.trava = {}, {}, threading.Lock()
        self.funciona = True

    def __call__(self, comandos):
        if not self.funciona:
            raise contador.ErroContador("fora do ar")
        with self.trava:  # o multi-exec faz a lista inteira sem ninguém passar no meio
            return [self.fazer(*c) for c in comandos]

    def fazer(self, comando, chave, valor=None):
        if comando == "INCRBY":
            self.dados[chave] = self.dados.get(chave, 0) + valor
            return self.dados[chave]
        if comando == "EXPIRE":
            self.validade[chave] = valor
            return 1
        if comando == "GET":
            return str(self.dados[chave]) if chave in self.dados else None  # o Redis devolve texto
        if comando == "EXISTS":
            return int(chave in self.dados)
        raise AssertionError("comando desconhecido: " + comando)


def ao_mesmo_tempo(funcao, vezes):
    respostas = []
    tarefas = [threading.Thread(target=lambda: respostas.append(funcao())) for _ in range(vezes)]
    for t in tarefas:
        t.start()
    for t in tarefas:
        t.join()
    return respostas


class Base(unittest.TestCase):
    def setUp(self):
        self.banco = BancoFalso()
        self.limites = contador.LimitesNoBanco(self.banco)
        self.addCleanup(setattr, atendimento, "limites", atendimento.limites)
        atendimento.limites = self.limites

    def enviar(self, mensagem=PERGUNTA, chamar=None, visitante="a", conversa=None):
        return atendimento.responder({"mensagem": mensagem, "conversa": conversa}, visitante, chamar or rastreio())


class Contagem(Base):
    def test_quinze_mensagens_por_visitante(self):
        for restam in range(14, -1, -1):  # 14, 13... até 0
            codigo, r = self.enviar()
            self.assertEqual((codigo, r["mensagens_restantes"]), (200, restam))
        self.assertEqual(self.enviar(chamar=proibido)[0], 429)
        self.assertEqual(self.enviar(visitante="b")[0], 200)

    def test_oitenta_chamadas_por_dia(self):
        for i in range(100):
            codigo, r = self.enviar(visitante=str(i))
            if codigo != 200:
                break
        self.assertEqual((codigo, r["motivo"]), (503, "cota"))
        self.assertLessEqual(self.banco.dados[self.limites._nomes()[1]], 80)
        self.assertIn("cota", atendimento.estado("novo", True)["aviso"])

    def test_varias_copias_do_site_nao_passam_do_limite(self):
        copias = [contador.LimitesNoBanco(self.banco) for _ in range(20)]
        self.assertEqual(sum(ao_mesmo_tempo(lambda: copias.pop().usar_mensagem("a"), 20)), 15)
        self.assertEqual(sum(ao_mesmo_tempo(self.limites.usar_chamada, 120)), 80)
        self.assertEqual(self.banco.dados[self.limites._nomes()[1]], 80)  # as recusadas foram desfeitas

    def test_groq_esgotado_vale_para_todas_as_copias(self):
        _, r = self.enviar(chamar=ia_com_erro("limite do plano grátis atingido (espera pedida: 3000s)"))
        self.assertEqual(r["motivo"], "cota")
        self.assertFalse(contador.LimitesNoBanco(self.banco).usar_chamada())

    def test_falha_da_ia_devolve_a_mensagem(self):
        self.enviar(chamar=ia_com_erro("fora do ar"))
        self.assertEqual(self.enviar()[1]["mensagens_restantes"], 14)
        self.limites.devolver_mensagem("outro")  # devolver sem ter usado não dá mensagem extra
        self.assertEqual(self.limites.situacao("outro", 1)["mensagens_restantes"], 15)

    def test_banco_nao_guarda_o_endereco_e_apaga_no_dia_seguinte(self):
        self.enviar(visitante="203.0.113.7")
        self.assertNotIn("203.0.113.7", str(self.banco.dados))
        self.assertEqual(set(self.banco.dados), set(self.banco.validade))  # toda conta tem prazo para sumir
        self.assertTrue(all(3600 <= v <= 25 * 3600 for v in self.banco.validade.values()))


class BancoForaDoAr(Base):
    def setUp(self):
        super().setUp()
        self.banco.funciona = False

    def test_ia_desliga_e_a_tela_avisa(self):
        codigo, r = self.enviar(chamar=proibido)
        self.assertEqual((codigo, r["motivo"]), (503, "desligada"))
        e = atendimento.estado("a", True)
        self.assertIn("exemplos gravados continuam", e["aviso"])
        self.assertIsNone(e["mensagens_restantes"])

    def test_reacao_adversa_continua_orientando(self):
        # Esta resposta é texto fixo do código: não usa a IA nem gasta a cota.
        codigo, r = self.enviar(SINTOMA, chamar=proibido)
        self.assertEqual(codigo, 200)
        self.assertIn("suspenda o uso", r["resposta"])

    def test_cai_no_meio_do_atendimento(self):
        self.banco.funciona = True
        falas = rastreio()

        def ia(*partes):
            self.banco.funciona = False  # cai depois da primeira chamada
            return falas(*partes)
        self.assertEqual(self.enviar(chamar=ia)[1]["motivo"], "desligada")

    def test_cai_quando_o_groq_avisa_que_a_cota_acabou(self):
        self.banco.funciona = True

        def ia(*_):
            self.banco.funciona = False
            raise atendimento.ErroModelo("limite do plano grátis atingido (espera pedida: 3000s)")
        self.assertEqual(self.enviar(chamar=ia)[0], 503)


class Upstash(unittest.TestCase):
    AMBIENTE = {"KV_REST_API_URL": "https://banco.exemplo/", "KV_REST_API_TOKEN": "senha-falsa"}

    def pedir(self, resposta, ambiente=None):
        with mock.patch.dict(os.environ, self.AMBIENTE if ambiente is None else ambiente, clear=True), \
                mock.patch("urllib.request.urlopen", side_effect=resposta) as rede:
            return contador.enviar_ao_upstash([["GET", "a"]]), rede

    def test_formato_do_pedido(self):
        for ambiente in (None, {"UPSTASH_REDIS_REST_URL": "https://banco.exemplo", "UPSTASH_REDIS_REST_TOKEN": "senha-falsa"}):
            resultado, rede = self.pedir([io.BytesIO(b'[{"result": "3"}]')], ambiente)
            pedido = rede.call_args[0][0]
            self.assertEqual(resultado, ["3"])
            self.assertEqual(pedido.full_url, "https://banco.exemplo/multi-exec")
            self.assertEqual(pedido.get_header("Authorization"), "Bearer senha-falsa")
            self.assertEqual(json.loads(pedido.data), [["GET", "a"]])

    def test_qualquer_problema_vira_erro_do_contador(self):
        problemas = [urllib.error.URLError("x"), TimeoutError(), http.client.IncompleteRead(b""), io.BytesIO(b"<html>"), io.BytesIO(b'{"error": "x"}'),
                     io.BytesIO(b'[{"error": "x"}]'), io.BytesIO(b"[null]")]
        for problema in problemas:
            with self.assertRaises(contador.ErroContador):
                self.pedir([problema])
        with self.assertRaises(contador.ErroContador):
            self.pedir([AssertionError("sem configurar, não pode nem tentar")], {})
        for estranha in ([], ["abc"], None):
            with self.assertRaises(contador.ErroContador):
                contador.LimitesNoBanco(lambda _, r=estranha: r).situacao("a", 1)

    def test_no_vercel_nunca_conta_na_memoria(self):
        with mock.patch.dict(os.environ, {"VERCEL": "1"}, clear=True):
            self.assertIsInstance(contador.escolher_limites(), contador.LimitesNoBanco)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsInstance(contador.escolher_limites(), protecao.Limites)


class EntradaDoVercel(unittest.TestCase):
    """Liga o api/index.py de verdade e pede as páginas como o Vercel pediria."""
    pedir = Paginas.pedir

    @classmethod
    def setUpClass(cls):
        ficha = importlib.util.spec_from_file_location("entrada", AQUI.parent / "api" / "index.py")
        cls.entrada = importlib.util.module_from_spec(ficha)
        ficha.loader.exec_module(cls.entrada)
        cls.entrada.handler.ia = staticmethod(proibido)
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), cls.entrada.handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.http.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def test_todas_as_paginas_abrem_dos_dois_jeitos(self):
        for caminho in servidor.ARQUIVOS:
            for endereco in (caminho, "/api/index?caminho=" + caminho[1:]):
                codigo, cabecalhos, _ = self.pedir(endereco)
                self.assertEqual(codigo, 200, endereco)
                self.assertIn("noindex", cabecalhos["X-Robots-Tag"])

    def test_nao_entrega_outros_arquivos(self):
        for caminho in (".env", "../.env", "vercel.json", "api/outro.py", "dados/mensagens.csv", "site/servidor.py"):
            self.assertEqual(self.pedir("/" + caminho)[0], 404)
            self.assertEqual(self.pedir("/api/index?caminho=" + caminho)[0], 404)
        # Este endereço abre a página inicial, e nunca mostra o código do arquivo.
        self.assertEqual(self.pedir("/api/index.py")[2], self.pedir("/")[2])

    def test_sem_banco_a_ia_desliga_e_os_exemplos_continuam(self):
        antes = atendimento.limites
        try:
            with mock.patch.dict(os.environ, {"VERCEL": "1"}):
                for nome in ("KV_REST_API_URL", "UPSTASH_REDIS_REST_URL"):
                    os.environ.pop(nome, None)
                atendimento.limites = contador.escolher_limites()
                corpo = json.dumps({"mensagem": PERGUNTA}).encode()
                for endereco in ("/api/mensagem", "/api/index?caminho=api/mensagem"):
                    codigo, _, texto = self.pedir(endereco, corpo)
                    self.assertEqual((codigo, json.loads(texto)["motivo"]), (503, "desligada"))
                self.assertIn("desligada", json.loads(self.pedir("/api/estado")[2])["aviso"])
                self.assertEqual(len(json.loads(self.pedir("/exemplos.json")[2])), 6)
                self.assertEqual(json.loads(self.pedir("/api/fila")[2])["total"], 6)
        finally:
            atendimento.limites = antes


class Configuracao(unittest.TestCase):
    def test_vercel_json(self):
        c = json.loads((AQUI.parent / "vercel.json").read_text(encoding="utf-8"))
        self.assertEqual(c["rewrites"], [{"source": "/(.*)", "destination": "/api/index?caminho=$1"}])
        # Só esta pasta é entregue direto. Nela não pode entrar mais nada sem querer.
        self.assertEqual([p.name for p in (AQUI.parent / c["outputDirectory"]).iterdir()], ["robots.txt"])


if __name__ == "__main__":
    unittest.main(defaultTest=["Contagem", "BancoForaDoAr", "Upstash", "EntradaDoVercel", "Configuracao"])
