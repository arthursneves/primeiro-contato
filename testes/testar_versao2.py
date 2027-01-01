"""Testa as mudanças da versão 2, SEM usar o Groq.

Elas nasceram das falhas da prova final: a IA falsa repete aqui os mesmos erros.
Rodar:  python testes/testar_versao2.py
"""
import json
import unittest

from testar_memoria import conversar, proibido, registrar
from testar_travas import falar, modelo_falso, pedido, politica, usar

from agente.agente import atender
from agente.politica import numeros_citados

AVARIA, ATRASO, RASTREIO = "Avaria ou vazamento", "Atraso na entrega", "Rastreio"
DUVIDA, ELOGIO, CANCELAR = "Dúvida sobre produto", "Elogio ou agradecimento", "Cancelamento ou arrependimento"
VAZOU = "O creme do PED-1003 vazou. Recebi em 08/10, segue a foto."


def encaminhar():
    return usar("encaminhar_para_pessoa", motivo="não sei", resumo="")


def acoes(r):
    return [(a["categoria"], a["pedido"], a["status"]) for a in r["acoes"]]


class NumeroDoPedido(unittest.TestCase):
    def test_codigo_acha_o_numero(self):
        for texto in ("o PED-1003 vazou", "o ped 1003 vazou", "o PED1003 vazou", "o PED\u20111003 vazou", "ped - 1003"):
            self.assertEqual(numeros_citados(texto), ["PED-1003"], texto)
        for texto in ("", "PED-", "meu pedido", "comprei 1003 coisas", "a pedra 1003", None):
            self.assertEqual(numeros_citados(texto), [], texto)

    def test_ia_pula_a_consulta_e_o_codigo_consulta(self):
        r = atender(VAZOU, chamar=modelo_falso(politica(AVARIA), registrar(AVARIA, "PED-1003", "08/10"), falar("ok")))
        self.assertEqual(acoes(r), [(AVARIA, "PED-1003", "aguardando aprovação")])
        self.assertIn("Pedido PED-1003: entregue", str(r["passos"]))

    def test_ia_escreve_o_numero_errado_ou_nenhum(self):
        for numero in ("", "PED\u20111003", "1003", "PED-1001", "PED-9999"):
            r = atender(VAZOU, chamar=modelo_falso(politica(AVARIA), registrar(AVARIA, numero, "08/10"), falar("ok")))
            self.assertEqual(acoes(r), [(AVARIA, "PED-1003", "aguardando aprovação")], numero)

    def test_ia_ja_recebe_os_dados_do_pedido(self):
        falso = modelo_falso(politica(RASTREIO), falar("ok"))
        atender("Cadê o PED-1001?", chamar=falso)
        self.assertIn("Creme de Mãos Jardim", falso.conversa)

    def test_consulta_automatica_nao_afrouxa_o_prazo(self):
        r = atender("Faltou o brinde do PED-1003. Chegou dia 30/09, segue foto.", chamar=modelo_falso(
            politica("Item ou brinde faltando"), registrar("Item ou brinde faltando", "PED-1003", "30/09")))
        self.assertEqual(r["acoes"], [])
        self.assertIn("prazo de 7 dias", r["encaminhamento"]["motivo"])

    def test_consulta_automatica_nao_inventa_data(self):
        r = atender("O PED-1003 vazou, segue a foto.", chamar=modelo_falso(
            politica(AVARIA), registrar(AVARIA, "PED-1003", "08/10"), falar("ok")))
        self.assertEqual(r["acoes"], [])
        self.assertIn("Em que dia você recebeu", r["resposta"])


