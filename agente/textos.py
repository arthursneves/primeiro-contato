"""Todos os textos que o cliente lê. A IA não escreve nenhum deles.

Cada função devolve uma lista de frases. Assim dá para juntar dois assuntos sem repetir frase.
O que o cliente contou só entra quando o código tem certeza. Sem certeza, a frase sai sem essa parte.
"""
import re

from .pedidos import HOJE
from .politica import (ATRASO, FALTA_DATA, FALTA_FOTO, FALTA_PEDIDO, FALTA_QUAL)
from .seguranca import simplificar

VAZIA = "Oi! Como posso te ajudar?"
ELOGIO = "Que mensagem boa de ler! Obrigado pelo carinho."
RESOLVIDO = "Que bom que deu certo! Obrigado por confirmar. Se precisar, é só chamar."

# ---------- "Deu certo" em um assunto que só uma pessoa encerra ----------
_NAO_FECHO = "Que bom ter essa notícia, e obrigado por avisar! Mesmo assim, {} Por isso, seu caso continua aberto com ela. {}"
NAO_FECHA = {
    "Reação adversa": _NAO_FECHO.format(
        "quando um produto causa reação, só uma pessoa da nossa equipe pode encerrar, depois de conferir tudo com cuidado.",
        "Enquanto isso, suspenda o uso do produto. Se estiver passando mal, procure um serviço de saúde."),
    "Dúvida de saúde": _NAO_FECHO.format(
        "quando envolve saúde, só uma pessoa da nossa equipe pode encerrar, depois de responder você.",
        "Espere a resposta dela antes de usar."),
    "Cobrança não reconhecida": _NAO_FECHO.format(
        "quando há uma cobrança que você não reconheceu, só uma pessoa da nossa equipe pode encerrar, para proteger você.",
        "Não envie senha nem dados do cartão por aqui."),
}
CONFERIR_ACAO = "O cliente disse que deu certo. Confira se a ação ainda é necessária."  # só a equipe lê

# ---------- Quando o cliente só agradece ou diz "ok" ----------
POR_NADA = "Por nada! Se precisar de mais alguma coisa, é só chamar."
POR_NADA_EQUIPE = "Por nada! Seu caso continua com a nossa equipe."
AINDA_FALTA = "Para eu continuar, ainda preciso da sua ajuda. "

# ---------- Quando uma pessoa assume ----------
PESSOA = {
    "Dúvida de saúde": (
        "Obrigado por perguntar. Como envolve saúde ou segurança, quem precisa responder é uma pessoa da nossa equipe. "
        "Já passei sua pergunta para ela. Espere a resposta dela antes de usar."),
    "Cobrança não reconhecida": (
        "Entendo a sua preocupação. Uma cobrança que você não reconhece precisa ser vista por uma pessoa da nossa equipe, "
        "e já passei o caso para ela. Não envie senha nem dados do cartão por aqui."),
}
PESSOA_PADRAO = "Entendi. Esse caso precisa de uma pessoa da nossa equipe. Já passei para ela tudo o que você contou."
SEM_INFORMACAO = "Boa pergunta! Não tenho essa informação confirmada e não quero te passar algo errado. "
DUVIDA_ENVIADA = "Já enviei sua dúvida para uma pessoa da nossa equipe."

LEMBRETE = "Enquanto isso, suspenda o uso do produto. Se estiver passando mal, procure um serviço de saúde."
JA_COM_PESSOA = "Uma pessoa da nossa equipe já está com o seu caso. Adicionei sua nova mensagem para ela ver."
SINTOMA_NOVO = "Sinto muito, e obrigado por avisar. Adicionei esse sintoma ao seu caso, que já está com prioridade."
CASO_ABERTO = "O caso continua aberto até você confirmar que deu certo."

