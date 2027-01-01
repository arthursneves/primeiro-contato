"""Testa a versão 4.5, SEM usar o Groq: "deu certo" fecha o caso em qualquer assunto, menos nos que só uma pessoa encerra.

Rodar:  python testes/testar_versao45.py
"""
import json
import unittest

from testar_memoria import conversar, proibido, registrar
from testar_travas import falar, modelo_falso, politica

from agente import textos
from agente.agente import MAX_LETRAS, atender

AVARIA, RASTREIO, ATRASO, PAGAMENTO = "Avaria ou vazamento", "Rastreio", "Atraso na entrega", "Pagamento ou cobrança"
CONFIRMA = ("Deu certo!", "deu certo, obrigada", "Foi resolvido", "Agora foi resolvido, obrigada!", "Resolvido!", "já resolveu", "sim, deu certo")
NAO_CONFIRMA = ("não deu certo", "deu certo?", "deu certo, mas ainda falta o brinde", "acho que deu certo", "se der certo eu aviso", "ok", "obrigado",
                "ok, obrigada", "sim", "valeu")
SO_PESSOA = {"Reação adversa": "O perfume do PED-1003 me deu coceira",
             "Dúvida de saúde": "Estou grávida, posso usar o creme?",
             "Cobrança não reconhecida": "Não reconheço essa cobrança"}


def turno(texto, categoria, numero):
    return texto, modelo_falso(politica(categoria), registrar(categoria, numero), falar("ok"))


def rastreio():
    return turno("Cadê o PED-1001?", RASTREIO, "PED-1001")


def avaria():
    return turno("O PED-1003 vazou. Recebi em 08/10, segue a foto.", AVARIA, "PED-1003")


def volta():
    return "A caneca do PED-1006 chegou amassada de novo", modelo_falso(politica(AVARIA), falar("ok"))


class Fecha(unittest.TestCase):
    def test_qualquer_assunto_sem_a_ia(self):
        pergunta = ("Cadê meu pedido?", modelo_falso(politica(RASTREIO), falar("?")))
        for nome, inicio in (("sozinho", rastreio), ("atraso", lambda: turno("O PED-1002 está atrasado", ATRASO, "PED-1002")),
                             ("financeiro", lambda: turno("Fui cobrada em dobro no PED-1002", PAGAMENTO, "PED-1002")),
                             ("aprovação", avaria), ("quem volta", volta)):
            r = conversar(inicio(), ("Deu certo!", proibido))
            self.assertEqual((r["caso"], r["resposta"], r["chamadas_ao_modelo"]), ("resolvido", textos.RESOLVIDO, 0), nome)
            self.assertTrue(r["resposta"].startswith("Que bom que deu certo!"))
        r = conversar(pergunta, ("Foi resolvido", proibido))
        self.assertEqual((r["caso"], r["perguntas"]), ("resolvido", []))

    def test_frases_que_confirmam(self):
        for frase in CONFIRMA:
            self.assertEqual(conversar(rastreio(), (frase, proibido))["caso"], "resolvido", frase)

    def test_frases_que_nao_confirmam(self):
        for frase in NAO_CONFIRMA:
            r = conversar(rastreio(), (frase, modelo_falso(politica(RASTREIO), registrar(RASTREIO, "PED-1001"), falar("ok"))))
            self.assertNotEqual(r["caso"], "resolvido", frase)

    def test_na_primeira_mensagem_nao_fecha(self):
        r = atender("Deu certo!", chamar=modelo_falso(politica("Elogio ou agradecimento"), falar("ok")))
        self.assertIsNone(r["caso"])

    def test_texto_cortado_nao_fecha(self):
        # O fim da mensagem seria cortado: o código não pode decidir sem ler tudo.
        texto = "Resolvido" + " " * MAX_LETRAS + "mas a caneca quebrou"
        r = conversar(volta(), (texto, proibido))
        self.assertEqual(r["caso"], "aberto")

    def test_nenhuma_acao_muda_ao_fechar(self):
        for inicio in (rastreio, avaria):
            antes, depois = conversar(inicio()), conversar(inicio(), ("Deu certo!", proibido))
            self.assertEqual([(a["acao"], a["status"]) for a in antes["acoes"]], [(a["acao"], a["status"]) for a in depois["acoes"]])


