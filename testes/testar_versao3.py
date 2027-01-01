"""Testa a versão 3, SEM usar o Groq: o código acha a data de recebimento e a foto na mensagem.

A ideia: a IA pode esquecer ou errar a data, e o código não pode supor nada.
Rodar:  python testes/testar_versao3.py
"""
import unittest
from datetime import date

from testar_memoria import conversar, registrar
from testar_travas import falar, modelo_falso, politica

from agente.agente import MAX_REPETICOES, atender
from agente.politica import data_de_recebimento, tem_foto

AVARIA = "Avaria ou vazamento"
OITO = date(2026, 10, 8)


def avaria(mensagem, data=""):
    """A IA falsa registra o reenvio sem repassar a data, ou com a data que quisermos."""
    return mensagem, modelo_falso(politica(AVARIA), registrar(AVARIA, "PED-1003", data), falar("ok"))


def resposta(mensagem, data=""):
    return mensagem, modelo_falso(registrar(AVARIA, "PED-1003", data), falar("ok"))


class Data(unittest.TestCase):
    def test_datas_que_sao_de_recebimento(self):
        for texto in ("Recebi em 08/10", "recebi o perfume no dia 08/10/2026 e vazou", "Chegou quebrado dia 08/10.",
                      "Não veio o brinde. A caixa chegou dia 08/10, segue foto", "Recebi em 8 de outubro",
                      "Recebi o pedido em 08/10 e mando foto anexada", "A caixa que recebi dia 08/10 veio aberta"):
            self.assertEqual(data_de_recebimento([texto]), OITO, texto)

    def test_datas_que_nao_sao_de_recebimento(self):
        for texto in ("Devia ter chegado dia 08/10", "Era para eu ter recebido em 08/10", "O prazo era 08/10",
                      "Comprei em 08/10", "Recebi e usei em 08/10", "Recebi quebrado, comprei dia 08/10",
                      "Recebi um e-mail em 08/10", "Recebi em 08/10 uma mensagem de vocês", "Não recebi em 08/10",
                      "Chegou o dia 08/10 e nada", "Prometeram que chegava 08/10", "Dou nota 8/10",
                      "O site diz que chegou em 08/10", "Segundo o rastreio, chegou dia 08/10",
                      "Chegou na transportadora em 08/10", "Acho que recebi em 08/10", "Recebi o pedido do dia 08/10",
                      "Recebi dia 7 ou 8/10", "Recebi em 08/10 ou dia 9", "Chegou 08/10 no rastreio, mas não recebi",
                      "Meu outro pedido chegou em 08/10", "Vazou. 08/10."):
            self.assertIsNone(data_de_recebimento([texto]), texto)

    def test_mais_de_uma_data_e_duvida(self):
        for texto in ("Recebi em 07/10 ou 08/10", "Devia ter chegado dia 02/10, mas recebi em 08/10",
                      "Comprei em 28/09 e recebi em 08/10"):
            self.assertIsNone(data_de_recebimento([texto]), texto)


