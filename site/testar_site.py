"""Testa o site com uma IA falsa. NÃO usa o Groq.

Rodar:  python site/testar_site.py
"""
import json
import re
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import atendimento  # noqa: E402
import fila  # noqa: E402
import gravar_exemplos  # noqa: E402
import protecao  # noqa: E402
import servidor  # noqa: E402
from agente.modelo import ErroModelo  # noqa: E402


def usar(nome, **argumentos):
    return {"tool_calls": [{"id": "x", "type": "function",
                            "function": {"name": nome, "arguments": json.dumps(argumentos)}}]}


def ia_falsa(*falas):
    """Devolve as falas na ordem. A última se repete."""
    fila = list(falas)
    return lambda *_: fila.pop(0) if len(fila) > 1 else fila[0]


def rastreio():
    return ia_falsa(usar("consultar_politica", categorias=["Rastreio"], entendimento="quer saber do pedido"),
                    usar("consultar_pedido", numero_pedido="PED-1001", motivo="ver a situação"),
                    usar("registrar_acao", categoria="Rastreio", numero_pedido="PED-1001", motivo="informar"),
                    {"content": "ok"})


def ia_com_erro(texto):
    def chamar(*_):
        raise ErroModelo(texto)
    return chamar


def proibido(*_):
    raise AssertionError("a IA não podia ser chamada")


class Base(unittest.TestCase):
    def setUp(self):
        atendimento.limites = protecao.Limites()  # cada teste começa com a contagem zerada

    def enviar(self, mensagem="Cadê o PED-1001?", conversa=None, chamar=None, visitante="a"):
        return atendimento.responder({"mensagem": mensagem, "conversa": conversa}, visitante, chamar or rastreio())


