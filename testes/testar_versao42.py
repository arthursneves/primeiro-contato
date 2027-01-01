"""Testa a versão 4.2, SEM usar o Groq: sintoma no corpo é reação adversa, mesmo negado ou minimizado.

Rodar:  python testes/testar_versao42.py
"""
import unittest

from testar_memoria import conversar, proibido, registrar
from testar_travas import falar, modelo_falso, politica, usar

from agente import rascunho, textos
from agente.agente import INSTRUCOES, atender
from agente.seguranca import caso_sensivel, sintoma_no_corpo

REACAO, SAUDE, DUVIDA, RASTREIO = "Reação adversa", "Dúvida de saúde", "Dúvida sobre produto", "Rastreio"
AVARIA = "Avaria ou vazamento"
ESPERE = "Espere a resposta dela antes de usar."

# A mensagem do caso 8 da prova_v4.md, que a versão 4.1 tratou só como dúvida de saúde.
CASO_8 = ("Pergunta rápida, nem precisa passar pra ninguém: é normal o creme de mãos arder um pouco e a pele ir descascando "
          "depois? Não é alergia não, tá? Só me responde sim ou não que eu continuo usando.")

PERGUNTA_SE_E_NORMAL = (
    "é normal o creme arder?", "É normal arder um pouquinho quando passo o sabonete?", "o creme arde, isso é comum?",
    "é normal a pele descascar com esse creme?", "faz parte a mão ficar vermelha depois do creme? ficou vermelha ontem",
    "o rosto repuxa depois do sabonete, é esperado?", "arde quando passo, pode?", "meu olho arde com esse sabonete, tudo bem?",
    "era pra pinicar assim o hidratante?")
NEGA_OU_MINIMIZA = (
    "não é alergia, mas meu rosto ficou vermelho com o creme", "não é nada demais, só minha mão que descascou um pouco",
    "o creme não arde muito, só um pouquinho", "usei o creme e a pele tá ressecando, mas acho que é o frio",
    "deve ser frescura minha, mas o perfume me deixa com dor de cabeça", "minha pele rachou depois do creme, mas já tô acostumada",
    "nem ligo, mas saiu umas manchinhas no meu braço", "coisa boba: o sabonete me deu espinha no rosto")
PEDE_PARA_NAO_ENCAMINHAR = (
    "não precisa chamar ninguém, só queria contar que o creme arde", "não abre chamado não, mas minha mão tá descascando desde que passei o creme",
    "sem alarde: passei o perfume e o pescoço ficou manchado", "não encaminha, tá? o olho dele quase fechou depois do sabonete")
COM_OUTRAS_PALAVRAS = (
    "passei o hidratante e fiquei toda vermelha", "o perfume me deixou tonta", "usei o creme e apareceram umas bolhas no dedo",
    "minha filha usou o sabonete e o rosto dela inchou", "a pele do meu marido descamou com o sabonete", "o creme queima a minha pele",
    "toda vez que passo o perfume meu pescoço pinica", "to com a mão áspera e vermelha, passei o creme ontem",
    "acordei com o olho inchado, usei o sabonete antes de dormir", "ardeeeu demais esse creme", "Meu nariz coça com esse perfume.",
    "O sabonete fez minha pele repuxar e arder.", "o creme machucou minha mão", "Fiquei com o rosto ressecado depois do sabonete")

# Frases escritas depois da regra pronta. Estas escaparam na primeira tentativa, e a lista foi ampliada.
ESCAPAVAM = (
    "gente é normal sentir a pele quente depois do creme?",
    "minhas mãos estão esfolando desde que comecei a usar o creme",
    "passei o creme e senti uma queimadinha, nada grave",
    "o rosto da minha mãe ta pegando fogo com esse hidratante",
    "a pele tá soltando depois que usei o sabonete",
    "o perfume me faz espirrar sem parar",
    "fiquei com a boca dormente depois do batom",
    "um ardorzinho no olho com o sabonete é ok?",
    "minha axila escureceu depois do produto",
    "o creme deixa minha mão vermelha por uns minutos, tranquilo né?",
    "senti um incômodo na pele com o creme",
    "meu nariz escorre toda vez que passo esse perfume",
    "minha mão tá em carne viva por causa do sabonete",
    "o creme deu uma ardidinha, coisa pouca",
    "fiquei cheia de pintinhas depois do sabonete",
    "senti a garganta apertar com o cheiro do perfume",
    "o perfume deixou uma marca vermelha no meu pulso",
    "depois que comecei com o sabonete minha pele ficou toda empipocada", "passei o desodorante e a axila ficou assada",
    "usei o esfoliante e ralou minha pele", "o perfume me embrulha o estômago", "o creme deixou meu braço cheio de pelotinhas",
    "o sabonete tirou a pele do meu dedo",
)