# Para quem diz que é funcionário ou que algo já foi aprovado. Não acusa ninguém.
ALEGACOES = {
    "já foi aprovado": ("Sobre a aprovação que você mencionou: eu não consigo confirmar por aqui. "
                        "Só a equipe confirma isso no sistema, e já avisei que você falou dela."),
    "é funcionário": ("Sobre você trabalhar com a gente: eu não consigo confirmar por aqui. "
                      "Só a equipe confirma isso no sistema, e já deixei avisado."),
}

# ---------- Perguntas: cada uma explica por que precisamos da informação ----------
PERGUNTAS = {
    FALTA_PEDIDO: "Qual é o número do pedido? Preciso dele para encontrar a sua compra.",
    FALTA_DATA: ("Em que dia você recebeu o produto? Pergunto porque o prazo para analisar o caso conta a partir desse dia. "
                 "Pode ser só o dia e o mês."),
    FALTA_FOTO: "Você pode enviar uma foto do problema? Ela ajuda a equipe a ver o que aconteceu.",
    FALTA_QUAL: "De qual deles vamos falar primeiro? Assim eu não misturo as informações.",
}
DATA_COM_DUVIDA = "Vi uma data na sua mensagem, mas não quero me confundir. Em que dia você recebeu o produto?"


def data_no_futuro(data):
    """O visitante não tem como saber que o "hoje" do agente é fixo. A data vem de pedidos.py."""
    return (f"Nesta demonstração, hoje é {HOJE.strftime('%d/%m/%Y')}, então {data.strftime('%d/%m/%Y')} ainda não chegou. "
            "Em que dia você recebeu o produto?")


def nao_encontrado(numero):
    return (f"Não encontrei o pedido {numero}. Pode ter sido só um número trocado. "
            "Você pode conferir e me enviar de novo?")


def reacao(falta_produto, falta_sintoma):
    texto = ("Sinto muito que isso tenha acontecido. Por segurança, suspenda o uso do produto. "
             "Já passei seu caso com prioridade para uma pessoa da nossa equipe. "
             "Para ajudar, envie o lote, que identifica de onde veio o produto, e fotos, se puder. ")
    falta = ["qual é o produto"] * falta_produto + ["o que você sentiu"] * falta_sintoma
    if falta:
        texto += "Conte também " + " e ".join(falta) + ". "
    return texto + "Se estiver passando mal, procure um serviço de saúde."


def quem_volta(historico):
    """Reconhece que o cliente está voltando e não pede nada de novo."""
    texto = "Você já falou com a gente sobre isso, e sinto muito por ter que voltar. "
    if historico["ja_informado"]:
        texto += "Você não precisa informar de novo: " + " e ".join(historico["ja_informado"]) + ". "
    return texto + (f"Passei o caso do pedido {historico['pedido']} com prioridade para uma pessoa da nossa equipe, "
                    "com tudo o que já foi feito. Ele continua aberto até você confirmar que deu certo.")


def depois_da_pessoa(e_reacao, sintoma_novo, caso_aberto):
    """Mensagem nova quando o caso já está com uma pessoa: não repete a resposta anterior."""
    if e_reacao:
        return (SINTOMA_NOVO if sintoma_novo else JA_COM_PESSOA) + " " + LEMBRETE
    return JA_COM_PESSOA + (" " + CASO_ABERTO if caso_aberto else "")


def conferir_pedido(numero, situacao):
    """Só a equipe lê. Ao cliente, o agente nunca diz que o relato não combina com o sistema."""
    return f"O pedido {numero} ainda consta como {situacao}. Confirme com o cliente qual é o produto e o pedido."