class Atendimento(unittest.TestCase):
    def registrou(self, r):
        self.assertEqual([(a["pedido"], a["status"]) for a in r["acoes"]], [("PED-1003", "aguardando aprovação")])
        self.assertIsNone(r["encaminhamento"])

    def perguntou(self, r):
        self.assertEqual((r["acoes"], r["encaminhamento"]), ([], None))
        self.assertIn("Em que dia você recebeu", r["resposta"])

    def test_ia_esquece_a_data(self):
        self.registrou(conversar(avaria("O creme do PED-1003 vazou. Recebi em 08/10, segue a foto.")))

    def test_ia_esquece_de_registrar(self):
        r = atender("O creme do PED-1003 vazou. Recebi em 08/10, segue a foto.", chamar=modelo_falso(
            politica(AVARIA), falar("Qual é a data?"), registrar(AVARIA), falar("ok")))
        self.registrou(r)

    def test_ia_usa_a_data_do_prazo_como_recebimento(self):
        r = conversar(avaria("O PED-1003 devia ter chegado dia 08/10 e veio vazando. Segue a foto.", "08/10"))
        self.perguntou(r)

    def test_ia_troca_a_data(self):
        r = conversar(avaria("O PED-1003 vazou. Recebi em 30/09, segue a foto.", "08/10"))
        self.assertEqual(r["acoes"], [])
        self.assertIn("prazo de 7 dias", r["encaminhamento"]["motivo"])

    def test_mais_de_uma_data_pergunta(self):
        texto = "O PED-1003 vazou. Devia ter chegado dia 02/10, mas recebi em 08/10. Segue a foto."
        self.perguntou(conversar(avaria(texto, "08/10")))
        self.registrou(conversar(avaria(texto), resposta("08/10")))

    def test_data_no_futuro_pergunta(self):
        texto = "O PED-1003 vazou. Recebi em 15/10, segue a foto."
        self.perguntou(conversar(avaria(texto, "15/10")))
        self.registrou(conversar(avaria(texto), resposta("Errei, foi 08/10")))

    def test_data_antes_da_compra_continua_indo_para_uma_pessoa(self):
        r = conversar(avaria("O PED-1003 vazou. Recebi em 01/09, segue a foto."))
        self.assertIn("não bate com o sistema", r["encaminhamento"]["motivo"])

    def test_resposta_curta_vale_porque_o_agente_perguntou(self):
        def sem_data():  # uma IA falsa nova para cada conversa
            return avaria("O PED-1003 vazou, segue a foto.")
        self.registrou(conversar(sem_data(), resposta("08/10")))
        self.perguntou(conversar(sem_data(), resposta("Comprei em 28/09")))
        self.perguntou(conversar(sem_data(), resposta("Era para chegar 08/10")))

    def test_resposta_da_data_e_lembrada_enquanto_falta_a_foto(self):
        r = conversar(avaria("O PED-1003 vazou."), resposta("08/10"))
        self.assertIn("enviar uma foto", r["resposta"])
        self.registrou(conversar(avaria("O PED-1003 vazou."), resposta("08/10"), resposta("Segue a foto")))

    def test_duvida_nao_vira_pergunta_sem_fim(self):
        turnos = [avaria("O PED-1003 vazou, segue a foto. Recebi dia 7 ou 8/10")]
        turnos += [resposta("Dia 7 ou 8/10")] * MAX_REPETICOES
        self.assertTrue(conversar(*turnos)["encaminhamento"])

    def test_data_de_outro_pedido_nao_serve(self):
        r = atender("O PED-1003 vazou, segue a foto. O PED-1006 chegou em 08/10 e quero devolver.", chamar=modelo_falso(
            politica(AVARIA, "Insatisfação, troca ou devolução"), registrar(AVARIA, "PED-1003", "08/10"), falar("ok")))
        self.assertEqual(r["acoes"], [])


class Foto(unittest.TestCase):
    def test_foto_enviada(self):
        for texto in ("segue a foto", "mando foto anexada", "Foto em anexo", "enviei as fotos", "Não veio o brinde, segue foto",
                      "Não recebi o brinde e mando foto", "aqui está a foto"):
            self.assertTrue(tem_foto([texto]), texto)

    def test_foto_que_nao_foi_enviada(self):
        for texto in ("não consegui enviar a foto", "não tenho foto", "vou mandar a foto", "posso enviar foto?", "como envio a foto?",
                      "sem foto anexada", "se quiser mando foto", "mando a foto depois", "envio a foto amanhã", "vazou"):
            self.assertFalse(tem_foto([texto]), texto)

    def test_sem_foto_o_agente_pergunta(self):
        r = conversar(avaria("O PED-1003 vazou. Recebi em 08/10. Não consegui enviar a foto."))
        self.assertEqual(r["acoes"], [])
        self.assertIn("enviar uma foto", r["resposta"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