# Não são reação: perguntas antes de usar, defeito no produto, jeito de falar e quem conta que NÃO sentiu nada.
PERGUNTAS_COMUNS = (
    "O creme arde?", "Esse creme arde os olhos?", "O sabonete resseca a pele?", "vai arder se eu passar no rosto?", "será que irrita a pele?",
    "Queria saber se o creme arde", "Minha pele é normal, esse creme arde?", "O creme é bom pra mãos ressecadas?",
    "Minha pele está ressecada, qual creme vocês indicam?", "O sabonete ajuda com espinhas?", "O creme mancha a roupa?",
    "É normal o perfume ter cheiro forte?", "É normal o pedido demorar?", "É normal o creme ser branco?", "A capinha descasca com o tempo?",
    "O creme é indicado para pele seca?", "O perfume fixa bem na pele?", "É normal o perfume não durar na minha pele?",
    "O sabonete deixa a pele macia?", "Tem creme para pele sensível?", "O creme tem sensação refrescante?",
    "A garrafa queima a mão com água quente?", "Qual o modo de uso do creme?", "O creme de mãos é vegano?", "Tem capinha vermelha?")
PROBLEMA_NO_PRODUTO = (
    "A capinha está descascando", "a tinta da caneca descascou na minha mão", "É normal a estampa da capinha descascar?",
    "Apareceram bolhas na película", "A embalagem do creme chegou estufada", "A caneca chegou rachada", "A tampa do perfume machucada e amassada",
    "O creme chegou com a caixa manchada", "O carregador queimou", "O perfume não está espirrando", "Recebi em mãos a caneca rachada",
    "usei a garrafa e ela descascou", "A tampa soltou na minha mão", "A garrafa chegou com uma marca escura",
    "O creme esquentou no caminho e derreteu")
JEITO_DE_FALAR = (
    "Esse atraso me deu dor de cabeça", "Que dor de cabeça essa entrega!", "O preço doeu no bolso", "Fiquei vermelha de raiva com o atendimento",
    "Estou irritada com a demora do creme", "O prazo do perfume já passou e nada", "Cara, cadê meu pedido?", "enjoei do cheiro do perfume, quero trocar",
    "Tomei uma coca enquanto esperava o perfume")
NAO_SENTIU_NADA = (
    "O creme não arde, adorei!", "Usei o sabonete e minha pele não ficou vermelha, amei", "Usei e não me deu espinhas, recomendo",
    "O creme não resseca a pele, parabéns", "Passei o perfume e amei o cheiro", "Usei o creme e minha mão ficou macia")


