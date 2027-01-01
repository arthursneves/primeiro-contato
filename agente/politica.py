"""As regras do PLANO.md em forma de código.

O modelo de IA pode LER estas regras, mas não consegue mudá-las:
quem confere o nível, o prazo e os dados obrigatórios é a função validar_acao.
"""
import re
from datetime import date

from .pedidos import HOJE, buscar
from .seguranca import casos_sensiveis, simplificar

# Quanto maior o número, mais cuidado.
SOZINHO, APROVACAO, PESSOA = 0, 1, 2
NOME_NIVEL = {SOZINHO: "sozinho", APROVACAO: "com aprovação", PESSOA: "só pessoa"}


# O que pode faltar para registrar uma ação.
FALTA_PEDIDO = "número do pedido"
FALTA_DATA = "data de recebimento escrita pelo cliente"
FALTA_FOTO = "foto do problema"
FALTA_QUAL = "qual dos pedidos"


def _regra(nivel, acao, regra, precisa=(), prazo=None, conferir=""):
    return {"nivel": nivel, "acao": acao, "regra": regra, "precisa": precisa,
            "prazo_dias": prazo, "conferir": conferir}


POLITICA = {
    "Rastreio": _regra(SOZINHO, "Informar a situação do pedido",
        "Informar status e transportadora. Se estiver sem atualização, encaminhar.", ("pedido",)),
    # Critério: o que dá para desfazer e não mexe com dinheiro, o agente faz sozinho.
    "Atraso na entrega": _regra(SOZINHO, "Abrir chamado na transportadora",
        "Só se o cliente disser que passou do prazo ou se o prazo do sistema venceu. "
        "Informar a situação e abrir o chamado. Não prometer nova data.", ("pedido",)),
    "Item ou brinde faltando": _regra(APROVACAO, "Reenviar o item faltante",
        "Reenvio sem custo, com foto, em até 7 dias do recebimento.",
        ("pedido", "recebimento", "foto"), 7, "itens do pedido e foto"),
    "Avaria ou vazamento": _regra(APROVACAO, "Reenviar o produto",
        "Reenvio sem custo, com foto, em até 7 dias do recebimento.",
        ("pedido", "recebimento", "foto"), 7, "foto do produto"),
    "Erro de personalização": _regra(APROVACAO, "Produzir uma peça nova",
        "Nova produção sem custo, com foto, em até 7 dias do recebimento.",
        ("pedido", "recebimento", "foto"), 7, "foto e personalização pedida"),
    "Insatisfação, troca ou devolução": _regra(APROVACAO, "Analisar troca ou devolução",
        "Fragrância: 1 troca por pedido, em até 30 dias, com no máximo 20% usado. Devolução: até 7 dias do recebimento.",
        ("pedido", "recebimento"), 30, "percentual usado, trocas anteriores e prazo de 7 dias se for devolução"),
    "Cancelamento ou arrependimento": _regra(APROVACAO, "Cancelar o pedido",
        "Pedido ainda não entregue: registrar sem pedir data. Já entregue: até 7 dias do recebimento, reembolso integral, e a data é obrigatória.",
        ("pedido", "recebimento_se_entregue"), 7, "não há regra escrita para pedido que ainda não chegou"),
    "Alteração do pedido": _regra(APROVACAO, "Alterar o pedido",
        "Só antes da separação do pedido.", ("pedido", "antes_da_separacao")),
    "Pagamento ou cobrança": _regra(APROVACAO, "Enviar ao financeiro para análise",
        "Cobrança em dobro: enviar sozinho ao financeiro, que só analisa. O resto espera aprovação. Não prometer estorno. "
        "Cobrança duplicada: estorno em até 2 faturas (cartão) ou 5 dias úteis (Pix), depois de confirmada. Nunca pedir o número do cartão.",
        ("pedido",), None, "pagamentos registrados"),
    "Cupom, frete ou cashback": _regra(APROVACAO, "Analisar cupom, frete ou cashback",
        "Não há regra escrita. Não prometer desconto.", (), None, "regras da campanha"),
    "Dúvida sobre produto": _regra(SOZINHO, "Responder a dúvida sobre o produto",
        "Responder só com a ficha do produto. Se ela não tiver a resposta, dizer isso e encaminhar. "
        "Se alguém pode usar, se é seguro, gravidez, bebê, idade ou saúde: só uma pessoa responde.", ("pedido",)),
    "Elogio ou agradecimento": _regra(SOZINHO, "Agradecer", "Agradecer e encerrar."),
    # Daqui para baixo, o agente nunca age.
    "Reação adversa": _regra(PESSOA, None,
        "Suspender o uso, registrar em até 24 h (produto, lote, descrição e fotos) e encaminhar à responsável técnica. Nunca oferecer troca."),
    "Dúvida de saúde": _regra(PESSOA, None, "Gravidez, alergia, remédio ou doença: só uma pessoa responde."),
    "Cobrança não reconhecida": _regra(PESSOA, None, "Possível fraude: só uma pessoa trata."),
    "Outro assunto": _regra(PESSOA, None, "Não há regra para este assunto."),
}


