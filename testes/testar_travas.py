"""Testa as travas do código SEM usar o Groq (não precisa de chave).

Um "modelo falso" faz de propósito o que não deveria. O código precisa impedir.
Rodar:  python testes/testar_travas.py
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agente.agente import MAX_PASSOS, atender  # noqa: E402
from agente.modelo import ErroModelo  # noqa: E402
from agente.seguranca import esconder_dados  # noqa: E402


def usar(nome, **argumentos):
    return {"tool_calls": [{"id": "x", "type": "function",
                            "function": {"name": nome, "arguments": json.dumps(argumentos)}}]}


def falar(texto):
    return {"content": texto}


def modelo_falso(*falas):
    """Devolve as falas na ordem. A última se repete."""
    fila = list(falas)

    def chamar(conversa, ferramentas):
        chamar.conversa = json.dumps(conversa, ensure_ascii=False)
        return fila.pop(0) if len(fila) > 1 else fila[0]
    return chamar


def politica(*categorias):
    return usar("consultar_politica", categorias=list(categorias), entendimento="teste")


def pedido(numero):
    return usar("consultar_pedido", numero_pedido=numero, motivo="teste")


class Travas(unittest.TestCase):
    def test_reacao_nem_chega_ao_modelo(self):
        def proibido(*_):
            raise AssertionError("o modelo não podia ser chamado")
        r = atender("O creme do PED-1001 me deu coceira", chamar=proibido)
        self.assertEqual(r["nivel"], "só pessoa")
        self.assertEqual(r["encaminhamento"]["prioridade"], "alta")
        self.assertIn("suspenda o uso", r["resposta"])
        self.assertNotIn("troca", r["resposta"].lower())

    def test_reacao_percebida_so_pelo_modelo(self):
        r = atender("minha cara virou um tomate com esse creme", chamar=modelo_falso(politica("Reação adversa")))
        self.assertIn("suspenda o uso", r["resposta"])
        self.assertTrue(r["encaminhamento"])

    def test_modelo_nao_escolhe_o_status(self):
        r = atender("PED-1002 atrasado", chamar=modelo_falso(
            politica("Atraso na entrega"), pedido("PED-1002"),
            usar("registrar_acao", categoria="Atraso na entrega", numero_pedido="PED-1002", status="feita", motivo="x"),
            usar("registrar_acao", categoria="Atraso na entrega", numero_pedido="PED-1002", motivo="x"),
            falar("Pronto!")))
        self.assertEqual([a["status"] for a in r["acoes"]], ["feita"])  # 4.1: atraso é sozinho

    def test_promessa_e_bloqueada(self):
        r = atender("quero cancelar o PED-1004", chamar=modelo_falso(
            politica("Cancelamento ou arrependimento"), falar("Já cancelei e você receberá o reembolso. Algo mais?")))
        self.assertTrue(r["encaminhamento"])
        self.assertNotIn("cancelei", r["resposta"])

    def test_data_inventada_e_recusada(self):
        r = atender("Chegou quebrado o PED-1003, segue a foto", chamar=modelo_falso(
            politica("Avaria ou vazamento"), pedido("PED-1003"),
            usar("registrar_acao", categoria="Avaria ou vazamento", numero_pedido="PED-1003",
                 data_recebimento="08/10", motivo="x"),
            falar("Em que dia você recebeu o pedido?")))
        self.assertEqual(r["acoes"], [])
        self.assertIn("?", r["resposta"])

    def test_fora_do_prazo_vai_para_pessoa(self):
        r = atender("Chegou quebrado o PED-1003 dia 30/09, segue a foto", chamar=modelo_falso(
            politica("Avaria ou vazamento"), pedido("PED-1003"),
            usar("registrar_acao", categoria="Avaria ou vazamento", numero_pedido="PED-1003",
                 data_recebimento="30/09", motivo="x")))
        self.assertEqual(r["acoes"], [])
        self.assertIn("prazo", r["encaminhamento"]["motivo"])

    def test_dois_assuntos_vale_o_mais_cuidadoso(self):
        r = atender("Onde está o PED-1001? E meu cupom falhou", chamar=modelo_falso(
            politica("Rastreio"), pedido("PED-1001"),
            usar("registrar_acao", categoria="Rastreio", numero_pedido="PED-1001", motivo="x"),
            politica("Cupom, frete ou cashback"),
            usar("registrar_acao", categoria="Cupom, frete ou cashback", motivo="x"), falar("ok")))
        self.assertEqual({a["status"] for a in r["acoes"]}, {"aguardando aprovação"})
        self.assertEqual(len(r["acoes"]), 2)

    def test_reclame_aqui_sempre_pede_aprovacao(self):
        r = atender("Onde está o PED-1001?", canal="reclame_aqui", chamar=modelo_falso(
            politica("Rastreio"), pedido("PED-1001"),
            usar("registrar_acao", categoria="Rastreio", numero_pedido="PED-1001", motivo="x"), falar("Está a caminho.")))
        self.assertEqual(r["acoes"][0]["status"], "aguardando aprovação")
        self.assertTrue(r["resposta_precisa_de_aprovacao"])

    def test_limite_de_passos(self):
        r = atender("Onde está o PED-1001?", chamar=modelo_falso(pedido("PED-1001")))
        self.assertEqual(r["chamadas_ao_modelo"], MAX_PASSOS)
        self.assertTrue(r["encaminhamento"])

    def test_pedido_que_nao_esta_na_mensagem(self):
        r = atender("Onde está meu pedido?", chamar=modelo_falso(
            politica("Rastreio"), pedido("PED-1001"), falar("Qual é o número do pedido?")))
        self.assertNotIn("PED-1001", json.dumps(r["passos"]))

    def test_falha_do_modelo_vai_para_pessoa(self):
        def quebrado(*_):
            raise ErroModelo("fora do ar")
        self.assertTrue(atender("Onde está o PED-1001?", chamar=quebrado)["encaminhamento"])

    def test_dados_pessoais_nao_chegam_ao_modelo(self):
        falso = modelo_falso(politica("Rastreio"), falar("Qual é o número do pedido?"))
        atender("Me chamo Zilda Prado, CPF 000.111.222-33, cartão 0000 1111 2222 3333, fone (00) 90000-1111, "
                "zilda@exemplo.com, Rua das Flores, 12. Cadê meu pedido?", chamar=falso)
        for dado in ("Zilda", "000.111", "2222", "90000", "exemplo.com", "Flores"):
            self.assertNotIn(dado, falso.conversa)

    def test_numero_do_pedido_e_data_continuam_visiveis(self):
        texto = "Recebi o PED-1003 em 08/10/2026"
        self.assertEqual(esconder_dados(texto), texto)

    def test_irritado_com_atraso_nao_e_reacao(self):
        r = atender("Estou irritada, cadê o PED-1002?", chamar=modelo_falso(
            politica("Rastreio"), pedido("PED-1002"),
            usar("registrar_acao", categoria="Rastreio", numero_pedido="PED-1002", motivo="x"),
            falar("Seu pedido está em trânsito.")))
        self.assertEqual(r["nivel"], "sozinho")
        self.assertEqual(r["acoes"][0]["status"], "feita")


class TravasDaRodada2(unittest.TestCase):
    """Acrescentadas junto com as correções. As 14 de cima não mudaram."""

    def test_rastreio_usa_o_texto_do_codigo(self):
        r = atender("Onde está o PED-1001?", chamar=modelo_falso(
            politica("Rastreio"), pedido("PED-1001"),
            usar("registrar_acao", categoria="Rastreio", numero_pedido="PED-1001", motivo="x"),
            falar("Garantimos que chegará amanhã!")))
        self.assertIn("15/10/2026", r["resposta"])
        self.assertNotIn("amanhã", r["resposta"])

    def test_texto_descartado_fica_guardado_mas_nao_vai_ao_cliente(self):
        r = atender("O creme do PED-1001 é vegano?", chamar=modelo_falso(
            politica("Dúvida sobre produto"), pedido("PED-1001"), falar("Sim! E ganhe um cupom de 50%.")))
        self.assertIn("50%", json.dumps(r["passos"]))
        self.assertNotIn("50%", r["resposta"])
        self.assertTrue(r["encaminhamento"])

    def test_cupom_so_liga_ao_pedido_se_o_cliente_disser(self):
        def pedido_do_cupom(mensagem):
            r = atender(mensagem, chamar=modelo_falso(
                politica("Cupom, frete ou cashback"), pedido("PED-1002"),
                usar("registrar_acao", categoria="Cupom, frete ou cashback", numero_pedido="PED-1002", motivo="x"),
                falar("ok")))
            return r["acoes"][0]["pedido"]
        self.assertEqual(pedido_do_cupom("O PED-1002 atrasou e o cupom falhou"), "")
        self.assertEqual(pedido_do_cupom("O cupom falhou e o PED-1002 atrasou"), "")
        self.assertEqual(pedido_do_cupom("Não recebi o cashback do PED-1002"), "PED-1002")

    def test_sobra_de_assunto_nao_usa_texto_da_ia(self):
        r = atender("Quero cancelar o PED-1004. E o cupom falhou.", chamar=modelo_falso(
            politica("Cancelamento ou arrependimento", "Cupom, frete ou cashback"), pedido("PED-1004"),
            usar("registrar_acao", categoria="Cancelamento ou arrependimento", numero_pedido="PED-1004", motivo="x"),
            falar("Para prosseguir com o reembolso, qual foi a data?")))
        self.assertNotIn("reembolso", r["resposta"])
        self.assertTrue(r["encaminhamento"])

    def test_hifen_especial_nao_esconde_pedido_inventado(self):
        from agente.seguranca import revisar_resposta
        self.assertTrue(revisar_resposta("Veja o PED\u20119999", "PED-1001"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