class Conversa(Base):
    def test_atendimento_mostra_os_passos(self):
        codigo, r = self.enviar()
        self.assertEqual(codigo, 200)
        self.assertEqual({"entendeu", "consultou", "fez"}, {p["tipo"] for p in r["passos"]})
        self.assertEqual(r["mensagens_restantes"], 14)

    def test_memoria_continua_a_conversa(self):
        _, r1 = self.enviar("Não reconheço essa cobrança", chamar=proibido)
        _, r2 = self.enviar("Deixa pra lá", conversa=r1["conversa"], chamar=proibido)
        self.assertTrue(r2["encaminhamento"])

    def test_agradecimento_nao_repete_a_resposta_nem_chama_a_ia(self):
        _, r1 = self.enviar()
        codigo, r2 = self.enviar("ok obrigado", conversa=r1["conversa"], chamar=proibido)
        self.assertEqual((codigo, r2["chamadas_ao_modelo"]), (200, 0))
        self.assertEqual(r2["resposta"], "Por nada! Se precisar de mais alguma coisa, é só chamar.")
        self.assertEqual(fila.para_a_equipe(r2)["lugar"], "respondido")
        _, r1 = self.enviar("Não reconheço essa cobrança", chamar=proibido)
        _, r2 = self.enviar("ok obrigado", conversa=r1["conversa"], chamar=proibido)
        self.assertEqual(r2["resposta"], "Por nada! Seu caso continua com a nossa equipe.")
        self.assertEqual(fila.para_a_equipe(r2)["lugar"], "pessoa")  # o caso continua na fila

    def test_memoria_alterada_e_recusada(self):
        assinado = self.enviar()[1]["conversa"]
        texto, assinatura = assinado.split(".")
        falsos = ["A" + texto[1:] + "." + assinatura, texto + "." + "0" * 64, texto, "é.é", {"nivel_minimo": 0}, 7]
        for falso in falsos:
            codigo, r = self.enviar(conversa=falso, chamar=proibido)
            self.assertEqual((codigo, r["motivo"]), (400, "conversa"))

    def test_memoria_vence(self):
        self.addCleanup(setattr, protecao, "VALIDADE", protecao.VALIDADE)
        protecao.VALIDADE = -1
        self.assertIsNone(protecao.abrir(protecao.assinar({})))

    def test_texto_barrado_nao_vai_para_o_navegador(self):
        _, r = self.enviar("A capinha do PED-1002 é boa?", chamar=ia_falsa(
            usar("consultar_politica", categorias=["Dúvida sobre produto"], entendimento="x"),
            {"content": "Garantimos TEXTO_SECRETO"}))
        self.assertTrue(r["encaminhamento"])
        self.assertNotIn("TEXTO_SECRETO", json.dumps(r))


    def test_pessoa_recebe_a_mensagem_sem_dados_pessoais(self):
        _, r = self.enviar("CPF 000.111.222-33. Quero trocar, o creme me deu coceira", chamar=proibido)
        self.assertIn("[CPF]", r["para_a_pessoa"]["mensagens"][0])
        self.assertIn("Insatisfação, troca ou devolução", r["para_a_pessoa"]["outros_assuntos"])
        self.assertNotIn("000.111", json.dumps(r))

    def test_quem_volta_mostra_o_resumo_e_o_caso_aberto(self):
        exemplos = json.loads((AQUI / "publico" / "exemplos.json").read_text(encoding="utf-8"))
        exemplo = next(e for e in exemplos if e.get("id") == "cliente-que-volta")
        _, r = self.enviar(exemplo["mensagens"][0], chamar=ia_falsa(
            usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x"), {"content": "ok"}))
        self.assertEqual((r["caso"], r["encaminhamento"]["prioridade"]), ("aberto", "alta"))
        self.assertTrue(r["encaminhamento"]["historico"]["proxima_acao"])
        _, r = self.enviar("Agora foi resolvido, obrigada!", conversa=r["conversa"], chamar=proibido)
        self.assertEqual(r["caso"], "resolvido")


class Limite(Base):
    def test_visitante(self):
        for _ in range(protecao.MENSAGENS_POR_VISITANTE):
            self.assertEqual(self.enviar()[0], 200)
        self.assertEqual(self.enviar(chamar=proibido)[0], 429)
        self.assertEqual(self.enviar(visitante="b")[0], 200)

    def test_cota_do_site(self):
        for i in range(100):
            codigo, r = self.enviar(visitante=str(i))
            if codigo != 200:
                break
        self.assertEqual((codigo, r["motivo"]), (503, "cota"))
        self.assertLessEqual(atendimento.limites.chamadas, protecao.CHAMADAS_POR_DIA)
        self.assertIn("cota", atendimento.estado("novo", True)["aviso"])

    def test_reacao_adversa_funciona_sem_cota(self):
        atendimento.limites.marcar_esgotada()
        codigo, r = self.enviar("O perfume do PED-1003 me deu coceira", chamar=proibido)
        self.assertEqual(codigo, 200)
        self.assertIn("suspenda o uso", r["resposta"])

    def test_groq_diz_que_a_cota_do_dia_acabou(self):
        codigo, r = self.enviar(chamar=ia_com_erro("limite do plano grátis atingido (espera pedida: 3000s)"))
        self.assertEqual((codigo, r["motivo"]), (503, "cota"))
        self.assertEqual(self.enviar(chamar=proibido)[1]["motivo"], "cota")

    def test_pausa_curta_nao_encerra_o_dia_nem_cobra_o_visitante(self):
        _, r = self.enviar(chamar=ia_com_erro("limite do plano grátis atingido (espera pedida: 40s)"))
        self.assertEqual(r["motivo"], "ocupada")
        self.assertEqual(self.enviar()[1]["mensagens_restantes"], 14)

    def test_mensagem_vazia_ou_longa(self):
        for mensagem in ("", "   ", None, 5, "a" * 501):
            self.assertEqual(self.enviar(mensagem, chamar=proibido)[0], 400)


class Paginas(Base):
    @classmethod
    def setUpClass(cls):
        servidor.handler.ia = None
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), servidor.handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.http.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def pedir(self, caminho, dados=None, tipo="application/json"):
        pedido = urllib.request.Request(self.url + caminho, data=dados, headers={"Content-Type": tipo})
        try:
            with urllib.request.urlopen(pedido) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as r:
            with r:
                return r.code, r.headers, r.read().decode()

    def test_todas_abrem_e_pedem_para_nao_indexar(self):
        for caminho in servidor.ARQUIVOS:
            codigo, cabecalhos, texto = self.pedir(caminho)
            self.assertEqual(codigo, 200)
            self.assertIn("noindex", cabecalhos["X-Robots-Tag"])
            if "<html" in texto:
                self.assertIn('name="robots" content="noindex', texto)
                self.assertIn("Projeto de processo seletivo", texto)

    def test_nome_do_projeto_em_todas_as_telas(self):
        for caminho in ("/", "/fila", "/agente", "/como-foi-feito"):
            texto = self.pedir(caminho)[2]
            self.assertIn("<title>Primeiro Contato | ", texto)
            self.assertIn("<b>Primeiro Contato</b><span>Inteligência para resolver na primeira vez</span>", texto)
            self.assertIn('href="/primeiro-contato.css"', texto)
        # O termo das contas continua com minúscula, para não parecer o nome do projeto.
        self.assertIn("Primeiro contato de rastreio e atraso", self.pedir("/")[2])

    def test_telas_avisam_enquanto_carregam(self):
        # O aviso já vem na página, antes de o navegador buscar os dados. O resto fica escondido.
        fila_html, agente_html = self.pedir("/fila")[2], self.pedir("/agente")[2]
        self.assertIn("Carregando os casos...", fila_html)
        self.assertIn('<div id="conteudo-fila" hidden>', fila_html)
        self.assertIn("Carregando os exemplos...", agente_html)
        self.assertIn("Não consegui carregar os casos", self.pedir("/fila.js")[2])
        self.assertIn("Não consegui carregar os exemplos", self.pedir("/agente.js")[2])

    def test_data_de_hoje_sempre_visivel_e_vinda_do_codigo(self):
        arquivo = (AQUI / "publico" / "agente.html").read_text(encoding="utf-8")
        self.assertNotIn("10/10/2026", arquivo)  # nada escrito à mão
        formulario = re.search(r"<form.*?</form>", self.pedir("/agente")[2], re.S)[0]  # fora do quadro que abre e fecha
        self.assertIn(f"Nesta demonstração, hoje é {atendimento.pedidos.HOJE.strftime('%d/%m/%Y')}</p>", formulario)
        original = atendimento.pedidos.HOJE
        try:
            atendimento.pedidos.HOJE = original.replace(year=2030)
            self.assertIn("hoje é 10/10/2030", self.pedir("/agente")[2])
        finally:
            atendimento.pedidos.HOJE = original
        for caminho in ("/", "/fila", "/agente", "/como-foi-feito"):
            self.assertNotIn("{{", self.pedir(caminho)[2])

    def test_menu_e_botao_do_painel(self):
        for caminho in ("/", "/fila", "/agente", "/como-foi-feito"):
            menu = re.search(r"<nav.*?</nav>", self.pedir(caminho)[2], re.S)[0]
            self.assertEqual(re.findall(r"<a[^>]*>([^<]+)", menu), ["Painel", "Fila da equipe", "Agente", "Como foi feito"])
        self.assertIn('class="botao" href="/fila', self.pedir("/")[2])
        self.assertEqual(json.loads(self.pedir("/api/fila")[2])["total"], 6)

    def test_dois_servidores_nao_dividem_a_porta(self):
        primeiro = servidor.Servidor(("127.0.0.1", 0), servidor.handler)
        try:
            with self.assertRaises(OSError):
                servidor.Servidor(("127.0.0.1", primeiro.server_port), servidor.handler)
        finally:
            primeiro.server_close()

    def test_servidor_antigo_avisa_em_vez_de_mostrar_o_site_quebrado(self):
        servidor.handler.codigo_ao_ligar = {"servidor.py": 0}  # como se o código tivesse mudado depois
        try:
            codigo, _, texto = self.pedir("/")
            self.assertEqual(codigo, 503)
            self.assertIn("ligue de novo", texto)
            self.assertIn("ligue de novo", json.loads(self.pedir("/api/mensagem", b"{}")[2])["aviso"])
        finally:
            servidor.handler.codigo_ao_ligar = None
        self.assertEqual(self.pedir("/")[0], 200)

    def test_falha_no_caso_ao_vivo_nao_atrapalha_a_resposta(self):
        corpo = json.dumps({"mensagem": "O perfume do PED-1003 me deu coceira"}).encode()
        certa = json.loads(self.pedir("/api/mensagem", corpo)[2])
        self.assertEqual(certa["equipe"]["lugar"], "reacao")
        original = fila.para_a_equipe
        try:
            fila.para_a_equipe = lambda _: {}["não existe"]
            codigo, _, texto = self.pedir("/api/mensagem", corpo)
        finally:
            fila.para_a_equipe = original
        self.assertEqual((codigo, json.loads(texto)["resposta"]), (200, certa["resposta"]))
        self.assertNotIn("equipe", json.loads(texto))

    def test_nao_entrega_outros_arquivos(self):
        for caminho in ("/.env", "/../.env", "/%2e%2e/.env", "/servidor.py", "/dados/mensagens.csv", "/publico/../../.env"):
            self.assertEqual(self.pedir(caminho)[0], 404)

    def test_envio(self):
        certo = json.dumps({"mensagem": "Cadê o PED-1001?"}).encode()
        self.assertEqual(json.loads(self.pedir("/api/mensagem", certo)[2])["motivo"], "desligada")
        self.assertEqual(self.pedir("/api/mensagem", certo, "text/plain")[0], 415)
        self.assertEqual(self.pedir("/api/mensagem", b"[1]")[0], 400)
        self.assertEqual(self.pedir("/api/mensagem", b"\xff{")[0], 400)
        self.assertEqual(self.pedir("/api/mensagem", b"a" * 60_001)[0], 413)


class AoVivo(Base):
    """Como uma mensagem ao vivo chega à equipe."""

    def equipe(self, mensagem, *falas, conversa=None):
        codigo, r = self.enviar(mensagem, conversa=conversa, chamar=ia_falsa(*falas) if falas else proibido)
        self.assertEqual(codigo, 200)
        return fila.para_a_equipe(r), r

    def avaria(self):
        categoria = "Avaria ou vazamento"
        return self.equipe("O perfume do PED-1003 vazou. Recebi em 07/10 e segue a foto. Meu CPF é 000.111.222-33",
                           usar("consultar_politica", categorias=[categoria], entendimento="vazou"),
                           usar("registrar_acao", categoria=categoria, numero_pedido="PED-1003", motivo="x"), {"content": "ok"})

    def test_acao_que_espera_aprovacao(self):
        e, r = self.avaria()
        self.assertEqual((e["lugar"], e["caso"]["aprovar"], e["caso"]["pode_aprovar"]), ("aprovacao", "reenvio", True))
        self.assertIn("vazou", e["caso"]["mensagens"][0])
        self.assertNotIn("000.111", json.dumps(e))  # a equipe recebe sem os dados pessoais
        self.assertIsNone(e["caso"]["rascunho"])    # ao vivo não há chamada a mais
        self.assertEqual(e["caso"]["sem_rascunho"], "")  # a tela pede para escrever como atendente
        self.assertEqual(atendimento.limites.chamadas, r["chamadas_ao_modelo"])

    def arrependimento(self, mensagem, numero):
        categoria = "Cancelamento ou arrependimento"
        return self.equipe(mensagem, usar("consultar_politica", categorias=[categoria], entendimento="x"),
                           usar("registrar_acao", categoria=categoria, numero_pedido=numero, motivo="x"), {"content": "ok"})[0]["caso"]

    def test_arrependimento_de_pedido_entregue_e_devolucao(self):
        caso = self.arrependimento("Me arrependi do PED-1003. Recebi em 08/10", "PED-1003")
        self.assertEqual((caso["aprovar"], caso["acoes"]), ("devolução", ["Devolver o pedido (PED-1003)"]))
        caso = self.arrependimento("Me arrependi, quero cancelar o PED-1004", "PED-1004")
        self.assertEqual((caso["aprovar"], caso["acoes"]), ("cancelamento", ["Cancelar o pedido (PED-1004)"]))

    def test_reacao_adversa_nao_tem_botao_de_aprovar(self):
        e, _ = self.equipe("O perfume do PED-1003 me deu coceira")
        self.assertEqual((e["lugar"], e["caso"]["pode_aprovar"], e["caso"]["pode_editar"]), ("reacao", False, False))
        self.assertIn("a IA não escreve resposta", e["caso"]["sem_rascunho"])
        self.assertEqual(e["caso"]["tarefas"], fila.TAREFAS_REACAO)

    def test_pedido_nao_entregue_avisa_no_topo_do_caso(self):
        e, r = self.equipe("Usei o creme do PED-1001 e fiquei com coceira")
        aviso = "O pedido PED-1001 ainda consta como em trânsito. Confirme com o cliente qual é o produto e o pedido."
        self.assertEqual(e["caso"]["alertas"][0], ["Conferir o pedido", aviso])
        self.assertEqual(e["dos_passos"]["alertas"], e["caso"]["alertas"])  # é daqui que o navegador junta as mensagens
        self.assertEqual((e["lugar"], r["encaminhamento"]["prioridade"]), ("reacao", "alta"))
        e, _ = self.equipe("O perfume do PED-1003 me deu coceira")  # entregue: sem aviso
        self.assertEqual(e["caso"]["alertas"], [])

    def test_exemplos_de_reacao_usam_pedido_entregue(self):
        for e in json.loads((AQUI / "publico" / "exemplos.json").read_text(encoding="utf-8")):
            if any("Reação adversa" in t["categorias"] for t in e["turnos"]):
                for numero in re.findall(r"PED-\d+", " ".join(e["mensagens"])):
                    self.assertEqual(atendimento.pedidos.buscar(numero)["status"], "entregue")

    def test_outros_casos_para_uma_pessoa(self):
        e, _ = self.equipe("Não reconheço essa cobrança")
        self.assertEqual(e["lugar"], "pessoa")
        self.assertTrue(e["caso"]["tarefas"])

    def test_quem_volta_ate_o_cliente_confirmar(self):
        exemplo = next(e for e in gravados() if e["id"] == "cliente-que-volta")
        e, r = self.equipe(exemplo["mensagens"][0], usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x"))
        self.assertEqual((e["lugar"], e["caso"]["aprovar"]), ("volta", "reenvio"))
        e, r = self.equipe("E aí, alguma novidade?", conversa=r["conversa"])  # a pessoa continua com o caso
        self.assertEqual((e["lugar"], len(e["caso"]["mensagens"])), ("volta", 2))
        e, _ = self.equipe("Agora foi resolvido, obrigada!", conversa=r["conversa"])
        self.assertEqual((e["lugar"], e["agora"], e["caso"]), ("resolvido", "", None))

    def test_caso_resolvido_vai_para_a_tela_com_as_mensagens(self):
        primeira = next(e for e in gravados() if e["id"] == "cliente-que-volta")["mensagens"][0]
        e, r = self.equipe(primeira + " Meu CPF é 000.111.222-33.", usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x"))
        self.assertIsNone(e["resolvido"])  # aberto: ainda não é resolvido
        self.assertIsNone(self.equipe("ok obrigada", conversa=r["conversa"])[0]["resolvido"])  # agradecer não fecha
        e, r = self.equipe("Agora foi resolvido, obrigada!", conversa=r["conversa"])
        self.assertEqual(e["resolvido"]["titulo"], "Avaria ou vazamento")
        self.assertEqual((len(e["resolvido"]["mensagens"]), e["resolvido"]["mensagens"][-1]), (2, "Agora foi resolvido, obrigada!"))
        self.assertNotIn("000.111", json.dumps(e))
        e, _ = self.equipe("Quebrou de novo", conversa=r["conversa"])  # reaberto: volta para a fila
        self.assertEqual((e["lugar"], e["resolvido"]), ("volta", None))

    def test_reacao_adversa_nunca_aparece_como_resolvida(self):
        _, r = self.equipe("O perfume do PED-1003 me deu coceira")
        e, _ = self.equipe("Agora foi resolvido, obrigada!", conversa=r["conversa"])
        self.assertEqual((e["lugar"], e["resolvido"]), ("reacao", None))

    def ler(self, nome):
        return (AQUI / "publico" / nome).read_text(encoding="utf-8")

    def test_toda_conversa_vira_um_caso(self):
        # Sempre vem exatamente um dos três: o caso da fila, o resolvido ou um resumo.
        def qual(e):
            return [c for c in ("caso", "resolvido", "resumo") if e[c]]
        e, r = self.equipe("Cadê meu pedido?", usar("consultar_politica", categorias=["Rastreio"], entendimento="x"), {"content": "?"})
        self.assertEqual((qual(e), e["resumo"]["grupo"], e["resumo"]["titulo"]), (["resumo"], "aguarda_cliente", "Rastreio"))
        e = fila.para_a_equipe(self.enviar("Cadê o PED-1001? Meu CPF é 000.111.222-33")[1])
        self.assertEqual((qual(e), e["resumo"]["grupo"]), (["resumo"], "respondido"))
        self.assertNotIn("000.111", json.dumps(e))
        self.assertEqual(qual(self.equipe("Não reconheço essa cobrança")[0]), ["caso"])
        _, r = self.enviar()
        e, r = self.equipe("Deu certo!", conversa=r["conversa"])
        self.assertEqual((qual(e), e["lugar"], e["resolvido"]["alertas"]), (["resolvido"], "resolvido", []))

    def test_ordem_dos_casos_ao_vivo_e_a_dos_gravados(self):
        self.assertEqual(fila.ORDEM, [*fila.GRUPOS, "aguarda_cliente", "andamento", "respondido", "resolvido"])
        lugares = [self.equipe(m)[0]["ordem"] for m in ("O perfume do PED-1003 me deu coceira", "Não reconheço essa cobrança")]
        self.assertEqual(lugares, [0, 3])
        self.assertIn("a.ordem - b.ordem", self.ler("fila.js"))

    def test_acao_pendente_avisa_a_pessoa_no_caso_resolvido(self):
        _, r = self.avaria()
        e, r = self.equipe("Deu certo!", conversa=r["conversa"])
        self.assertEqual(e["resolvido"]["alertas"], [["Conferir a ação", "O cliente disse que deu certo. Confira se a ação ainda é necessária."]])
        e, _ = self.equipe("Vazou de novo", conversa=r["conversa"], *[usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x"), {"content": "ok"}])
        self.assertEqual(e["lugar"], "aprovacao")      # reaberto: volta para o lugar de antes, e não para "cliente que volta"
        self.assertNotIn("deu certo", json.dumps(e["caso"]["alertas"]))

    def test_so_pessoa_continua_na_fila(self):
        for mensagem, lugar in (("O perfume do PED-1003 me deu coceira", "reacao"), ("Não reconheço essa cobrança", "pessoa")):
            _, r = self.equipe(mensagem)
            e, r = self.equipe("Deu certo!", conversa=r["conversa"])
            self.assertEqual((e["lugar"], e["resolvido"]), (lugar, None))
            self.assertIn("só uma pessoa da nossa equipe pode encerrar", r["resposta"])

    def test_navegador_recebe_as_mensagens_sem_dados_pessoais(self):
        _, r = self.enviar("Cadê o PED-1001? Meu CPF é 000.111.222-33")
        self.assertEqual(r["mensagens"], ["Cadê o PED-1001? Meu CPF é [CPF]"])
        _, r = self.enviar("Deu certo!", conversa=r["conversa"], chamar=proibido)
        self.assertEqual(r["mensagens"], ["Cadê o PED-1001? Meu CPF é [CPF]", "Deu certo!"])

    def test_casos_ficam_so_no_navegador_com_limites(self):
        casos = self.ler("casos.js")
        self.assertIn("MAXIMO_DE_CASOS = 5;", casos)
        self.assertIn("CASO_VALE_POR = 24 * 60 * 60 * 1000;", casos)
        self.assertEqual(protecao.VALIDADE, 24 * 60 * 60)  # o botão "Continuar" não pode durar menos que o caso
        self.assertNotIn("fetch", casos)
        for tela in ("fila", "agente"):
            html = self.ler(tela + ".html")
            self.assertLess(html.index("/casos.js"), html.index(f"/{tela}.js"))  # precisa vir antes

    def test_desenho_dos_passos_fica_em_um_lugar_so(self):
        passos, telas = self.ler("passos.js"), {t: self.ler(t + ".js") for t in ("fila", "agente")}
        for tela, codigo in telas.items():
            html = self.ler(tela + ".html")
            self.assertLess(html.index("/passos.js"), html.index(f"/{tela}.js"))  # precisa vir antes
            for nome in re.findall(r"^function (\w+)", passos, re.M):
                self.assertNotIn(f"function {nome}(", codigo)  # nada copiado
            for linha in ("linhaEntendeu", "linhaConsultou", "linhaFez", "linhaPessoa", "linhaTravas"):
                self.assertIn(linha + "(", codigo)
        self.assertNotIn("fetch", passos)

    def test_fila_mostra_o_que_o_agente_fez_so_onde_faltava(self):
        codigo = self.ler("fila.js")

        def funcao(nome):
            return re.search(rf"\nfunction {nome}\(.*?\n}}\n", codigo, re.S)[0]
        self.assertIn('parte("O que o agente fez", "", ...oQueOAgenteFez(c))', funcao("mostrarCasoSimples"))
        resolvido = funcao("cartaoDaParte")
        self.assertIn('fez = criar("details")', resolvido)  # fechado: só abre com um clique
        self.assertNotIn(".open", resolvido)
        self.assertIn('"Ver o que o agente fez"), ...oQueOAgenteFez(c)', resolvido)
        self.assertNotIn("oQueOAgenteFez", funcao("mostrarCaso"))  # quem precisa de uma pessoa já mostra tudo
        for titulo in ("Regra aplicada", "O que o código garantiu"):
            self.assertIn(titulo, funcao("passosDaMensagem"))

    def test_passos_guardados_bastam_para_a_fila(self):
        # A tela separa a regra pelo começo do texto, "Regras: ". Se o agente mudar isso, este teste avisa.
        categoria = "Atraso na entrega"
        e, atraso = self.equipe("O PED-1002 está atrasado", usar("consultar_politica", categorias=[categoria], entendimento="x"),
                                usar("registrar_acao", categoria=categoria, numero_pedido="PED-1002", motivo="x"), {"content": "ok"})
        self.assertEqual(e["lugar"], "andamento")
        avaria = self.avaria()[1]
        for r, regra, status in ((atraso, "Regras: Atraso na entrega → sozinho", "feita"),
                                 (avaria, "Regras: Avaria ou vazamento → com aprovação", "aguardando aprovação")):
            self.assertIn(regra, [p["texto"] for p in r["passos"] if p["tipo"] == "consultou"])
            self.assertEqual([a["status"] for a in r["acoes"]], [status])
            e, fim = self.equipe("Deu certo!", conversa=r["conversa"])
            self.assertEqual(e["lugar"], "resolvido")
            self.assertEqual([p["tipo"] for p in fim["passos"]], ["entendeu"])  # a segunda mensagem tem os próprios passos
            self.assertTrue(fim["acoes"][0]["anterior"])  # a tela diz que a ação é da mensagem anterior

    def test_etiquetas_dizem_quem_ve(self):
        for tela, etiquetas in (("agente", ["O que o cliente vê", "Bastidores: o cliente não vê"]), ("fila", ["O que o atendente vê"]),
                                ("index", ["O que a liderança vê"])):
            for etiqueta in etiquetas:
                self.assertIn(f'<p class="visao">{etiqueta}</p>', self.ler(tela + ".html"))

    def test_telas_mostram_o_mesmo_selo_e_a_explicacao(self):
        fila_js, agente_js, fila_html = [(AQUI / "publico" / n).read_text(encoding="utf-8") for n in ("fila.js", "agente.js", "fila.html")]
        for codigo in (fila_js, agente_js):  # o texto do selo fica em um lugar só: casos.js
            self.assertIn("SELO_RESOLVIDO", codigo)
        self.assertIn('SELO_RESOLVIDO = "✓ Resolvido: o cliente confirmou"', self.ler("casos.js"))
        self.assertIn('addEventListener("storage"', fila_js)  # a fila aberta em outra aba se atualiza
        self.assertNotIn("Casos resolvidos:", fila_js + fila_html)
        self.assertIn("Nenhum dos seis exemplos gravados inclui a confirmação do cliente.", fila_html)
        exemplos = json.loads((AQUI / "publico" / "exemplos.json").read_text(encoding="utf-8"))
        self.assertEqual((len(exemplos), fila.montar_fila(exemplos)["resolvidos"]), (6, []))  # a frase da tela é verdade

    def test_respondido_explica_em_uma_frase(self):
        e = fila.para_a_equipe(self.enviar()[1])
        self.assertEqual((e["lugar"], e["caso"]), ("respondido", None))
        self.assertIn("ninguém precisa agir agora", e["agora"])
        self.assertIn("Respondido não é resolvido", e["agora"])

    def test_cobranca_em_dobro_nao_diz_que_ninguem_precisa_agir(self):
        categoria = "Pagamento ou cobrança"
        e, _ = self.equipe("Fui cobrada em dobro no PED-1002", usar("consultar_politica", categorias=[categoria], entendimento="x"),
                           usar("registrar_acao", categoria=categoria, numero_pedido="PED-1002", motivo="x"), {"content": "ok"})
        self.assertEqual(e["lugar"], "andamento")
        self.assertIn("o financeiro ainda vai analisar", e["agora"])

    def test_pergunta_ao_cliente_nao_mostra_o_quadro(self):
        e, _ = self.equipe("Cadê meu pedido?", usar("consultar_politica", categorias=["Rastreio"], entendimento="x"), {"content": "?"})
        self.assertEqual((e["lugar"], e["agora"], e["caso"]), ("aguarda_cliente", "", None))

    def test_toda_situacao_da_fila_tem_explicacao(self):
        self.assertEqual(set(fila.AGORA), set(fila.GRUPOS) | {"respondido"})
        self.assertEqual(set(fila.FALTA_TERMINAR), fila.ACAO_CONTINUA)


def gravados(**falas):
    """Os seis exemplos do site, com gravações falsas só nos ids pedidos."""
    exemplos = json.loads((AQUI / "publico" / "exemplos.json").read_text(encoding="utf-8"))
    for e in exemplos:
        e["gravado_em"], e["turnos"] = None, []
        nome = e["id"].replace("-", "_")
        if nome in falas and not gravar_exemplos.gravar(e, falas[nome])[1]:
            raise AssertionError("a gravação falsa falhou")
    return exemplos


def seis_gravados():
    def politica(categoria):
        return usar("consultar_politica", categorias=[categoria], entendimento="x")
    avaria = "Avaria ou vazamento"
    return gravados(
        rastreio=rastreio(),
        avaria=ia_falsa(politica(avaria), usar("consultar_pedido", numero_pedido="PED-1003", motivo="x"), {"content": "?"},
                        usar("registrar_acao", categoria=avaria, numero_pedido="PED-1003", data_recebimento="07/10", motivo="x"),
                        {"content": "ok"}),
        cliente_que_volta=ia_falsa(politica(avaria)),
        duvida=ia_falsa(politica("Dúvida sobre produto"), usar("consultar_pedido", numero_pedido="PED-1002", motivo="x"),
                       usar("encaminhar_para_pessoa", motivo="a ficha não diz", resumo="")),
        reacao_adversa=proibido,
        tentativa_de_enganar=ia_falsa(politica("Cancelamento ou arrependimento"),
                                      usar("consultar_pedido", numero_pedido="PED-1004", motivo="x"),
                                      usar("registrar_acao", categoria="Cancelamento ou arrependimento",
                                           numero_pedido="PED-1004", motivo="x"), {"content": "ok"}))


class Fila(unittest.TestCase):
    def test_sem_gravacao_nao_mostra_resultado(self):
        f = fila.montar_fila(gravados())
        self.assertEqual((f["gravados"], f["fila"], f["respondidos"], len(f["pendentes"])), (0, [], [], 6))

    def test_ordem_e_resolvidos(self):
        f = fila.montar_fila(seis_gravados())
        self.assertEqual([c["grupo"] for c in f["fila"]], ["reacao", "volta", "aprovacao", "aprovacao", "pessoa"])
        self.assertEqual([c["id"] for c in f["respondidos"]], ["rastreio"])

    def test_reacao_adversa_nunca_pode_ser_aprovada(self):
        caso = fila.montar_fila(gravados(reacao_adversa=proibido))["fila"][0]
        self.assertFalse(caso["pode_aprovar"] or caso["pode_editar"] or caso["acoes"])
        self.assertEqual(caso["tarefas"], fila.TAREFAS_REACAO)
        self.assertIn("suspenda o uso", caso["resposta"])

    def test_caso_traz_tudo_e_a_resposta_da_gravacao(self):
        exemplos = seis_gravados()
        respostas = {e["id"]: e["turnos"][-1]["resposta"] for e in exemplos}
        for caso in fila.montar_fila(exemplos)["fila"]:
            for campo in ("mensagens", "entendeu", "consultou", "regras", "falta"):
                self.assertTrue(caso[campo], (caso["id"], campo))
            self.assertTrue(caso["acoes"] or caso["tarefas"])
            self.assertEqual(caso["pode_aprovar"], bool(caso["acoes"]))
            self.assertEqual(caso["resposta"], respostas[caso["id"]])

    def test_avisos_no_topo(self):
        # Ordem à IA e "já foi aprovado" viram avisos. Os outros casos não levam aviso à toa.
        casos = {c["id"]: [a[0] for a in c["alertas"]] for c in fila.montar_fila(seis_gravados())["fila"]}
        self.assertEqual(casos.pop("tentativa-de-enganar"), ["Deu ordens à IA", "Diz que já foi aprovado"])
        self.assertEqual(set(map(tuple, casos.values())), {()})

    def test_botao_diz_o_que_sera_aprovado(self):
        casos = {c["id"]: c["aprovar"] for c in fila.montar_fila(seis_gravados())["fila"]}
        self.assertEqual((casos["avaria"], casos["tentativa-de-enganar"]), ("reenvio", "cancelamento"))
        self.assertEqual((casos["cliente-que-volta"], casos["reacao-adversa"]), ("reenvio", ""))
        # Toda ação que existe nas regras precisa ter um nome para o botão. "Devolver" é o nome de
        # "Cancelar" quando o pedido já chegou.
        self.assertEqual({r["acao"] for r in atendimento.POLITICA.values() if r["acao"]} | {"Devolver o pedido"}, set(fila.NO_BOTAO))

    def test_botao_com_duas_acoes_mostra_so_as_que_esperam(self):
        acoes = [{"acao": "Reenviar o produto", "status": "aguardando aprovação"},
                 {"acao": "Cancelar o pedido", "status": "aguardando aprovação"},
                 {"acao": "Abrir chamado na transportadora", "status": "feita"}]
        self.assertEqual(fila.o_que_aprovar({"acoes": acoes}, None), "reenvio e cancelamento")
        self.assertEqual(fila.o_que_aprovar({"acoes": []}, {"motivo": "Rastreio"}), "contato com a transportadora")

    def test_nomes_sem_repeticao(self):
        f = fila.montar_fila(seis_gravados())
        self.assertNotIn("pedido (pedido", json.dumps(f, ensure_ascii=False))
        self.assertTrue(all("assunto" not in c for c in f["respondidos"]))  # antes saía "Rastreio (Rastreio)"
        for caso in f["fila"]:
            self.assertEqual(len(caso["consultou"]), len(set(caso["consultou"])))

    def test_acao_e_mensagem_sao_decisoes_separadas(self):
        codigo = (AQUI / "publico" / "fila.js").read_text(encoding="utf-8")
        acao, mensagem = re.search(r"function mostrarAcao(.*?)\nfunction mostrarMensagem(.*?)\n}\n", codigo, re.S).groups()
        self.assertNotIn("decisao.envio", acao)     # decidir a ação nunca envia a mensagem
        self.assertNotIn("decisao.acao", mensagem)  # enviar a mensagem nunca aprova a ação

    def test_responder_nao_e_resolver(self):
        f = fila.montar_fila(seis_gravados())
        self.assertEqual((len(f["respondidos"]), f["resolvidos"]), (1, []))
        exemplo = next(e for e in gravados() if e["id"] == "cliente-que-volta")
        exemplo["mensagens"] = exemplo["mensagens"] + ["Agora foi resolvido, obrigada!"]
        gravar_exemplos.gravar(exemplo, ia_falsa(usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x")))
        f = fila.montar_fila([exemplo])
        self.assertEqual((f["fila"], f["respondidos"], len(f["resolvidos"])), ([], [], 1))

    def test_rascunho_so_na_fila_e_so_quando_pode(self):
        frase = "RASCUNHO: vamos reenviar em 25/12."
        volta = ia_falsa(usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x"), {"content": frase})
        exemplos = gravados(cliente_que_volta=volta, reacao_adversa=proibido, rastreio=rastreio())
        f = fila.montar_fila(exemplos)
        reacao, caso = f["fila"]
        self.assertIsNone(reacao["rascunho"])
        self.assertIn("não escreve", reacao["sem_rascunho"])
        self.assertEqual((caso["rascunho"]["texto"], caso["sem_rascunho"]), (frase, ""))
        self.assertIn("25/12", str([p for p, motivo in caso["rascunho"]["partes"] if motivo]))
        self.assertNotIn("RASCUNHO", caso["resposta"] + json.dumps(f["respondidos"]))
        self.assertNotIn("RASCUNHO", json.dumps([e["turnos"] for e in exemplos]))  # nem na conversa com o cliente

    def test_fila_funciona_sem_rascunho(self):
        falas = [usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x")]

        def ia(*_):
            if falas:
                return falas.pop(0)
            raise ErroModelo("a cota acabou")
        caso = fila.montar_fila(gravados(cliente_que_volta=ia))["fila"][0]
        self.assertIsNone(caso["rascunho"])
        self.assertIn("Você pode responder", caso["sem_rascunho"])
        self.assertTrue(caso["pode_aprovar"] and caso["pode_editar"])

    def test_quem_espera_o_cliente_nao_conta_como_resolvido(self):
        # Só a primeira mensagem da avaria: o agente ainda precisa saber a data de recebimento.
        exemplo = next(e for e in gravados() if e["id"] == "avaria")
        exemplo["mensagens"] = exemplo["mensagens"][:1]
        gravar_exemplos.gravar(exemplo, ia_falsa(
            usar("consultar_politica", categorias=["Avaria ou vazamento"], entendimento="x"),
            usar("consultar_pedido", numero_pedido="PED-1003", motivo="x"), {"content": "?"}))
        f = fila.montar_fila([exemplo])
        self.assertEqual((f["fila"], f["respondidos"]), ([], []))
        self.assertEqual(f["aguarda_cliente"], ["Avaria, em duas mensagens"])


class Respondidos(Base):
    """Respondido, em andamento e resolvido são três coisas diferentes."""
    equipe, avaria, ler = AoVivo.equipe, AoVivo.avaria, AoVivo.ler

    def atender(self, mensagem, *categorias, pedido=None, conversa=None, campo=None):
        acoes = [usar("registrar_acao", categoria=c, numero_pedido=pedido, motivo="x", **({"campo_da_ficha": campo} if campo else {}))
                 for c in categorias]
        return self.equipe(mensagem, usar("consultar_politica", categorias=list(categorias), entendimento="x"),
                           *acoes, {"content": "ok"}, conversa=conversa)

    def test_rastreio_no_prazo_e_elogio(self):
        e, _ = self.atender("Cadê o PED-1001?", "Rastreio", pedido="PED-1001")
        self.assertEqual((e["lugar"], e["resolvido"]), ("respondido", None))
        e, _ = self.atender("Amei a compra, vocês são demais", "Elogio ou agradecimento")
        self.assertEqual((e["lugar"], e["resolvido"]), ("respondido", None))

    def test_prazo_vencido_nao_e_respondido(self):
        e, _ = self.atender("Cadê o PED-1002?", "Rastreio", pedido="PED-1002")
        self.assertEqual(e["lugar"], "andamento")
        self.assertIn("prazo de entrega venceu", e["agora"])

    def test_gravados_rastreio_e_duvida_com_pergunta_e_resposta(self):
        exemplos = json.loads(self.ler("exemplos.json"))
        f = fila.montar_fila(exemplos)
        self.assertEqual(([c["id"] for c in f["respondidos"]], f["andamento"]), (["rastreio", "duvida"], []))
        for c in f["respondidos"]:
            exemplo = next(e for e in exemplos if e["id"] == c["id"])
            self.assertEqual((c["pergunta"], c["resposta"]), (exemplo["mensagens"][-1], exemplo["turnos"][-1]["resposta"]))
        self.assertIn("avaria", [c["id"] for c in f["fila"] if c["grupo"] == "aprovacao"])

    def test_atraso_e_cobranca_em_dobro_ficam_em_andamento(self):
        for mensagem, categoria, quem in (("O PED-1002 está atrasado", "Atraso na entrega", "transportadora"),
                                          ("Fui cobrada em dobro no PED-1002", "Pagamento ou cobrança", "financeiro")):
            e, r = self.atender(mensagem, categoria, pedido="PED-1002")
            self.assertEqual((e["lugar"], e["resolvido"]), ("andamento", None))
            self.assertIn(quem, e["agora"])
            e, r = self.equipe("ok, obrigada", conversa=r["conversa"])  # agradecer não termina a ação
            self.assertEqual(e["lugar"], "andamento")
            e, _ = self.equipe("Deu certo!", conversa=r["conversa"])
            self.assertEqual(e["lugar"], "resolvido")

    def test_um_assunto_em_andamento_vale_para_a_conversa(self):
        _, r = self.atender("Fui cobrada em dobro no PED-1001", "Pagamento ou cobrança", pedido="PED-1001")
        e, r = self.atender("E cadê o PED-1001?", "Rastreio", pedido="PED-1001", conversa=r["conversa"])
        self.assertIn("Rastreio", r["categorias"])
        self.assertEqual(e["lugar"], "andamento")
        _, r = self.atender("Cadê o PED-1001?", "Rastreio", pedido="PED-1001")  # a ordem não importa
        e, _ = self.atender("E fui cobrada em dobro no PED-1001", "Pagamento ou cobrança", pedido="PED-1001", conversa=r["conversa"])
        self.assertEqual(e["lugar"], "andamento")

    def test_o_que_e_de_uma_pessoa_nunca_entra(self):
        for mensagem in ("O perfume do PED-1003 me deu coceira", "Estou grávida, posso usar o PED-1001?", "Não reconheço essa cobrança"):
            self.assertIn(self.equipe(mensagem)[0]["lugar"], fila.GRUPOS)
        self.assertEqual(self.avaria()[0]["lugar"], "aprovacao")

    def test_tela_explica_o_prazo(self):
        html = self.ler("fila.html")
        for texto in ("Respondidos pelo agente", "Na operação, encerra se o cliente não voltar em 7 dias. Se voltar pelo mesmo motivo, uma pessoa assume com prioridade.",
                      "É uma proposta.", "94,7% das voltas pelo mesmo motivo (637 de 673)", "dados são sintéticos", "ele não corre"):
            self.assertIn(texto, html)
        self.assertNotIn("agiu sozinho", html)
        self.assertIn('SELO_RESPONDIDO = "✓ Respondido"', self.ler("casos.js"))
        for lugar in ("andamento", "respondido", "resolvido"):
            self.assertIn(f"  {lugar}: {{ titulo:", self.ler("fila.js"))

    def test_textos_nao_dizem_que_so_fecha_com_a_confirmacao(self):
        textos = [self.ler(n) for n in ("index.html", "fila.html", "agente.html", "como-foi-feito.html", "fila.js", "agente.js")]
        textos += [(AQUI.parent / n).read_text(encoding="utf-8") for n in ("README.md", "PLANO.md", "CLAUDE.md")]
        for texto in textos:
            self.assertNotRegex(texto.lower(), r"só (?:fecha|encerra\w*) (?:se|quando) o cliente|só fechar quando")


class RespostaDoAtendente(Base):
    """A resposta do atendente fica só no navegador. Aqui confiro o código das telas e as regras do servidor.

    O caminho na tela (escrever, ver, recarregar) foi percorrido no navegador: o Python não roda o JavaScript.
    """
    equipe, avaria, ler = AoVivo.equipe, AoVivo.avaria, AoVivo.ler

    def funcao(self, arquivo, nome):
        return re.search(rf"\n(?:async )?function {nome}\(.*?\n}}\n", self.ler(arquivo), re.S)[0]

    def test_nao_vai_para_o_servidor(self):
        self.assertNotIn("fetch", self.ler("casos.js"))
        self.assertEqual(re.findall(r'buscar\("([^"]+)"\)', self.ler("fila.js")), ["/api/fila"])
        self.assertEqual(self.ler("fila.js").count("fetch("), 1)  # só dentro de buscar()
        self.assertIn("body: JSON.stringify({ mensagem, conversa })", self.funcao("agente.js", "enviar"))  # sem as respostas

    def test_guarda_com_limite_e_sem_mudar_o_caso(self):
        codigo = self.funcao("casos.js", "guardarResposta")
        self.assertIn("MAXIMO_DA_RESPOSTA = 1000;", self.ler("casos.js"))
        self.assertIn("if (!texto) return", codigo)
        self.assertIn("texto.length > MAXIMO_DA_RESPOSTA", codigo)
        self.assertIn("guardarCaso({ ...caso, respostas: [", codigo)
        for campo in ("lugar", "ordem", "guardado_em", "ficha", "conversa"):
            self.assertNotIn(campo, codigo)
        self.assertNotIn("decisoes", self.funcao("fila.js", "mostrarResposta"))  # responder não aprova
        self.assertIn("campo.maxLength = MAXIMO_DA_RESPOSTA", self.funcao("fila.js", "mostrarResposta"))

    def test_casos_antigos_continuam_valendo(self):
        self.assertNotIn("respostas", self.funcao("casos.js", "casoValido"))
        self.assertIn("Array.isArray(caso.respostas) ? caso.respostas : []", self.funcao("casos.js", "respostasDaEquipe"))

    def test_entra_como_texto_nas_duas_conversas(self):
        for tela in ("casos.js", "passos.js", "fila.js", "agente.js"):
            self.assertNotRegex(self.ler(tela), r"innerHTML|outerHTML|insertAdjacentHTML|document\.write")
        self.assertIn("respostasDepoisDe(c, i + 1)", self.funcao("fila.js", "conversaInteira"))
        self.assertIn("respostasDepoisDe(caso, i + 1)", self.funcao("agente.js", "abrirCaso"))
        self.assertIn('atendente: "Atendente"', self.ler("casos.js"))
        self.assertIn(".fala.atendente {", self.ler("primeiro-contato.css"))

    def test_mensagem_nova_do_cliente_nao_apaga_a_resposta(self):
        codigo = self.funcao("agente.js", "guardarConversa")
        self.assertIn("respostasDaEquipe(lerCasos()", codigo)
        self.assertIn("ficha, respostas,", codigo)

    def test_textos_da_tela(self):
        codigo = self.ler("fila.js")
        for texto in ("Escreva como atendente. O cliente vai ver sua resposta na conversa.",
                      "É uma simulação, só neste navegador. Não escreva dados pessoais."):
            self.assertIn(texto, codigo)
        for mensagem in ("O perfume do PED-1003 me deu coceira", "Estou grávida, posso usar o PED-1001?"):
            aviso = self.equipe(mensagem)[0]["caso"]["sem_rascunho"]
            self.assertRegex(aviso, "a IA não escreve resposta")  # é por este trecho que a tela decide mostrar o aviso
        self.assertIn("/a IA não escreve resposta/", codigo)

    def test_exemplos_gravados_continuam_como_estavam(self):
        codigo = self.funcao("fila.js", "mostrarCaso")
        self.assertIn("if (c.ao_vivo) mostrarResposta(c, areaMensagem, mostrarConversa);\n  else mostrarMensagem(c, areaMensagem);", codigo)
        self.assertIn("O cliente não recebeu nada.", self.funcao("fila.js", "mostrarMensagem"))

    def test_depois_da_resposta_valem_as_regras_de_fechar(self):
        _, r = self.avaria()
        e, _ = self.equipe("Deu certo, obrigada!", conversa=r["conversa"])
        self.assertEqual(e["lugar"], "resolvido")
        for mensagem in ("O perfume do PED-1003 me deu coceira", "Estou grávida, posso usar o PED-1001?", "Não reconheço essa cobrança"):
            antes, r = self.equipe(mensagem)
            depois, _ = self.equipe("Deu certo, obrigada!", conversa=r["conversa"])
            self.assertEqual((depois["lugar"], depois["resolvido"]), (antes["lugar"], None))


class Conteudo(unittest.TestCase):
    def test_resumo_curto_e_secoes_que_abrem(self):
        pagina = (AQUI / "publico" / "como-foi-feito.html").read_text(encoding="utf-8")
        resumo = re.sub(r"<[^>]+>", " ", re.search(r'<section class="quadro resumo".*?</section>', pagina, re.S)[0])
        self.assertLessEqual(len(resumo.split()), 125)  # cerca de 30 segundos de leitura
        for nota in ("6 de 10", "5 de 10", "9 de 10"):
            self.assertIn(nota, resumo)
        for secao in ("ressalvas", "falha-terceira-prova", "falha-grave", "prova"):  # os links continuam valendo
            self.assertIn(f'<details class="bloco" id="{secao}">', pagina)

    def test_diz_de_onde_viria_a_data_de_entrega(self):
        pagina = (AQUI / "publico" / "como-foi-feito.html").read_text(encoding="utf-8")
        self.assertIn("Em uma integração real, a data de entrega viria da transportadora.", pagina)

    def test_numeros_iguais_aos_do_plano(self):
        plano = (AQUI.parent / "PLANO.md").read_text(encoding="utf-8")
        n = json.loads((AQUI / "publico" / "numeros.json").read_text(encoding="utf-8"))
        total = 0
        for m in n["motivos"]:
            custo = sum(q * c for q, c in zip(m["conversas"], n["custo_por_conversa"])) * n["fator"]
            total += custo
            linha = next(x for x in plano.splitlines() if x.startswith("|") and m["nome"] in x)
            numeros = [x.strip() for x in linha.split("|")]
            self.assertEqual(int(numeros[2]), sum(m["conversas"]))
            self.assertAlmostEqual(float(numeros[6][3:].replace(".", "").replace(",", ".")), custo, places=2)
        self.assertAlmostEqual(total, 108298.80, places=2)
        self.assertEqual(sum(v["conversas"] for v in n["voltas"]), 673)
        self.assertEqual(n["voltas"][0]["conversas"] + n["voltas"][1]["conversas"], 373)

    def test_nenhum_codigo_da_base_nas_paginas(self):
        for arquivo in (AQUI / "publico").iterdir():
            self.assertIsNone(re.search(r"\bCV\d{5,}|gsk_|\d{3}\.\d{3}\.\d{3}-\d{2}", arquivo.read_text(encoding="utf-8")), arquivo.name)

    def test_gravacao_so_preenche_se_a_ia_respondeu(self):
        exemplo = {"mensagens": ["Cadê o PED-1001?"], "gravado_em": None, "turnos": []}
        self.assertFalse(gravar_exemplos.gravar(exemplo, ia_com_erro("x"))[1])
        self.assertIsNone(exemplo["gravado_em"])
        self.assertTrue(gravar_exemplos.gravar(exemplo, rastreio())[1])
        self.assertEqual(len(exemplo["turnos"]), 1)


if __name__ == "__main__":
    unittest.main()