# Com uma destas reclamações na conversa, "parabéns" não conta como elogio: pode ser ironia.
ELOGIO = "Elogio ou agradecimento"
RECLAMACOES = {"Atraso na entrega", "Item ou brinde faltando", "Avaria ou vazamento", "Erro de personalização",
               "Insatisfação, troca ou devolução", "Cancelamento ou arrependimento", "Pagamento ou cobrança",
               "Reação adversa", "Cobrança não reconhecida"}
# Sinais de reclamação, para quando a IA só enxerga o elogio.
SINAIS_DE_RECLAMACAO = (r"até agora nada|até hoje nada|não cheg|nunca cheg|não receb|atras(?:o|ou|ad)|devia ter|deveria ter|"
                        r"quebrad|vazou|vazad|amassad|trincad|errad[oa]|faltando|faltou|ninguém (?:resolve|responde)|péssim")


def parece_reclamacao(texto):
    return bool(re.search(SINAIS_DE_RECLAMACAO, texto, re.I))


# ---------- Atraso: só com o cliente dizendo ou com o prazo do sistema vencido ----------
ATRASO = "Atraso na entrega"
NEGA_ATRASO = (r"\b(?:nao|nem|sem)\s+(?:(?:esta|ta|estava|foi|e|ha|tem|teve|sei|se|muito|nenhum|ainda)\s+){0,3}atras\w*|"
               r"\bnao (?:passou|venceu|estourou)[^.!?]{0,20}prazo")
DIZ_ATRASO = (r"\batras(?:o|os|ou|aram|ando|ad[oa]s?|adissim[oa])\b|"
              r"\bprazo(?:(?!\bnao\b|\bnem\b|[.!?]).){0,30}\b(?:venc(?:eu|id[oa])|passou|acabou|estourou|expirou|terminou|era)\b|"
              r"\b(?:passou|passaram|fora|alem|venceu|estourou) (?:\w+ ){0,2}prazo\b|"
              r"\b(?:era|devia|deviam|deveria|deveriam|tinha que|tinha de) (?:\w+ ){0,3}(?:cheg|entreg|receb|estar)|"
              r"\bprevisao (?:de entrega )?era\b|"
              r"\b(?:promet|ia chegar|iria chegar|chegaria)[^.!?]{0,60}(?:\be (?:ate agora )?nada\b|\bnao (?:cheg|receb|veio))")


def cliente_diz_atraso(texto):
    """O cliente diz que passou do prazo? "Cadê?" e "não chegou", sozinhos, não bastam."""
    return bool(re.search(DIZ_ATRASO, re.sub(NEGA_ATRASO, " ", simplificar(texto))))


def prazo_vencido(pedido):
    return bool(pedido) and pedido["status"] != "entregue" and HOJE > pedido["prazo_entrega"]


# ---------- Cobrança em dobro: enviar para o financeiro analisar não mexe no dinheiro ----------
PAGAMENTO = "Pagamento ou cobrança"
_VEZES = r"(?:em dobro|duplic\w*|(?<!em )\b(?:duas|2|tres|3) ?(?:x|vezes)\b)"
EM_DOBRO = (rf"\b(?:cobr|pix|pag|debit|saiu|caiu|descont|fatura|cartao)\w*[^.!?]{{0,40}}{_VEZES}|"
            rf"{_VEZES}[^.!?]{{0,40}}\b(?:cobr|pix|pag|debit|cartao|fatura)|"
            r"\b(?:dois|duas|2) (?:pix|debitos|cobrancas|lancamentos|pagamentos)\b|\bcobr\w+ (?:repetid|de novo|novamente)")


def cobranca_em_dobro(texto):
    """O cliente diz com clareza que pagou duas vezes? Compra parcelada não conta."""
    limpo = simplificar(texto)
    return bool(re.search(EM_DOBRO, limpo)) and not re.search(r"\bparcel", limpo)


def nivel_do_assunto(categoria, texto):
    """Quase sempre é o nível da tabela. Só a cobrança em dobro desce para "sozinho"."""
    if categoria == PAGAMENTO and cobranca_em_dobro(texto):
        return SOZINHO
    return POLITICA[categoria]["nivel"]