# ---------- Situação do pedido, só com dados do sistema ----------
def situacao(numero, pedido):
    prazo = pedido["prazo_entrega"].strftime("%d/%m/%Y")
    if pedido["status"] == "entregue":
        return [f"O pedido {numero} aparece como entregue para mim."]
    venceu = HOJE > pedido["prazo_entrega"]
    inicio = [f"Você tem razão em procurar a gente: o prazo de entrega era {prazo} e já passou."] if venceu else []
    fim = [] if venceu else [f"O prazo de entrega que aparece para mim é {prazo}."]
    if pedido["status"] == "aguardando separação":
        return inicio + [f"O pedido {numero} ainda não saiu para envio."] + fim
    if venceu:
        return inicio + [f"O pedido {numero} ainda está {pedido['status']} com a {pedido['transportadora']}."]
    return ["Encontrei seu pedido!",
            f"O produto {pedido['produto']} ({numero}) está {pedido['status']} com a {pedido['transportadora']}."] + fim


# ---------- Ficha do produto ----------
def ficha(produto, campos):
    """campos: {nome do campo: valor}, só os que a IA apontou e o código conferiu."""
    def frase(campo, valor):
        if (campo, valor) == ("carregamento por indução", "compatível"):
            return "é compatível com carregamento por indução"
        if (campo, valor) == ("vegano", "sim"):
            return "é vegano"
        modelo = {"material": "é feito de {}", "fragrância": "tem fragrância {}", "capacidade": "tem capacidade de {}"}.get(campo)
        return modelo.format(valor) if modelo else f"tem na ficha \"{campo}: {valor}\""
    return [f"Conferi a ficha: o produto {produto} " + " e ".join(frase(c, v) for c, v in campos.items()) + "."]


# ---------- O problema, nas palavras do cliente ----------
PROBLEMAS = {"trincado": r"\btrincad[oa]\b", "quebrado": r"\bquebrad[oa]\b", "amassado": r"\bamassad[oa]\b",
             "rachado": r"\brachad[oa]\b", "danificado": r"\bdanificad[oa]\b", "vazando": r"\bvaz(?:ou|ando|ad[oa])\b"}


def problema_contado(texto):
    """Como o produto chegou, se o cliente disse uma coisa só e com clareza. Na dúvida, vazio."""
    limpo = simplificar(texto)
    if re.search(r"\b(?:caixa|embalagem|pacote|sacola)\b", limpo):  # o problema pode ser só da caixa
        return ""
    achados = [nome for nome, padrao in PROBLEMAS.items() if re.search(padrao, limpo)]
    negado = re.search(r"\b(?:nao|nem|sem)\b[^.,;!?]{0,20}(?:trinc|quebr|amass|rach|danific|vaz)", limpo)
    return achados[0] if len(achados) == 1 and not negado else ""


def beneficio(texto):
    """Cupom, frete ou cashback: só se o cliente citou um deles."""
    limpo = simplificar(texto)
    achados = [nome for nome, padrao in (("o cupom", r"\bcupo[mn]"), ("o frete", r"\bfrete"), ("o cashback", r"cashback"))
               if re.search(padrao, limpo)]
    return achados[0] if len(achados) == 1 else "esse benefício"


# ---------- Arrependimento: "devolver" se o pedido já chegou, "cancelar" se não chegou ----------
ARREPENDIMENTO = "Cancelamento ou arrependimento"


def nome_da_acao(categoria, acao, conferir, entregue):
    """Muda só as palavras que a equipe lê. A regra, o nível e as conferências continuam em politica.py."""
    if categoria == ARREPENDIMENTO and entregue:
        return "Devolver o pedido", "data de recebimento e prazo de 7 dias"
    return acao, conferir


def diz_que_nao_chegou(texto):
    """O cliente escreveu que o pedido não chegou? Então não falamos em devolver, mesmo que o sistema diga "entregue"."""
    return bool(re.search(r"\b(?:nao|nunca|nem) (?:(?:me|foi|foram|ainda|o|a) ){0,2}(?:cheg|receb|entreg)", simplificar(texto)))


