"""Testa a versão 4.3, SEM usar o Groq: só textos. A data no futuro é explicada, e pedido entregue se devolve.

As decisões não podem mudar: por isso, cada teste confere também a ação, o nível ou o encaminhamento.
Rodar:  python testes/testar_versao43.py
"""
import unittest
from datetime import date
from unittest import mock

from testar_memoria import conversar, registrar
from testar_travas import falar, modelo_falso, politica

from agente import pedidos, rascunho, textos
from agente.agente import MAX_REPETICOES

AVARIA, TROCA, CANCELAR = "Avaria ou vazamento", "Insatisfação, troca ou devolução", "Cancelamento ou arrependimento"
AINDA_NAO_CHEGOU = ("Nesta demonstração, hoje é 10/10/2026, então 15/10/2026 ainda não chegou. "
                    "Em que dia você recebeu o produto?")


def primeira(mensagem, categoria, numero="PED-1003"):
    return mensagem, modelo_falso(politica(categoria), registrar(categoria, numero), falar("ok"))


def depois(mensagem, categoria, numero="PED-1003"):
    return mensagem, modelo_falso(registrar(categoria, numero), falar("ok"))


class DataNoFuturo(unittest.TestCase):
    def perguntou(self, r):
        self.assertEqual((r["acoes"], r["encaminhamento"]), ([], None))  # a data no futuro continua sem valer

    def test_na_primeira_mensagem(self):
        for texto, categoria in (("O PED-1003 vazou. Recebi em 15/10, segue a foto.", AVARIA),
                                 ("Não gostei do PED-1003 e quero trocar. Recebi em 15 de outubro.", TROCA),
                                 ("Me arrependi do PED-1003. Recebi em 15/10/2026.", CANCELAR)):
            r = conversar(primeira(texto, categoria))
            self.perguntou(r)
            self.assertTrue(r["resposta"].endswith(AINDA_NAO_CHEGOU), r["resposta"])

    def test_na_resposta_a_pergunta_e_depois_com_a_data_certa(self):
        turnos = [primeira("O PED-1003 vazou, segue a foto.", AVARIA), depois("15/10", AVARIA)]
        r = conversar(*turnos)
        self.perguntou(r)
        self.assertEqual(r["resposta"], AINDA_NAO_CHEGOU)
        turnos = [primeira("O PED-1003 vazou, segue a foto.", AVARIA), depois("15/10", AVARIA), depois("Errei, foi 08/10", AVARIA)]
        self.assertEqual([a["status"] for a in conversar(*turnos)["acoes"]], ["aguardando aprovação"])

    def test_insistir_na_data_continua_levando_a_uma_pessoa(self):
        turnos = [primeira("O PED-1003 vazou, segue a foto. Recebi em 15/10.", AVARIA)]
        turnos += [depois("Foi 15/10", AVARIA)] * MAX_REPETICOES
        r = conversar(*turnos)
        self.assertTrue(r["encaminhamento"])
        self.assertEqual(r["acoes"], [])

    def test_hoje_e_passado_nao_mostram_a_frase(self):
        for data in ("10/10", "08/10"):
            r = conversar(primeira(f"O PED-1003 vazou. Recebi em {data}, segue a foto.", AVARIA))
            self.assertEqual(len(r["acoes"]), 1)
            self.assertNotIn("ainda não chegou", r["resposta"])

    def test_data_que_nao_e_de_recebimento_nao_mostra_a_frase(self):
        for texto in ("O PED-1003 vazou, segue a foto. O prazo era 15/10.", "O PED-1003 vazou, segue a foto. Recebi em 15/10 ou 16/10."):
            r = conversar(primeira(texto, AVARIA))
            self.perguntou(r)
            self.assertIn(textos.DATA_COM_DUVIDA, r["resposta"])

    def test_a_data_de_hoje_vem_do_codigo(self):
        with mock.patch.object(textos, "HOJE", date(2030, 1, 2)):
            self.assertIn("hoje é 02/01/2030, então 03/01/2030 ainda", textos.data_no_futuro(date(2030, 1, 3)))
        self.assertIs(textos.HOJE, pedidos.HOJE)


class Devolucao(unittest.TestCase):
    def test_pedido_entregue_fala_em_devolver_desde_a_pergunta(self):
        r = conversar(primeira("Quero cancelar o PED-1003", CANCELAR))
        self.assertTrue(r["resposta"].startswith("Entendi que você quer devolver o pedido PED-1003. Em que dia você recebeu"))
        self.assertEqual(r["acoes"], [])

    def test_acao_registrada(self):
        r = conversar(primeira("Me arrependi do PED-1003. Recebi em 08/10.", CANCELAR))
        self.assertEqual([(a["categoria"], a["acao"], a["pedido"], a["status"]) for a in r["acoes"]],
                         [(CANCELAR, "Devolver o pedido", "PED-1003", "aguardando aprovação")])
        self.assertEqual(r["nivel"], "com aprovação")
        self.assertEqual(r["resposta"], "Entendi que você quer devolver o pedido PED-1003. Já passei isso para a equipe. "
                                        "Uma pessoa precisa confirmar a devolução, então nada mudou ainda.")
        self.assertNotIn("não chegou", r["acoes"][0]["conferir"])

    def test_pedido_que_nao_chegou_continua_cancelar(self):
        for numero in ("PED-1004", "PED-1001"):
            r = conversar(primeira(f"Me arrependi, quero cancelar o {numero}", CANCELAR, numero))
            self.assertEqual([(a["acao"], a["status"]) for a in r["acoes"]], [("Cancelar o pedido", "aguardando aprovação")])
            self.assertEqual(r["resposta"], f"Entendi que você quer cancelar o pedido {numero}. Já passei isso para a equipe. "
                                            "Uma pessoa precisa confirmar, então ele ainda não foi cancelado.")

    def test_sistema_diz_entregue_mas_cliente_diz_que_nao_chegou(self):
        r = conversar(primeira("O PED-1003 ainda não chegou, quero cancelar", CANCELAR))
        self.assertIn("quer cancelar o pedido PED-1003", r["resposta"])
        self.assertNotIn("devolver", r["resposta"])
        for texto in ("não recebi", "nunca chegou", "não me entregaram", "não foi entregue"):
            self.assertTrue(textos.diz_que_nao_chegou(texto), texto)
        for texto in ("não gostei do que recebi", "chegou e não gostei", "recebi ontem"):
            self.assertFalse(textos.diz_que_nao_chegou(texto), texto)

    def test_fora_do_prazo_continua_indo_para_uma_pessoa(self):
        r = conversar(primeira("Me arrependi do PED-1003. Recebi em 30/09.", CANCELAR))
        self.assertEqual(r["acoes"], [])
        self.assertIn("prazo de 7 dias", r["encaminhamento"]["motivo"])

    def test_rascunho_recebe_o_nome_certo(self):
        recebido = []
        r = conversar(primeira("Me arrependi do PED-1003. Recebi em 08/10.", CANCELAR))
        rascunho.escrever(r, lambda dialogo, _: recebido.append(dialogo[1]["content"]) or falar("Oi!"))
        self.assertIn('"acoes_esperando_uma_pessoa": ["Devolver o pedido"]', recebido[0])


if __name__ == "__main__":
    unittest.main()