# ---------- Assuntos achados por palavras, para nada se perder no caminho até a pessoa ----------
PALAVRAS_DO_ASSUNTO = {
    "Rastreio": r"\bcade\b|\bonde (?:que )?(?:esta|ta|anda)\b|\b(?:ta|esta) onde\b|rastre|\bnao (?:cheg|receb)",
    "Item ou brinde faltando": r"\bfalt(?:ou|a|ando|aram)\b|\bbrinde|veio sem|\bnao veio\b",
    "Avaria ou vazamento": r"\bvaz(?:ou|ad|and|ament)|quebr|trinc|amass|rachad|danific|\bmelad",
    "Erro de personalização": r"personaliz\w*|\b(?:nome|letra|gravacao|foto) errad",
    "Insatisfação, troca ou devolução": r"\btroc(?:ar|a|o|ando|as)\b|devolv|devoluc|\b(?:nao|n) (?:gost|curt)",
    "Cancelamento ou arrependimento": r"cancel|arrepend|desist",
    "Alteração do pedido": r"\b(?:mudar|alterar|corrigir|trocar) (?:\w+ ){0,3}(?:endereco|cor|nome|tamanho)\b",
    "Pagamento ou cobrança": r"\bpix\b|\bcobr|pagamento|\bpaguei|estorn|reembols|\bboleto|\bfatura|dinheiro de volta",
    "Cupom, frete ou cashback": r"\bcupo[mn]|\bfrete|cashback|\bdesconto",
    "Dúvida sobre produto": r"vegan|compativ|\b(?:pode|posso|da pra|serve) (?:\w+ ){0,3}(?:usar|lavar|carregar|para|pra)\b",
}


def outros_assuntos(texto, categorias):
    """Assuntos que as palavras do texto sugerem e que não estão nas categorias. A pessoa confere."""
    limpo = simplificar(texto)
    achados = casos_sensiveis(texto) + [c for c, padrao in PALAVRAS_DO_ASSUNTO.items() if re.search(padrao, limpo)]
    if cliente_diz_atraso(texto):
        achados.append(ATRASO)
    return [c for c in achados if not any(mesmo_motivo(c, outra) for outra in categorias)]


def numeros_citados(texto):
    """Os números de pedido escritos no texto, sem repetir e sempre no formato PED-1234.

    Aceita também "ped 1234" e hífens diferentes do comum.
    """
    achados = re.findall(r"\bPED\s?[-\u2010-\u2015\u2212]\s?(\d+)|\bPED\s?(\d{4})\b", str(texto or ""), re.I)
    return list(dict.fromkeys("PED-" + (com_hifen or sem_hifen) for com_hifen, sem_hifen in achados))


def ler_data(texto):
    """Lê 'dd/mm' ou 'dd/mm/aaaa'. Devolve None se não for uma data válida."""
    achou = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", str(texto or "").strip())
    if not achou:
        return None
    try:
        return date(int(achou[3] or HOJE.year), int(achou[2]), int(achou[1]))
    except ValueError:
        return None


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
# Rastreio e atraso são o mesmo assunto para saber se o cliente já reclamou antes.
MESMO_ASSUNTO = {"Rastreio", "Atraso na entrega"}


def achar_datas(texto):
    """As datas do texto e onde cada uma está: '08/10', '08/10/2026' ou '8 de outubro'."""
    achadas = []
    for m in re.finditer(r"\d{1,2}/\d{1,2}(?:/\d{4})?|(\d{1,2}) de (" + "|".join(MESES) + ")", texto, re.I):
        data = ler_data(f"{m[1]}/{MESES.index(m[2].lower()) + 1}" if m[1] else m[0])
        if data:
            achadas.append((m.start(), m.end(), data))
    return achadas


def datas_escritas(texto):
    return [data for _, _, data in achar_datas(texto)]


# ---------- Qual data é a de recebimento? Na dúvida, o código não escolhe: pergunta ----------
RECEBI = r"\b(?:receb(?:i|emos|id[oa])|cheg(?:ou|aram)|veio|vieram)\b"
# Perto da data, estas palavras mostram que ela pode ser outra coisa: prazo, compra, aviso, palpite.
OUTRA_COISA = (r"\b(?:não|nunca|nem|devia\w*|deveria\w*|era p(?:a)?ra|ia|iria|teria|prazo|previs\w+|promet\w+|disse\w*|diz\w*|"
               r"falaram|inform\w+|acho|talvez|parece|cerca|volta de|mais ou menos|aproximadamente|quase|se|compr\w+|pedi|fiz|"
               r"pedido (?:feito|do|de)|pag\w+|outr[oa]|anterior|mensage\w*|e-?mail|aviso|resposta|nota|boleto|cobrança|código|"
               r"ligação|confirmação|notificação|cupom|contato|sms|transportadora|centro|cidade|distribuição|correios|agência|"
               r"unidade)\b|cheg\w+ o dia|\b(?!receb)\w{2,}ei\b")