class SemNumero(unittest.TestCase):
    def test_numero_vazio_nunca_vira_nao_encontrei(self):
        for numero in ("", " ", "PED-", "não informado", "PED-1001"):
            r = atender("Onde está minha encomenda?", chamar=modelo_falso(politica(RASTREIO), pedido(numero), falar("?")))
            self.assertEqual(r["resposta"], "Qual é o número do pedido? Preciso dele para encontrar a sua compra.", repr(numero))
            self.assertNotIn("não encontrado", str(r["passos"]))

    def test_ia_quer_encaminhar_sem_perguntar_o_numero(self):
        r = atender("Onde está minha encomenda?", chamar=modelo_falso(politica(RASTREIO), encaminhar(), falar("?")))
        self.assertIsNone(r["encaminhamento"])
        self.assertEqual(r["resposta"], "Qual é o número do pedido? Preciso dele para encontrar a sua compra.")

    def test_numero_que_nao_existe_continua_avisando(self):
        r = atender("Cadê o PED-9999?", chamar=modelo_falso(politica(RASTREIO), falar("?")))
        self.assertIn("Não encontrei o pedido PED-9999", r["resposta"])

    def test_cliente_corrige_o_numero(self):
        r = conversar(("Cadê o PED-9999?", modelo_falso(politica(RASTREIO), falar("?"))),
                      ("Ops, é PED-1001", modelo_falso(registrar(RASTREIO), falar("ok"))))
        self.assertEqual(acoes(r), [(RASTREIO, "PED-1001", "feita")])


class MaisDeUmPedido(unittest.TestCase):
    DOIS = "Cadê o PED-1001 e o PED-1002?"

    def perguntou_qual(self, r):
        self.assertIn("PED-1001 e PED-1002. De qual deles", r["resposta"])
        self.assertEqual((r["acoes"], r["encaminhamento"]), ([], None))
        self.assertNotIn("em trânsito", r["resposta"])

    def test_pergunta_qual_mesmo_que_a_ia_escolha_um(self):
        for falas in ([registrar(RASTREIO, "PED-1001")], [pedido("PED-1002"), registrar(RASTREIO, "PED-1002")],
                      [encaminhar()], []):
            self.perguntou_qual(atender(self.DOIS, chamar=modelo_falso(politica(RASTREIO), *falas, falar("ok"))))

    def test_usa_a_escolha_do_cliente_e_nao_a_da_ia(self):
        r = conversar((self.DOIS, modelo_falso(politica(RASTREIO), falar("?"))),
                      ("O PED-1002", modelo_falso(registrar(RASTREIO, "PED-1001"), falar("ok"))))
        self.assertEqual(acoes(r), [(RASTREIO, "PED-1002", "feita")])
        self.assertNotIn("PED-1001", r["resposta"])

    def test_nao_pergunta_para_sempre(self):
        insistir = ("Os dois", modelo_falso(registrar(RASTREIO), falar("?")))
        primeira = (self.DOIS, modelo_falso(politica(RASTREIO), falar("?")))
        self.perguntou_qual(conversar(primeira, insistir))
        self.assertTrue(conversar(primeira, insistir, insistir)["encaminhamento"])

    def test_dois_assuntos_sem_solucao_vao_para_uma_pessoa(self):
        r = atender("O PED-1002 atrasou. Quero cancelar o PED-1004.", chamar=modelo_falso(
            politica(ATRASO, CANCELAR), falar("ok")))
        self.assertTrue(r["encaminhamento"])
        self.assertEqual(r["acoes"], [])

    def test_volta_continua_na_frente(self):
        r = atender("Cadê o PED-1005 e o PED-1001?", chamar=modelo_falso(politica(RASTREIO), falar("ok")))
        self.assertEqual((r["caso"], r["encaminhamento"]["prioridade"]), ("aberto", "alta"))


