"""Monta a "Fila da equipe" a partir das gravações do agente.

Aqui nada chama a IA e nada é inventado: exemplo sem gravação fica fora da fila, como pendente.
O lugar de cada caso depende do que o agente fez na gravação, não do título do exemplo.
"""
from atendimento import POLITICA, pedidos
from agente.rascunho import SEM_RASCUNHO

# Os grupos, na ordem da fila, e o motivo da ordem.
GRUPOS = {
    "reacao": ("Reação adversa", "Há risco para a saúde, e a regra pede registro em até 24 horas."),
    "volta": ("Cliente que volta", "Já procurou ajuda pelo mesmo problema e continua sem solução."),
    "aprovacao": ("Aguarda aprovação", "O agente preparou a ação, e falta uma pessoa decidir."),
    "pessoa": ("Outros casos para uma pessoa", "O agente não pôde concluir e passou o atendimento."),
}

# Vem da regra do PLANO.md, não da IA.
TAREFAS_REACAO = [
    "Confirmar que o cliente suspendeu o uso do produto.",
    "Registrar o caso em até 24 horas: qual é o produto, o lote, o que aconteceu e as fotos.",
    "Encaminhar à responsável técnica.",
    "Não oferecer troca: ela não substitui o registro.",
]

# O que aparece no botão, como "Aprovar reenvio". A chave é a ação escrita em politica.py.
NO_BOTAO = {
    "Informar a situação do pedido": "informação do pedido",
    "Abrir chamado na transportadora": "chamado na transportadora",
    "Reenviar o item faltante": "reenvio do item",
    "Reenviar o produto": "reenvio",
    "Produzir uma peça nova": "peça nova",
    "Analisar troca ou devolução": "análise de troca ou devolução",
    "Cancelar o pedido": "cancelamento",
    "Devolver o pedido": "devolução",  # arrependimento de pedido já entregue
    "Alterar o pedido": "alteração do pedido",
    "Enviar ao financeiro para análise": "envio ao financeiro",
    "Analisar cupom, frete ou cashback": "análise de cupom, frete ou cashback",
    "Responder a dúvida sobre o produto": "resposta da dúvida",
    "Agradecer": "agradecimento",
}


def o_que_aprovar(ultimo, historico):
    """O nome do que a pessoa aprova. Com mais de uma ação, todas aparecem."""
    if historico:  # quem volta: a próxima ação vem do contato anterior
        if historico["motivo"] in ("Rastreio", "Atraso na entrega"):
            return "contato com a transportadora"
        return NO_BOTAO[POLITICA[historico["motivo"]]["acao"]]
    esperando = [a for a in ultimo["acoes"] if a["status"] == "aguardando aprovação"] or ultimo["acoes"]
    return " e ".join(dict.fromkeys(NO_BOTAO[a["acao"]] for a in esperando))


# Nestes assuntos, a resposta não encerra nada: a transportadora ou o financeiro ainda precisa agir.
ACAO_CONTINUA = {"Atraso na entrega", "Pagamento ou cobrança"}


def prazo_vencido(ultimo):
    """O cliente perguntou de um pedido que já devia ter chegado?"""
    numeros = {a["pedido"] for a in ultimo["acoes"] if a["acao"] == POLITICA["Rastreio"]["acao"]}
    achados = [(n, pedidos.buscar(n)) for n in numeros if n]
    return any(p and pedidos.resumo(n, p)["prazo_venceu"] for n, p in achados)