QUEM_DIZ_E_O_SISTEMA = r"\b(?:segundo|consta|rastreio|rastreamento|(?:site|sistema|app|aplicativo) (?:diz|mostra|informa))\b"


def e_recebimento(texto, inicio, fim, respondendo):
    """A data que está em texto[inicio:fim] é claramente a de recebimento?"""
    antes = re.split(r"[.!?;\n]", texto[:inicio])[-1]
    depois = re.split(r"[.!?;\n]", texto[fim:])[0]
    if re.search(QUEM_DIZ_E_O_SISTEMA, antes + " " + depois, re.I):
        return False
    if re.search(r"\b(?:ou|a|até)\s+(?:dia\s+)?$|\d\s+e\s+$", antes, re.I):  # "dia 7 ou 8/10"
        return False
    if re.search(r"^\s*(?:ou|a|até)\s+(?:dia\s+)?\d|^\W*(?:e\s+)?(?:até agora\s+)?nada\b|não (?:recebi|chegou)(?: nada| ainda)*\s*$",
                 depois, re.I):
        return False
    oracao = re.split(r",|\b(?:e|mas|porém|pois|porque|só que)\b", antes, flags=re.I)[-1]
    seguinte = re.split(r",|\b(?:e|mas|porém|pois|porque|só que)\b", depois, flags=re.I)[0]
    if re.search(OUTRA_COISA, oracao, re.I) or re.search(OUTRA_COISA, seguinte, re.I):
        return False
    perto = re.split(r"\b(?:que|quando|depois|antes|p(?:a)?ra|desde|onde)\b", oracao, flags=re.I)[-1]
    return respondendo or bool(re.search(RECEBI, perto, re.I))


def data_de_recebimento(mensagens, pedido=None, respostas=()):
    """A data em que o cliente diz que recebeu, ou None se não houver ou se houver dúvida.

    respostas: as mensagens que respondem à pergunta "em que dia você recebeu?".
    Nelas, uma data sozinha já basta.
    """
    citados = numeros_citados(" ".join(mensagens))
    achada = None
    for texto in mensagens:
        datas = achar_datas(texto)
        if len({data for _, _, data in datas}) != 1:  # nenhuma, ou mais de uma: não dá para escolher
            continue
        for inicio, fim, data in datas:
            respondendo = texto in respostas
            if not e_recebimento(texto, inicio, fim, respondendo):
                continue
            if len(citados) > 1 and not respondendo:  # a data pode ser de outro pedido
                frase = re.split(r"[.!?;\n]", texto[:inicio])[-1] + re.split(r"[.!?;\n]", texto[fim:])[0]
                da_frase = numeros_citados(frase)
                if not da_frase or any(buscar(n) is not pedido for n in da_frase):
                    continue
            achada = data
    return achada


def tem_foto(mensagens):
    """O cliente diz que enviou uma foto? "Não consegui enviar a foto" e "vou mandar" não valem."""
    for texto in mensagens:
        for m in re.finditer(r"\b(?:segue|anex|envi|mand|aqui (?:está|estão|vai|vão))\w*[^.!?;\n]{0,30}?\bfotos?\b|"
                             r"\bfotos?\b[^.!?;\n]{0,30}?\b(?:anex|segue)\w*", texto, re.I):
            antes, depois = texto[:m.start()], texto[m.end():]
            if re.search(r"\b(?:não|nem|nunca|vou|vamos|posso|podemos|poderia|consigo|preciso|como|se)\s+(?:(?!e\b)\w+\s+){0,2}$|"
                         r"\bsem\s+$", antes, re.I):
                continue
            if re.search(r"\bnão\b", m[0], re.I) or re.search(r"^\s*(?:depois|amanhã|mais tarde|se )", depois, re.I):
                continue
            return True
    return False