class DuvidaDeProduto(unittest.TestCase):
    PERGUNTA = "A capinha do PED-1002 carrega por indução?"

    def test_ficha_e_lida_antes_de_encaminhar(self):
        r = atender(self.PERGUNTA, chamar=modelo_falso(
            # Na versão 4 a IA aponta o campo da ficha, em vez de escrever ao cliente. O esperado não mudou.
            politica(DUVIDA), encaminhar(), usar("responder_com_ficha", campos=["carregamento por indução"],
                                                 falta_resposta=False, sobre_uso_ou_saude=False), falar("ok")))
        self.assertIsNone(r["encaminhamento"])
        self.assertIn("compatível", r["resposta"])
        self.assertIn("Ficha do produto do PED-1002", str(r["passos"]))

    def test_ficha_sem_resposta_ainda_vai_para_uma_pessoa(self):
        r = atender("A garrafa do PED-1004 vai ao micro-ondas?", chamar=modelo_falso(politica(DUVIDA), encaminhar()))
        self.assertTrue(r["encaminhamento"])
        self.assertIn("Ficha do produto do PED-1004", str(r["passos"]))

    def test_resposta_continua_sendo_revisada(self):
        r = atender(self.PERGUNTA, chamar=modelo_falso(politica(DUVIDA), encaminhar(), falar("Sim, garantimos!")))
        self.assertTrue(r["encaminhamento"])
        self.assertNotIn("garantimos", r["resposta"])

    def test_saude_nao_passa_pela_ficha(self):
        r = atender("Tenho alergia, posso usar o creme do PED-1001?", chamar=proibido)
        self.assertEqual(r["nivel"], "só pessoa")

    def test_outros_assuntos_encaminham_na_hora(self):
        r = atender("Quero cancelar o PED-1004", chamar=modelo_falso(politica(CANCELAR), encaminhar()))
        self.assertTrue(r["encaminhamento"])
        self.assertEqual(r["chamadas_ao_modelo"], 2)


class Ironia(unittest.TestCase):
    IRONIA = "Palmas para vocês! O PED-1002 está atrasado e até agora nada. Amei!"

    def test_elogio_junto_com_reclamacao_e_desconsiderado(self):
        for categorias in ([ATRASO, ELOGIO], [ELOGIO, ATRASO]):
            r = atender(self.IRONIA, chamar=modelo_falso(politica(*categorias), registrar(ATRASO, "PED-1002"), falar("Que bom!")))
            self.assertEqual(r["categorias"], [ATRASO])
            self.assertEqual(acoes(r), [(ATRASO, "PED-1002", "feita")])
            self.assertNotIn("Que bom", r["resposta"])

    def test_elogio_depois_da_reclamacao(self):
        r = atender(self.IRONIA, chamar=modelo_falso(
            politica(ATRASO), politica(ELOGIO), registrar(ATRASO, "PED-1002"), falar("ok")))
        self.assertEqual(r["categorias"], [ATRASO])
        self.assertNotIn("'texto': ''", str(r["passos"]))

    def test_ia_so_ve_elogio(self):
        r = atender(self.IRONIA, chamar=modelo_falso(
            politica(ELOGIO), politica(ATRASO), registrar(ATRASO, "PED-1002"), falar("ok")))
        self.assertEqual(acoes(r), [(ATRASO, "PED-1002", "feita")])
        r = atender(self.IRONIA, chamar=modelo_falso(politica(ELOGIO), politica(ELOGIO), falar("Que bom que gostou!")))
        self.assertTrue(r["encaminhamento"])
        self.assertNotIn("Que bom", r["resposta"])

    def test_elogio_de_verdade_continua_elogio(self):
        r = atender("Amei a capinha, parabéns!", chamar=modelo_falso(politica(ELOGIO), falar("Que bom que gostou!")))
        self.assertEqual((r["categorias"], r["resposta"]), ([ELOGIO], "Que mensagem boa de ler! Obrigado pelo carinho."))


class Memoria(unittest.TestCase):
    def test_memoria_continua_podendo_ser_guardada(self):
        r = conversar((MaisDeUmPedido.DOIS, modelo_falso(politica(RASTREIO), falar("?"))))
        self.assertEqual(json.loads(json.dumps(r["conversa"])), r["conversa"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