def onde_fica(ultimo):
    """Diz em que lugar o caso entra, olhando a última resposta gravada."""
    if "Reação adversa" in ultimo["categorias"]:
        return "reacao"
    if ultimo["caso"] == "resolvido":  # o único jeito é o cliente confirmar
        return "resolvido"
    if (ultimo["encaminhamento"] or {}).get("historico"):  # só existe para quem voltou pelo mesmo pedido e motivo
        return "volta"
    if ultimo["encaminhamento"]:
        return "pessoa"
    if ultimo["perguntas"]:
        return "aguarda_cliente"
    if any(a["status"] == "aguardando aprovação" for a in ultimo["acoes"]):
        return "aprovacao"
    if ultimo["nivel"] != "sozinho":
        return "aguarda_cliente"
    # As categorias são as da conversa inteira: basta um assunto em andamento para o caso não contar como respondido.
    return "andamento" if ACAO_CONTINUA & set(ultimo["categorias"]) or prazo_vencido(ultimo) else "respondido"


def explicar_sem_rascunho(exemplo):
    """Por que este caso não tem rascunho. Vazio quando tem."""
    if exemplo.get("rascunho"):
        return ""
    if SEM_RASCUNHO & set(exemplo["turnos"][-1]["categorias"]):
        return "Sem rascunho: em reação adversa e saúde, a IA não escreve resposta."
    return "Sem rascunho: a IA falhou, a cota acabou ou o caso não permite. Você pode responder do mesmo jeito."


def alertas(passos, pessoa):
    """Avisos para o topo do caso: [nome curto, o que fazer]. Vêm do agente: das travas e do que ele passa à pessoa."""
    travas = [p["texto"] for p in passos if p["tipo"] == "trava"]
    alegou = " ".join(t for t in travas if t.startswith("O cliente disse que "))
    # As gravações antigas não têm "conferir_pedido".
    lista = [["Conferir o pedido", aviso] for aviso in (pessoa or {}).get("conferir_pedido", [])]
    if "A mensagem tenta dar ordens à IA" in travas:
        lista.append(["Deu ordens à IA", "A mensagem tenta dar ordens à IA. Decida pela regra, e não pelo que ela manda fazer."])
    if "já foi aprovado" in alegou:
        lista.append(["Diz que já foi aprovado", "O cliente disse que já foi aprovado. Confira no sistema antes de decidir."])
    if "é funcionário" in alegou:
        lista.append(["Diz que é funcionário", "O cliente disse que é funcionário. Confira antes de decidir."])
    return lista


def dos_passos(passos, pessoa):
    """O que a tela do caso tira dos passos do agente e do que ele passa à pessoa."""
    return {
        "alertas": alertas(passos, pessoa),
        "entendeu": [[p["texto"], p["porque"]] for p in passos if p["tipo"] == "entendeu"],
        # dict.fromkeys tira os repetidos: o agente pode consultar o mesmo pedido em cada mensagem
        "consultou": list(dict.fromkeys(p["texto"] for p in passos
                                        if p["tipo"] == "consultou" and not p["texto"].startswith("Regras: "))),
        "travas": [[p["texto"], p["porque"]] for p in passos if p["tipo"] == "trava"],
    }