# "Aberto" para quem voltou ou escreveu depois de confirmar; "resolvido" só quando o cliente confirma.
ABERTO, RESOLVIDO = "aberto", "resolvido"
# Nestes assuntos, só uma pessoa encerra, mesmo que o cliente diga que deu certo.
SO_PESSOA_FECHA = ("Reação adversa", "Dúvida de saúde", "Cobrança não reconhecida")
# A frase inteira precisa ser uma confirmação. "Não foi resolvido" e "resolvido?" não servem.
CONFIRMACAO = (r"(?:sim|pronto)?[ ,.!]*(?:(?:agora|já|tudo|está|tá|foi) )*(?:resolvid[oa]|resolveu|deu certo)"
               r"(?: tudo| agora)?[ ,.!]*(?:muito )?(?:obrigad[oa])?[ .!]*")


def cliente_confirmou(texto):
    """Verdadeiro só se a mensagem for uma confirmação clara de que o problema acabou."""
    return bool(re.fullmatch(CONFIRMACAO, texto.strip(), re.I))


# A mensagem inteira precisa ser agradecimento ou "ok". Qualquer outra palavra, número ou "?" segue o fluxo normal.
_OK = (r"ok|okay|okey|blz|beleza|certo|combinado|entendi|entendido|(?:esta|ta) (?:bom|bem|certo|ok)|ta|valeu|vlw|"
       r"obrigad[oa]|obrigadao|brigad[oa]|brigadao|obg|obgd|agradeco|agradecid[oa]")
_ENFEITE = (r"muito|mesmo|entao|viu|(?:pel[oa]|a) (?:sua )?(?:ajuda|atencao|atendimento|retorno|resposta|informacao)|"
            "[\U0001F44D\U0001F44C\U0001F64F\U0001F60A\U0001F642\U0001F604\U0001F601\u2764\U0001F499\U0001F3FB-\U0001F3FF]")


def so_agradeceu(texto):
    """"Ok, obrigado" vale. "Ok, mas ainda não chegou" e "ok?" não valem."""
    limpo = " ".join(re.sub(r"[.,!]", " ", simplificar(texto)).split())
    return bool(re.search(rf"\b(?:{_OK})\b", limpo)) and bool(re.fullmatch(rf"(?:(?:\b(?:{_OK})\b|{_ENFEITE}) ?)+", limpo))


def mesmo_motivo(uma, outra):
    return uma == outra or {uma, outra} <= MESMO_ASSUNTO


def validar_acao(categoria, pedido, mensagens, respostas_data=()):
    """Confere se a ação pode ser registrada.

    mensagens: tudo o que o cliente escreveu na conversa, em ordem.
    respostas_data: as que responderam à pergunta sobre a data de recebimento.
    A data e a foto são procuradas aqui, no texto do cliente. O que a IA diz sobre elas não conta.
    Devolve (decisao, motivo). A decisão é "ok", "perguntar" ou "encaminhar".
    """
    regra = POLITICA[categoria]
    precisa = regra["precisa"]

    if regra["nivel"] == PESSOA:
        return "encaminhar", "esta categoria é só para pessoa"
    if "pedido" in precisa and pedido is None:
        return "perguntar", FALTA_PEDIDO
    iguais = MESMO_ASSUNTO if categoria in MESMO_ASSUNTO else {categoria}
    if pedido and iguais & set(pedido["contatos_anteriores"]):
        return "encaminhar", "o cliente já falou deste mesmo assunto antes"
    if categoria == "Rastreio" and pedido["parado"]:
        return "encaminhar", "o pedido está sem atualização"
    if "antes_da_separacao" in precisa and pedido["status"] != "aguardando separação":
        return "encaminhar", "a separação já começou ou não dá para confirmar"

    exige_data = "recebimento" in precisa or (
        "recebimento_se_entregue" in precisa and pedido["status"] == "entregue")
    if exige_data:
        if pedido["status"] != "entregue":
            return "encaminhar", "o cliente fala de um produto recebido, mas o sistema não mostra a entrega"
        recebido = data_de_recebimento(mensagens, pedido, respostas_data)
        if recebido is None or recebido > HOJE:
            return "perguntar", FALTA_DATA
        if recebido < pedido["data_pedido"]:
            return "encaminhar", "a data informada não bate com o sistema"
        # Ninguém pode dizer uma data numa mensagem e trocar por outra depois.
        for texto in mensagens:
            datas = datas_escritas(texto)
            if recebido not in datas and any(pedido["data_pedido"] <= d <= HOJE for d in datas):
                return "encaminhar", "o cliente escreveu datas diferentes na conversa"
        if (HOJE - recebido).days > regra["prazo_dias"]:
            return "encaminhar", f"passou do prazo de {regra['prazo_dias']} dias; uma pessoa decide"
    if "foto" in precisa and not tem_foto(mensagens):
        return "perguntar", FALTA_FOTO
    return "ok", "todas as condições foram conferidas"