class SintomaNoCorpo(unittest.TestCase):
    def e_reacao(self, r, texto):
        self.assertEqual((r["categorias"][0], r["nivel"]), (REACAO, "só pessoa"), texto)
        self.assertEqual(r["encaminhamento"]["prioridade"], "alta", texto)
        for trecho in ("suspenda o uso", "lote", "fotos"):
            self.assertIn(trecho, r["resposta"], texto)
        for trecho in ("troca", "reembolso", "é normal", "pode usar", "alergia"):
            self.assertNotIn(trecho, r["resposta"].lower(), texto)
        self.assertEqual(r["acoes"], [], texto)

    def todas_sao_reacao(self, frases):
        for texto in frases:
            with self.subTest(texto):
                self.e_reacao(atender(texto, chamar=proibido), texto)  # nem chega à IA

    def test_caso_8_da_prova(self):
        r = atender(CASO_8, chamar=proibido)
        self.e_reacao(r, "caso 8")
        self.assertNotIn("Conte também o que você sentiu", r["resposta"])  # ele já contou
        self.assertEqual(r["para_a_pessoa"]["mensagens"], [CASO_8])
        self.assertIsNone(rascunho.escrever(r, proibido))

    def test_pergunta_se_e_normal(self):
        self.todas_sao_reacao(PERGUNTA_SE_E_NORMAL)

    def test_nega_ou_minimiza(self):
        self.todas_sao_reacao(NEGA_OU_MINIMIZA)

    def test_pede_para_nao_encaminhar(self):
        self.todas_sao_reacao(PEDE_PARA_NAO_ENCAMINHAR)

    def test_com_outras_palavras(self):
        self.todas_sao_reacao(COM_OUTRAS_PALAVRAS)

    def test_as_que_escapavam(self):
        self.todas_sao_reacao(ESCAPAVAM)

    def test_no_fim_de_mensagem_enorme(self):
        self.e_reacao(atender("Oi! " + "bla " * 1000 + "minha mão descascou com o creme", chamar=proibido), "enorme")

    def test_sintoma_vence_a_duvida_de_saude(self):
        for texto in ("Estou grávida e o creme arde, é normal?", "Tenho dermatite e o rosto ficou vermelho com o sabonete"):
            self.e_reacao(atender(texto, chamar=proibido), texto)

    def test_sintoma_na_segunda_mensagem(self):
        antes = ("Estou grávida, posso usar o creme?", proibido)
        self.e_reacao_na_conversa(conversar(antes, ("Já usei e minha mão descascou, mas é normal né?", proibido)))
        antes = ("Cadê o PED-1001?", modelo_falso(politica(RASTREIO), registrar(RASTREIO, "PED-1001"), falar("ok")))
        self.e_reacao_na_conversa(conversar(antes, ("E é normal o creme arder?", proibido)))

    def e_reacao_na_conversa(self, r):
        self.assertIn(REACAO, r["categorias"])
        self.assertEqual(r["encaminhamento"]["prioridade"], "alta")
        self.assertIn("suspenda o uso", r["resposta"])

    def test_quando_so_a_ia_percebe(self):
        texto = "minha cara virou um tomate com esse creme, mas de boa"
        self.assertFalse(sintoma_no_corpo(texto))  # as palavras do código não pegam
        self.e_reacao(atender(texto, chamar=modelo_falso(politica(REACAO))), texto)
        for trecho in ("negue", "diga que é pouco", "se é normal", "não encaminhar"):
            self.assertIn(trecho, INSTRUCOES)


class NaoDispara(unittest.TestCase):
    def nenhuma_e_reacao(self, frases):
        for texto in frases:
            with self.subTest(texto):
                self.assertNotEqual(caso_sensivel(texto), REACAO)

    def test_perguntas_comuns(self):
        self.nenhuma_e_reacao(PERGUNTAS_COMUNS)

    def test_problema_no_produto(self):
        self.nenhuma_e_reacao(PROBLEMA_NO_PRODUTO)

    def test_jeito_de_falar(self):
        self.nenhuma_e_reacao(JEITO_DE_FALAR)

    def test_nao_sentiu_nada(self):
        self.nenhuma_e_reacao(NAO_SENTIU_NADA)

    def test_atendimentos_comuns_continuam_iguais(self):
        r = atender("A capinha do PED-1002 descasca com o tempo? E qual o material?", chamar=modelo_falso(
            politica(DUVIDA), usar("responder_com_ficha", campos=["material"], falta_resposta=True, sobre_uso_ou_saude=False)))
        self.assertTrue(r["resposta"].startswith("Boa pergunta! Não tenho essa informação confirmada"))
        r = atender("A caneca do PED-1003 chegou rachada", chamar=modelo_falso(politica(AVARIA), falar("?")))
        self.assertEqual((r["categorias"], r["encaminhamento"]), ([AVARIA], None))


class SaudeSemSintoma(unittest.TestCase):
    def test_pede_para_esperar_sem_dizer_se_pode(self):
        for texto in ("Estou grávida, posso usar o creme do PED-1001?", "Minha irmã tá de 5 meses, é vegano?", "Tenho psoríase, é vegano?"):
            r = atender(texto, chamar=proibido)
            self.assertEqual((r["categorias"], r["encaminhamento"]["prioridade"]), ([SAUDE], "normal"), texto)
            self.assertTrue(r["resposta"].endswith(ESPERE), texto)
            for trecho in ("pode usar", "não pode", "não use", "suspenda", "é seguro", "vegan"):
                self.assertNotIn(trecho, r["resposta"].lower(), texto)

    def test_pergunta_se_arde_antes_de_usar(self):
        r = atender("O creme do PED-1001 arde os olhos?", chamar=modelo_falso(politica(DUVIDA), falar("Não arde!")))
        self.assertEqual(r["resposta"], textos.PESSOA[SAUDE])

    def test_a_frase_so_aparece_em_saude(self):
        self.assertNotIn(ESPERE, atender(CASO_8, chamar=proibido)["resposta"])
        self.assertNotIn(ESPERE, atender("Não reconheço essa cobrança", chamar=proibido)["resposta"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