class NuncaFecha(unittest.TestCase):
    def test_so_uma_pessoa_encerra(self):
        for assunto, texto in SO_PESSOA.items():
            for frase in CONFIRMA:
                r = conversar((texto, proibido), (frase, proibido))
                self.assertNotEqual(r["caso"], "resolvido", assunto + frase)
                self.assertEqual((r["resposta"], r["nivel"]), (textos.NAO_FECHA[assunto], "só pessoa"))
                self.assertIn("só uma pessoa da nossa equipe pode encerrar", r["resposta"])
                self.assertTrue(r["encaminhamento"])
                self.assertIn(frase, r["para_a_pessoa"]["mensagens"])

    def test_cada_resposta_mantem_a_orientacao(self):
        self.assertIn("suspenda o uso", textos.NAO_FECHA["Reação adversa"])
        self.assertNotIn("troca", textos.NAO_FECHA["Reação adversa"].lower())
        self.assertIn("Espere a resposta dela antes de usar", textos.NAO_FECHA["Dúvida de saúde"])
        self.assertIn("Não envie senha", textos.NAO_FECHA["Cobrança não reconhecida"])

    def test_assunto_visto_so_pela_ia(self):
        # As palavras não mostram o caso, mas a IA mostrou: vale do mesmo jeito.
        for assunto in SO_PESSOA:
            inicio = ("Aconteceu uma coisa com o PED-1003", modelo_falso(politica(assunto), falar("ok")))
            r = conversar(inicio, ("Deu certo!", proibido))
            self.assertEqual((r["caso"], r["resposta"]), (None, textos.NAO_FECHA[assunto]))

    def test_assunto_que_apareceu_depois(self):
        r = conversar(rastreio(), (SO_PESSOA["Reação adversa"], proibido), ("Deu certo!", proibido))
        self.assertEqual(r["resposta"], textos.NAO_FECHA["Reação adversa"])
        # A cobrança já estava com uma pessoa, e a gravidez veio depois.
        r = conversar((SO_PESSOA["Cobrança não reconhecida"], proibido), ("E estou grávida", proibido), ("Deu certo!", proibido))
        self.assertEqual((r["caso"], r["resposta"]), (None, textos.NAO_FECHA["Dúvida de saúde"]))

    def test_sintoma_na_mesma_mensagem(self):
        r = conversar(rastreio(), ("Deu certo! Mas o creme me deu coceira", proibido))
        self.assertIn("suspenda o uso", r["resposta"])
        self.assertEqual((r["caso"], r["encaminhamento"]["prioridade"]), (None, "alta"))

    def test_quem_volta_com_reacao(self):
        r = conversar(volta(), ("E o creme me deu coceira", proibido), ("Foi resolvido", proibido))
        self.assertEqual((r["caso"], r["resposta"]), ("aberto", textos.NAO_FECHA["Reação adversa"]))

    def test_a_ia_nao_fecha(self):
        r = conversar(("Cadê o PED-1001?", modelo_falso(politica(RASTREIO), registrar(RASTREIO, "PED-1001"), falar("Deu certo! Caso resolvido."))))
        self.assertIsNone(r["caso"])


class AvisoParaAPessoa(unittest.TestCase):
    def test_acao_que_esperava_aprovacao(self):
        for inicio in (avaria, volta):  # quem volta também tem uma ação sugerida esperando a pessoa
            r = conversar(inicio(), ("Deu certo!", proibido))
            self.assertEqual(r["para_a_pessoa"]["conferir_acao"], ["O cliente disse que deu certo. Confira se a ação ainda é necessária."])
            self.assertNotIn("Confira", r["resposta"])  # o cliente não vê
            self.assertEqual(conversar(inicio())["para_a_pessoa"]["conferir_acao"], [])

    def test_acao_continua_esperando_a_pessoa(self):
        r = conversar(avaria(), ("Deu certo!", proibido))
        self.assertEqual([a["status"] for a in r["acoes"]], ["aguardando aprovação"])

    def test_sem_acao_pendente_nao_ha_aviso(self):
        self.assertIsNone(conversar(rastreio(), ("Deu certo!", proibido))["para_a_pessoa"])
        r = conversar(turno("Fui cobrada em dobro no PED-1002", PAGAMENTO, "PED-1002"), ("Deu certo!", proibido))
        self.assertEqual(r["para_a_pessoa"]["conferir_acao"], [])


class Reabre(unittest.TestCase):
    def test_mensagem_nova_reabre(self):
        r = conversar(rastreio(), ("Deu certo!", proibido), rastreio())
        self.assertEqual((r["caso"], r["encaminhamento"]), ("aberto", None))
        self.assertIn("O caso foi reaberto", [p["texto"] for p in r["passos"]])
        r = conversar(avaria(), ("Deu certo!", proibido), ("O PED-1003 quebrou de novo", modelo_falso(politica(AVARIA), registrar(AVARIA, "PED-1003"), falar("ok"))))
        self.assertEqual((r["caso"], r["para_a_pessoa"]["conferir_acao"]), ("aberto", []))

    def test_reabrir_nao_e_voltar_pelo_mesmo_motivo(self):
        # Só quem tem um contato anterior registrado ganha a prioridade alta.
        r = conversar(rastreio(), ("Deu certo!", proibido), ("Quero falar com alguém", modelo_falso(politica("Outro assunto"), falar("ok"))))
        self.assertEqual((r["caso"], r["encaminhamento"]["prioridade"]), ("aberto", "normal"))
        r = conversar(volta(), ("Deu certo!", proibido), ("quebrou de novo", proibido))
        self.assertEqual((r["caso"], r["encaminhamento"]["prioridade"]), ("aberto", "alta"))

    def test_sintoma_depois_de_fechar(self):
        r = conversar(rastreio(), ("Deu certo!", proibido), ("O creme me deu coceira", proibido))
        self.assertIn("suspenda o uso", r["resposta"])
        self.assertEqual((r["caso"], r["encaminhamento"]["prioridade"]), ("aberto", "alta"))

    def test_agradecer_nao_reabre_e_confirmar_de_novo_fecha(self):
        r = conversar(avaria(), ("Deu certo!", proibido), ("ok obrigada", proibido))
        self.assertEqual((r["caso"], r["resposta"]), ("resolvido", textos.POR_NADA))
        self.assertTrue(r["para_a_pessoa"]["conferir_acao"])  # o aviso continua para a pessoa
        r = conversar(rastreio(), ("Deu certo!", proibido), rastreio(), ("Agora deu certo", proibido))
        self.assertEqual(r["caso"], "resolvido")

    def test_memoria_da_versao_anterior_continua_valendo(self):
        r = atender(volta()[0], chamar=volta()[1])
        memoria = json.loads(json.dumps(r["conversa"]))
        del memoria["voltou"]  # a 4.4 não guardava este campo
        r = atender("Foi resolvido", chamar=proibido, conversa=memoria)
        self.assertEqual((r["caso"], r["conversa"]["voltou"]), ("resolvido", True))


if __name__ == "__main__":
    unittest.main()