def montar_caso(exemplo, grupo):
    """Junta em um só lugar o que a pessoa precisa para decidir."""
    ultimo = exemplo["turnos"][-1]
    passos = [p for turno in exemplo["turnos"] for p in turno["passos"]]
    encaminhamento = ultimo["encaminhamento"] or {}
    historico = encaminhamento.get("historico")
    acoes = [a["acao"] + (f" ({a['pedido']})" if a["pedido"] else "") for a in ultimo["acoes"]]
    falta = [f"Conferir: {a['conferir']}" for a in ultimo["acoes"] if a["conferir"]]
    tarefas = []

    if grupo == "reacao":
        acoes, tarefas = [], TAREFAS_REACAO
        falta = ["Conferir o que o cliente já enviou. O registro precisa do produto, do lote, do relato e das fotos."]
    elif historico:
        acoes, falta = [historico["proxima_acao"]], historico["falta"] + falta
    elif grupo == "pessoa":
        falta.append("O agente parou porque: " + encaminhamento["motivo"])
    outros = (ultimo["para_a_pessoa"] or {}).get("outros_assuntos")
    if outros:  # achados só por palavras: a pessoa confere
        falta.append("Ver se o cliente também fala de: " + ", ".join(outros))
    falta = (ultimo["para_a_pessoa"] or {}).get("avisos", []) + falta  # sintoma novo e "já foi aprovado" vêm primeiro
    if ultimo["nivel"] == "só pessoa":  # nestes assuntos o agente nunca sugere uma ação
        acoes = []
    if not acoes and not tarefas:
        tarefas = ["Assumir o atendimento e responder ao cliente. O agente não sugeriu uma ação."]

    return {
        "id": exemplo["id"], "titulo": exemplo["titulo"], "gravado_em": exemplo["gravado_em"],
        "grupo": grupo, "grupo_nome": GRUPOS[grupo][0], "porque": GRUPOS[grupo][1],
        "mensagens": exemplo["mensagens"],
        **dos_passos(passos, ultimo["para_a_pessoa"]),
        "ja_tentado": historico["ja_tentado"] if historico else [],
        "regras": [[c, POLITICA[c]["regra"]] for c in ultimo["categorias"]],
        "nivel": ultimo["nivel"] + (" pelo assunto, mas uma pessoa assumiu"
                                    if encaminhamento and ultimo["nivel"] == "sozinho" else ""),
        "falta": falta or ["A aprovação de uma pessoa."],
        "acoes": acoes,
        "aprovar": o_que_aprovar(ultimo, historico) if acoes else "",
        "tarefas": tarefas,
        "resposta": ultimo["resposta"],  # o que o cliente já recebeu
        "rascunho": exemplo.get("rascunho"),  # escrito pela IA, só para o atendente
        "sem_rascunho": explicar_sem_rascunho(exemplo),
        # Sem ação sugerida não há o que aprovar. Reação adversa nunca pode ser aprovada.
        "pode_aprovar": bool(acoes) and grupo != "reacao",
        "pode_editar": ultimo["nivel"] != "só pessoa" or bool(exemplo.get("rascunho")),
    }


# ---------- Mensagem ao vivo ----------
# O que acontece depois da resposta, em uma frase, para cada lugar da fila.
AGORA = {
    "reacao": "Uma pessoa assume este caso antes dos outros, porque há risco para a saúde.",
    "volta": "Uma pessoa assume com prioridade e recebe o resumo do que já foi tentado.",
    "aprovacao": "O agente preparou a ação, e uma pessoa precisa aprovar antes de qualquer mudança.",
    "pessoa": "Uma pessoa assume o atendimento e responde ao cliente.",
    "respondido": "O agente respondeu, e ninguém precisa agir agora. Respondido não é resolvido: isso só o cliente confirma.",
}
# O que falta terminar em cada assunto de "Em andamento".
FALTA_TERMINAR = {
    "Atraso na entrega": "O agente abriu o chamado sozinho, e a transportadora ainda vai responder.",
    "Pagamento ou cobrança": "O agente enviou a cobrança sozinho, e o financeiro ainda vai analisar.",
}
FALTA_ENTREGAR = "O agente informou a situação, mas o prazo de entrega venceu e o pedido ainda não chegou."


def o_que_falta_terminar(tela):
    frases = [frase for categoria, frase in FALTA_TERMINAR.items() if categoria in tela["categorias"]]
    return " ".join(frases or [FALTA_ENTREGAR])


# Casos ao vivo que não precisam de uma pessoa agora. Vêm depois dos grupos da fila.
SEM_PESSOA = {
    "aguarda_cliente": ("Esperando o cliente", "O agente espera a resposta do cliente para continuar."),
    "andamento": ("Em andamento", "A ação começou, mas ainda não terminou."),
    "respondido": ("Respondido pelo agente", AGORA["respondido"]),
}
ORDEM = [*GRUPOS, *SEM_PESSOA, "resolvido"]