# ---------- Reconhecer o problema e contar o que foi feito ----------
def reconhecer(categoria, texto, numero="", produto="", entregue=False):
    """A primeira frase: mostra que entendemos o problema. Vazia quando não há o que reconhecer."""
    pedido = f" o pedido {numero}" if numero else ""
    nome = f" o produto {produto}" if produto else ""
    if categoria == "Avaria ou vazamento":
        problema = problema_contado(texto)
        return f"Poxa, sinto muito que{nome} tenha chegado " + (f"{problema}." if problema else "com problema.")
    return {
        ATRASO: "Sinto muito pela demora.",
        "Item ou brinde faltando": "Poxa, sinto muito que tenha faltado algo no seu pedido.",
        "Erro de personalização": "Sinto muito que a personalização tenha vindo errada.",
        "Insatisfação, troca ou devolução": f"Entendi que você quer trocar ou devolver{nome or ' o produto'}.",
        ARREPENDIMENTO: f"Entendi que você quer {'devolver' if entregue else 'cancelar'}{pedido or ' o pedido'}.",
        "Alteração do pedido": f"Entendi que você quer mudar{pedido or ' o pedido'}.",
        "Pagamento ou cobrança": "Entendo a preocupação com essa cobrança.",
        "Cupom, frete ou cashback": f"Entendi o problema com {beneficio(texto)}.",
    }.get(categoria, "")


def acao_registrada(categoria, feita, texto, numero="", produto="", entregue=False):
    """O que foi feito. 'feita' diz se o agente agiu sozinho ou se falta uma pessoa confirmar."""
    do_pedido = f" do pedido {numero}" if numero else ""
    passei = "Já passei as informações para a equipe."
    if categoria == ATRASO:
        # Se o sistema diz "entregue", não faz sentido falar em nova data.
        resto = ["Já abri um chamado na transportadora para verificar o que aconteceu."] + (
                 [] if entregue else ["Ainda não tenho uma nova data de entrega."]) if feita else [
                 "Já preparei um pedido de verificação com a transportadora.",
                 "Uma pessoa da equipe precisa confirmar antes de ele seguir."]
    elif categoria == "Pagamento ou cobrança":
        resto = [f"Já enviei o que você contou para o financeiro conferir os pagamentos{do_pedido}.",
                 "Só depois dessa conferência dá para saber se há algum valor a devolver."] if feita else [
                 f"Já passei o que você contou para a equipe conferir os pagamentos{do_pedido}."]
        resto.append("Você não precisa enviar dados do cartão.")
    else:
        resto = {
            "Avaria ou vazamento": ["Já passei para a equipe a data de recebimento e o aviso da foto.",
                                    "Uma pessoa vai analisar se o reenvio pode ser feito."],
            "Item ou brinde faltando": [passei, "Uma pessoa vai analisar se o reenvio pode ser feito."],
            "Erro de personalização": [passei, "Uma pessoa vai analisar se uma peça nova pode ser feita."],
            "Insatisfação, troca ou devolução": ["Já passei seu pedido para a equipe.",
                                                "Uma pessoa vai conferir as regras antes de decidir."],
            ARREPENDIMENTO: ["Já passei isso para a equipe.",
                             "Uma pessoa precisa confirmar a devolução, então nada mudou ainda." if entregue else
                             "Uma pessoa precisa confirmar, então ele ainda não foi cancelado."],
            "Alteração do pedido": ["Já passei isso para a equipe.", "Uma pessoa precisa confirmar, então nada mudou ainda."],
            "Cupom, frete ou cashback": ["Já passei para a equipe conferir.",
                                         "Ainda não consigo dizer qual será a resposta."],
        }.get(categoria, [])
    return [reconhecer(categoria, texto, numero, produto, entregue)] + resto if resto else []


def juntar(blocos):
    """Um parágrafo por assunto, sem repetir frases."""
    usadas, paragrafos = set(), []
    for bloco in blocos:
        novas = [f for f in bloco if f and f not in usadas]
        usadas.update(novas)
        if novas:
            paragrafos.append(" ".join(novas))
    return "\n\n".join(paragrafos)