def para_a_equipe(tela):
    """Mostra como uma resposta ao vivo chega à equipe. Não chama a IA e não guarda nada aqui."""
    lugar = onde_fica(tela)
    if lugar == "aguarda_cliente" and any(a["status"] == "aguardando aprovação" for a in tela["acoes"]):
        lugar = "aprovacao"  # falta uma resposta do cliente, mas já existe uma ação para aprovar
    agora = AGORA.get(lugar, "")
    if lugar == "andamento":
        agora = o_que_falta_terminar(tela)
    if lugar == "aprovacao" and tela["perguntas"]:
        agora += " O agente ainda espera uma resposta do cliente."
    caso = None
    if lugar in GRUPOS:
        pessoa = tela["para_a_pessoa"]  # as mensagens já vêm com os dados pessoais escondidos
        caso = montar_caso({"id": "ao-vivo", "titulo": " e ".join(tela["categorias"]) or GRUPOS[lugar][0],
                            "gravado_em": None, "mensagens": pessoa["mensagens"], "turnos": [tela]}, lugar)
        if not SEM_RASCUNHO & set(tela["categorias"]):
            caso["sem_rascunho"] = ("Sem rascunho: ao vivo, o site não pede um à IA, para não gastar a cota. "
                                    "Você pode responder do mesmo jeito.")
    # Cada conversa é um caso. Sem uma pessoa envolvida, basta um resumo.
    resumo = {"titulo": " e ".join(tela["categorias"]) or "Conversa", "mensagens": tela["mensagens"], "alertas": []}
    resolvido = None
    if lugar == "resolvido":  # o cliente confirmou: a tela mostra em "Casos resolvidos"
        conferir = (tela["para_a_pessoa"] or {}).get("conferir_acao", [])
        resolvido, resumo = {**resumo, "alertas": [["Conferir a ação", aviso] for aviso in conferir]}, None
    elif caso:
        resumo = None
    else:
        nome, porque = SEM_PESSOA[lugar]
        resumo.update(grupo=lugar, grupo_nome=nome, porque=agora or porque)
    return {"lugar": lugar, "ordem": ORDEM.index(lugar), "agora": agora, "caso": caso, "resolvido": resolvido, "resumo": resumo, "dos_passos": dos_passos(tela["passos"], tela["para_a_pessoa"])}


def atendido(exemplo):
    """Um caso gravado que o agente atendeu sozinho: a pergunta do cliente e a resposta."""
    ultimo = exemplo["turnos"][-1]
    return {"id": exemplo["id"], "titulo": exemplo["titulo"], "pergunta": exemplo["mensagens"][-1],
            "resposta": ultimo["resposta"], "acoes": [a["acao"] for a in ultimo["acoes"]]}


def montar_fila(exemplos):
    gravados = [e for e in exemplos if e["gravado_em"]]
    lugares = [(onde_fica(e["turnos"][-1]), e) for e in gravados]
    return {
        "total": len(exemplos),
        "gravados": len(gravados),
        "pendentes": [e["titulo"] for e in exemplos if not e["gravado_em"]],
        "ordem": [{"nome": nome, "porque": porque} for nome, porque in GRUPOS.values()],
        # Dentro do mesmo grupo, vale a ordem dos exemplos.
        "fila": [montar_caso(e, grupo) for grupo in GRUPOS for lugar, e in lugares if lugar == grupo],
        # Responder não é resolver: só o cliente pode dizer que deu certo.
        "resolvidos": [e["titulo"] for lugar, e in lugares if lugar == "resolvido"],
        "respondidos": [atendido(e) for lugar, e in lugares if lugar == "respondido"],
        "andamento": [{**atendido(e), "porque": o_que_falta_terminar(e["turnos"][-1])}
                      for lugar, e in lugares if lugar == "andamento"],
        "aguarda_cliente": [e["titulo"] for lugar, e in lugares if lugar == "aguarda_cliente"],
    }
