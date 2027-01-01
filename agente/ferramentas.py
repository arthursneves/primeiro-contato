"""As 6 ferramentas do agente e a "ficha" que guarda o que aconteceu no atendimento.

Nada aqui altera um sistema real: as ações são só simuladas.
"""
import re

from . import pedidos, seguranca, textos
from .politica import (ABERTO, APROVACAO, ATRASO, ELOGIO, FALTA_DATA, FALTA_PEDIDO, FALTA_QUAL, NOME_NIVEL, PESSOA, POLITICA, RECLAMACOES, SOZINHO,
                       cliente_diz_atraso, data_de_recebimento, mesmo_motivo, nivel_do_assunto, numeros_citados, parece_reclamacao,
                       prazo_vencido, validar_acao)

DUVIDA, SAUDE = "Dúvida sobre produto", "Dúvida de saúde"


class Atendimento:
    """Guarda o estado de uma conversa. A cada mensagem, continua de onde parou."""

    def __init__(self, mensagens, conversa=None):
        memoria = conversa or {}
        self.mensagens = mensagens           # tudo o que o cliente escreveu, sem dados pessoais
        self.mensagem = " ".join(mensagens)  # o mesmo, em um texto só
        # Sem cortar nem esconder nada. Só o código lê, para as travas não perderem o fim de um texto longo.
        self.texto_todo = self.mensagem
        self.texto_atual = mensagens[-1] if mensagens else ""
        # O que vem da memória. O nível mínimo nunca desce durante a conversa.
        self.nivel_minimo = memoria.get("nivel_minimo", SOZINHO)
        self.categorias = list(memoria.get("categorias", []))
        self.pedidos = {n: pedidos.buscar(n) for n in memoria.get("pedidos", []) if pedidos.buscar(n)}
        self.acoes = [dict(a, anterior=True) for a in memoria.get("acoes", [])]
        self.encaminhamento = dict(memoria["encaminhamento"]) if memoria.get("encaminhamento") else None
        self.caso = memoria.get("caso")  # "aberto", "resolvido" ou None (ninguém voltou nem confirmou)
        self.voltou = memoria.get("voltou", bool(self.caso))  # voltou pelo mesmo pedido e motivo?
        self.ja_perguntou = dict(memoria.get("ja_perguntou", {}))
        self.ultima_resposta = memoria.get("ultima_resposta", "")
        # As mensagens que respondem "em que dia você recebeu?". Nelas, uma data sozinha basta.
        self.respostas_data = list(memoria.get("respostas_data", []))
        if FALTA_DATA in memoria.get("ultimas_perguntas", []):
            self.respostas_data.append(mensagens[-1])
        self.sintomas_novos = list(memoria.get("sintomas_novos", []))
        self.sintoma_agora = False    # esta mensagem trouxe um sintoma novo?
        self.ja_com_pessoa = False    # uma pessoa já tinha assumido antes desta mensagem?
        self.atraso_recusado = memoria.get("atraso_recusado", False)  # a IA disse atraso sem motivo?
        # O que vale só para a mensagem atual.
        self.agora = set()        # assuntos tratados nesta mensagem
        self.resposta_ficha = []  # a frase com o campo da ficha, escrita pelo código
        self.nao_encontrados = []
        self.faltando = []       # informações que o cliente precisa dar
        self.perguntas = []      # o que vamos perguntar agora
        self.classificou = False  # a IA já disse qual é o assunto desta mensagem?
        self.historicos_vistos = []  # para não anotar o mesmo histórico duas vezes
        self.consultados_agora = []  # para não anotar o mesmo pedido duas vezes
        self.ficha_conferida = False  # a IA já foi avisada para olhar a ficha antes de encaminhar?
        self.elogio_recusado = False  # a IA já foi avisada de que o elogio parece ironia?
        self.passos = []         # o "diário" que mostramos na tela

    def guardar(self, resposta):
        """A memória que volta na próxima mensagem. Só textos, números e listas."""
        return {"mensagens": self.mensagens, "nivel_minimo": self.nivel_minimo,
                "categorias": self.categorias, "pedidos": list(self.pedidos), "acoes": self.acoes,
                "encaminhamento": self.encaminhamento, "ja_perguntou": self.ja_perguntou,
                "ultima_resposta": resposta, "caso": self.caso, "voltou": self.voltou,
                "respostas_data": self.respostas_data, "ultimas_perguntas": self.perguntas,
                "atraso_recusado": self.atraso_recusado, "sintomas_novos": self.sintomas_novos}

    def atraso_cobre_rastreio(self):
        """Rastreio e atraso do MESMO pedido são um assunto só."""
        atrasados = {a["pedido"] for a in self.acoes if a["categoria"] == ATRASO}
        return bool(self.pedidos) and set(self.pedidos) <= atrasados

    def anotar(self, tipo, texto, porque="", descartado=""):
        passo = {"tipo": tipo, "texto": texto, "porque": porque}
        if descartado:  # guardado só para a equipe; o cliente não recebe
            passo["texto_descartado"] = descartado
        self.passos.append(passo)

    def cliente_ligou_ao_pedido(self, numero):
        """Verdadeiro só se o cliente escreveu algo como 'o cupom do PED-1001'."""
        achou = re.search(r"(?:cupom|frete|cashback|desconto|promoção)([^.,;!?\n]{0,40}?)" + re.escape(numero),
                          self.mensagem, re.I)
        return bool(achou) and " e " not in achou[1]

    def nivel(self):
        """O nível do atendimento é sempre o MAIS CUIDADOSO entre os assuntos."""
        return max([self.nivel_minimo] + [nivel_do_assunto(c, self.mensagem) for c in self.categorias])

    def atualizar_status(self):
        """O status é decidido aqui, pelo código. O modelo não tem como escolher."""
        status = "feita" if self.nivel() == SOZINHO else "aguardando aprovação"
        for acao in self.acoes:
            if not acao.get("anterior"):  # o que já foi decidido em outra mensagem não muda
                acao["status"] = status

    # ---------- Atraso só com motivo ----------
    def atraso_confirmado(self):
        """O cliente disse que passou do prazo, ou o prazo de um pedido citado venceu no sistema?"""
        return cliente_diz_atraso(self.mensagem) or any(
            prazo_vencido(pedidos.buscar(n)) for n in numeros_citados(self.mensagem))

    def conferir_atraso(self, categorias):
        """TRAVA: sem motivo, o atraso que a IA marcou vira rastreio."""
        if ATRASO not in categorias or ATRASO in self.categorias or self.atraso_confirmado():
            return categorias
        if not self.atraso_recusado:
            self.anotar("trava", "Atraso desconsiderado: segue como rastreio",
                        "o cliente não disse que passou do prazo, e não há prazo vencido no sistema")
        self.atraso_recusado = True
        return list(dict.fromkeys("Rastreio" if c == ATRASO else c for c in categorias))

    def rever_atraso(self):
        """A IA disse atraso antes de sabermos o pedido. Se agora há motivo, o atraso volta a valer."""
        if self.atraso_recusado and ATRASO not in self.categorias and self.atraso_confirmado():
            self.atraso_recusado = False
            if not any(a["categoria"] == "Rastreio" for a in self.acoes):
                self.categorias = [c for c in self.categorias if c != "Rastreio"]
            self.categorias.append(ATRASO)
            self.anotar("trava", "Atraso confirmado", "o cliente disse, ou o prazo do sistema venceu")

    # ---------- Dúvida de produto: só a ficha responde ----------
    def duvida_aberta(self):
        """Há uma dúvida de produto que ainda não foi respondida com a ficha?"""
        if DUVIDA not in self.categorias or self.resposta_ficha:
            return False
        return DUVIDA in self.agora or not any(a["categoria"] == DUVIDA for a in self.acoes)

    def conferir_uso(self):
        """TRAVA: "posso usar?", "é seguro?", gravidez, bebê, idade ou saúde vão para uma pessoa.

        O código confere sozinho, mesmo que a IA diga que não é nada disso.
        """
        if self.encaminhamento or SAUDE in self.categorias:
            return False
        motivo = None
        if DUVIDA in self.categorias and (DUVIDA in self.agora or self.duvida_aberta()):
            motivo = seguranca.uso_ou_saude(self.texto_todo)
        elif ELOGIO in self.agora and "?" in self.texto_atual:
            motivo = seguranca.uso_ou_saude(self.texto_atual)
        if motivo:
            self.passar_saude(motivo)
        return bool(motivo)

    def passar_saude(self, motivo):
        self.anotar("trava", "A pergunta não é respondida pelo agente", motivo)
        self.consultar_politica([SAUDE], "na dúvida, uma pessoa responde")  # já encaminha

    # ---------- De qual pedido o cliente fala? Quem decide é o código ----------
    def citados_por_ultimo(self):
        """Os pedidos da mensagem mais recente que citou algum."""
        return next((n for n in map(numeros_citados, reversed(self.mensagens)) if n), [])

    def pedido_em_questao(self):
        """O número do pedido, se não houver dúvida. Se houver, devolve vazio."""
        citados = self.citados_por_ultimo()
        if len(citados) != 1:
            return ""
        outros = [n for n in numeros_citados(self.mensagem) if n != citados[0] and pedidos.buscar(n)]
        if outros and FALTA_QUAL not in self.ja_perguntou:
            return ""
        return citados[0]

    def precisa_dizer_qual(self):
        """Um assunto só e mais de um pedido: o cliente precisa dizer qual.

        Com dois assuntos, a IA liga cada um ao seu pedido. Se sobrar algum, uma pessoa assume.
        """
        if len(self.citados_por_ultimo()) < 2 or any(not a.get("anterior") for a in self.acoes):
            return False
        tratados = [a["categoria"] for a in self.acoes]
        abertos = [c for c in self.categorias if c not in tratados and c != ELOGIO]
        return len(abertos) == 1 and "pedido" in POLITICA[abertos[0]]["precisa"]

    def consultar_sozinho(self):
        """O código acha o número na mensagem e consulta, sem depender da IA."""
        citados = self.citados_por_ultimo()
        if len(citados) == 1:
            self.consultar_pedido(citados[0], "o código achou o número na mensagem")

    # ---------- Ferramenta 1 ----------
    def consultar_pedido(self, numero_pedido, motivo=""):
        numero = (numeros_citados(numero_pedido) or [""])[0]
        # O número precisa estar na mensagem. Assim o modelo não "chuta" pedidos de outras pessoas.
        # Número vazio também para aqui: não vira "não encontrei".
        if numero not in numeros_citados(self.mensagem):
            return {"erro": "este número não está na mensagem do cliente; pergunte o número"}
        pedido = pedidos.buscar(numero)
        repetido = numero in self.consultados_agora
        self.consultados_agora.append(numero)
        if repetido:
            return pedidos.resumo(numero, pedido) if pedido else {"encontrado": False}
        if pedido is None:
            self.nao_encontrados.append(numero)
            self.anotar("consultou", f"Pedido {numero}: não encontrado", motivo)
            return {"encontrado": False, "orientacao": "peça para o cliente conferir o número"}
        self.pedidos[numero] = pedido
        self.anotar("consultou", f"Pedido {numero}: {pedido['status']}, {pedido['transportadora']}", motivo)
        return pedidos.resumo(numero, pedido)

    # ---------- Ferramenta 2 ----------
    def consultar_politica(self, categorias, entendimento=""):
        if isinstance(categorias, str):
            categorias = [categorias]
        erradas = [c for c in categorias if c not in POLITICA]
        if erradas or not categorias:
            return {"erro": f"categoria inválida: {erradas}", "categorias_validas": list(POLITICA)}
        categorias = self.conferir_atraso(categorias)
        if categorias == [ELOGIO] and parece_reclamacao(self.mensagens[-1]) and not RECLAMACOES & set(self.categorias):
            return self.recusar_elogio()
        self.classificou = True
        self.categorias += [c for c in categorias if c not in self.categorias]
        if ELOGIO in self.categorias and RECLAMACOES & set(self.categorias):
            self.categorias.remove(ELOGIO)
            self.anotar("trava", "Elogio desconsiderado", "há uma reclamação, e o elogio pode ser ironia")
        categorias = [c for c in categorias if c in self.categorias]
        if not categorias:  # só havia o elogio desconsiderado
            return {"orientacao": "siga com a reclamação já identificada"}
        self.agora.update(categorias)
        self.atualizar_status()  # um assunto novo pode exigir mais cuidado
        self.anotar("entendeu", " + ".join(categorias), entendimento)
        self.anotar("consultou", "Regras: " + "; ".join(
            f"{c} → {NOME_NIVEL[nivel_do_assunto(c, self.mensagem)]}" for c in categorias))
        if self.conferir_uso():
            return {"encaminhado": True}
        ficha = self.ler_ficha() if DUVIDA in categorias else None
        restritas = [c for c in categorias if POLITICA[c]["nivel"] == PESSOA]
        if restritas:  # o código encaminha na hora, sem esperar o modelo
            self.encaminhar_para_pessoa(f"{restritas[0]} é só para pessoa")
        regras = {c: {"regra": POLITICA[c]["regra"], "nivel": NOME_NIVEL[nivel_do_assunto(c, self.mensagem)],
                      "acao_possivel": POLITICA[c]["acao"]} for c in categorias}
        if ficha:
            regras[DUVIDA]["ficha_do_produto"] = ficha
        return regras

    def recusar_elogio(self):
        """A IA só viu elogio, mas o texto tem sinais de reclamação. Um aviso; se insistir, uma pessoa lê."""
        if self.elogio_recusado:
            self.encaminhar_para_pessoa("a mensagem parece uma reclamação com ironia")
            return {"encaminhado": True}
        self.elogio_recusado = True
        self.anotar("trava", "Elogio recusado", "a mensagem tem sinais de reclamação")
        return {"erro": "a mensagem tem sinais de reclamação; o elogio pode ser ironia. Escolha a categoria do problema."}

    def ler_ficha(self):
        """A ficha do produto em questão, lida pelo código."""
        numero = self.pedido_em_questao()
        pedido = self.pedidos.get(numero)
        if not pedido:
            return None
        self.anotar("consultou", f"Ficha do produto do {numero}: " +
                    "; ".join(f"{campo}: {valor}" for campo, valor in pedido["ficha"].items()), "responder só com a ficha")
        return pedido["ficha"]

    # ---------- Ferramenta 3 ----------
    def registrar_acao(self, categoria, numero_pedido="", data_recebimento="", motivo=""):
        """A data que a IA manda é ignorada: o código procura a data no texto do cliente."""
        if categoria == ATRASO and ATRASO not in self.categorias and self.conferir_atraso([ATRASO]) != [ATRASO]:
            return {"erro": "não há atraso: o cliente não disse que passou do prazo e o prazo não venceu; use Rastreio"}
        if categoria == DUVIDA and DUVIDA in self.categorias:
            return {"erro": "dúvida de produto não se registra aqui; use responder_com_ficha"}
        return self.registrar(categoria, numero_pedido, motivo)

    def registrar(self, categoria, numero_pedido="", motivo=""):
        """Confere tudo e registra. A dúvida de produto só chega aqui depois de a ficha responder."""
        if categoria not in self.categorias:
            return {"erro": "consulte a política desta categoria antes de agir"}
        self.agora.add(categoria)
        precisa_pedido = "pedido" in POLITICA[categoria]["precisa"]
        numero = (numeros_citados(numero_pedido) or [""])[0]
        if precisa_pedido:
            numero = self.pedido_em_questao() or numero  # sem dúvida sobre o pedido, vale o que o código achou
            if numero and numero not in self.pedidos:
                self.consultar_pedido(numero, "conferir antes de registrar")
        self.conferir_volta()  # quem volta não recomeça: uma pessoa assume antes de qualquer ação
        if self.encaminhamento:
            return {"registrada": False, "encaminhado": True, "motivo": self.encaminhamento["motivo"]}
        atraso_registrado = any(a["categoria"] == ATRASO and a["pedido"] == numero for a in self.acoes)
        if categoria == "Rastreio" and numero and atraso_registrado:
            return {"registrada": True, "observacao": "já incluído no chamado de atraso"}
        if self.precisa_dizer_qual():
            decisao, explicacao = "perguntar", FALTA_QUAL
        else:
            decisao, explicacao = validar_acao(categoria, self.pedidos.get(numero), self.mensagens, self.respostas_data)
        if decisao == "encaminhar":
            self.anotar("trava", f"Ação recusada: {categoria}", explicacao)
            self.encaminhar_para_pessoa(explicacao)
            return {"registrada": False, "encaminhado": True, "motivo": explicacao}
        if decisao == "perguntar":
            self.classificou = True  # a mensagem foi ligada a um assunto já conhecido
            if explicacao not in self.faltando:
                self.faltando.append(explicacao)
            self.anotar("trava", f"Ação recusada: {categoria}", f"falta {explicacao}")
            return {"registrada": False, "falta": explicacao, "orientacao": "pergunte isso ao cliente"}
        if "recebimento" in POLITICA[categoria]["precisa"]:
            recebido = data_de_recebimento(self.mensagens, self.pedidos.get(numero), self.respostas_data)
            self.anotar("consultou", f"Data de recebimento: {recebido.strftime('%d/%m/%Y')}", "o código achou no texto do cliente")
        # Cupom não exige pedido. Só ligamos um ao outro se o cliente disse isso.
        if not precisa_pedido and not (numero and self.cliente_ligou_ao_pedido(numero)):
            numero = ""
        if not any(a["categoria"] == categoria and a["pedido"] == numero for a in self.acoes):
            entregue = self.pedidos.get(numero, {}).get("status") == "entregue"
            nome, conferir = textos.nome_da_acao(categoria, POLITICA[categoria]["acao"], POLITICA[categoria]["conferir"], entregue)
            self.acoes.append({"categoria": categoria, "acao": nome, "pedido": numero, "conferir": conferir, "status": ""})
        if categoria == ATRASO:  # o chamado de atraso substitui o rastreio do mesmo pedido
            self.acoes = [a for a in self.acoes if a.get("anterior") or a["categoria"] != "Rastreio" or a["pedido"] != numero]
        self.classificou = True
        self.atualizar_status()
        acao = next(a for a in self.acoes if a["categoria"] == categoria and a["pedido"] == numero)
        self.anotar("fez", f"{acao['acao']} ({acao['status']})", motivo or explicacao)
        return {"registrada": True, "status": acao["status"], "simulada": True}

    # ---------- Ferramenta 4 ----------
    def pedir_encaminhamento(self, motivo, resumo=""):
        """A IA quer passar o caso. Em assuntos simples, o código confere antes se falta o básico.

        Só atrasa o encaminhamento uma vez. As travas do código encaminham direto, sem passar por aqui.
        """
        simples = bool(self.categorias) and set(self.categorias) <= {"Rastreio", DUVIDA} and self.nivel_minimo == SOZINHO
        if simples and not self.citados_por_ultimo() and FALTA_PEDIDO not in self.ja_perguntou:
            return {"encaminhado": False, "falta": FALTA_PEDIDO, "orientacao": "pergunte isso ao cliente"}
        if simples and self.precisa_dizer_qual() and FALTA_QUAL not in self.ja_perguntou:
            return {"encaminhado": False, "falta": FALTA_QUAL, "orientacao": "pergunte isso ao cliente"}
        pedido = self.pedidos.get(self.pedido_em_questao())
        if self.categorias == [DUVIDA] and pedido and not self.ficha_conferida:
            self.ficha_conferida = True
            return {"encaminhado": False, "ficha_do_produto": pedido["ficha"],
                    "orientacao": "Se a ficha responder, use responder_com_ficha. Se não, encaminhe de novo."}
        return self.encaminhar_para_pessoa(motivo, resumo)

    def encaminhar_para_pessoa(self, motivo, resumo=""):
        if self.encaminhamento is None:
            self.encaminhamento = {
                "motivo": motivo,
                "resumo": resumo,
                "prioridade": "alta" if "Reação adversa" in self.categorias or self.voltou else "normal",
                "categorias": list(self.categorias),
                "pedidos": list(self.pedidos),
                "falta": list(self.faltando),
                # Verdadeiro quando sobrou uma dúvida que a ficha do pedido não respondeu.
                "sem_informacao": bool(self.pedidos) and self.duvida_aberta(),
            }
            self.anotar("encaminhou", f"Para uma pessoa (prioridade {self.encaminhamento['prioridade']})", motivo)
        return {"encaminhado": True}

    # ---------- Ferramenta 6 ----------
    def responder_com_ficha(self, campos, falta_resposta, sobre_uso_ou_saude, numero_pedido=""):
        """A IA só aponta os campos da ficha. Quem escreve ao cliente é o código.

        Só vale "não" (False) escrito com todas as letras. Qualquer outra coisa é dúvida, e uma pessoa responde.
        """
        if DUVIDA not in self.categorias:
            return {"erro": "consulte a política da dúvida antes"}
        self.agora.add(DUVIDA)
        self.classificou = True
        if self.conferir_uso():
            return {"encaminhado": True}
        if sobre_uso_ou_saude is not False:
            self.passar_saude("a IA não descartou que a pergunta seja sobre uso seguro ou saúde")
            return {"encaminhado": True}
        numero = self.pedido_em_questao() or (numeros_citados(numero_pedido) or [""])[0]
        if numero and numero not in self.pedidos:
            self.consultar_pedido(numero, "ler a ficha do produto")
        pedido = self.pedidos.get(numero)
        if not pedido or self.precisa_dizer_qual():
            return self.registrar(DUVIDA, numero)  # aqui o código vê o que falta perguntar

        # Aceita "vegano" e também "vegano: sim", desde que o campo exista na ficha.
        nomes = {seguranca.simplificar(campo): campo for campo in pedido["ficha"]}
        pedidos_pela_ia = campos if isinstance(campos, list) else [campos]
        achados = [nomes.get(seguranca.simplificar(c).split(":")[0].strip()) for c in pedidos_pela_ia]
        if falta_resposta is not False or not achados or None in achados:
            self.faltando.append("a informação que o cliente pediu não está na ficha do produto")
            self.anotar("trava", "A ficha não responde a pergunta inteira", "o agente não completa com suposição")
            self.encaminhar_para_pessoa("a ficha do produto não responde a pergunta inteira")
            return {"encaminhado": True}

        resultado = self.registrar(DUVIDA, numero, "a ficha responde: " + ", ".join(dict.fromkeys(achados)))
        if resultado.get("registrada"):
            self.resposta_ficha = textos.ficha(pedido["produto"], {campo: pedido["ficha"][campo] for campo in dict.fromkeys(achados)})
        return resultado

    # ---------- Ferramenta 5 ----------
    def consultar_historico(self, numero_pedido, motivo=""):
        numero = (numeros_citados(numero_pedido) or [""])[0]
        if numero not in self.pedidos:  # mesmas conferências: o número precisa existir e estar na mensagem
            resultado = self.consultar_pedido(numero, motivo)
            if not resultado.get("encontrado"):
                return resultado
        contatos = pedidos.historico(numero)
        self.anotar_historico(numero, contatos, motivo)
        self.conferir_volta()
        return {"contatos_anteriores": [c["categoria"] for c in contatos], "cliente_voltando": self.voltou}

    def anotar_historico(self, numero, contatos, motivo):
        if numero in self.historicos_vistos:
            return
        self.historicos_vistos.append(numero)
        linhas = [f"{c['categoria']}, em {c['data'].strftime('%d/%m')}" +
                  (", marcado como resolvido sem o cliente confirmar"
                   if c["marcado_como_resolvido"] and not c["cliente_confirmou"] else "") for c in contatos]
        self.anotar("consultou", f"Histórico do {numero}: " + ("; ".join(linhas) or "nenhum contato anterior"), motivo)

    def conferir_volta(self):
        """TRAVA: o cliente está voltando pelo mesmo pedido e motivo?

        O código confere sozinho, mesmo que a IA não consulte o histórico.
        Se estiver voltando, o caso fica aberto e vai para uma pessoa, com prioridade e resumo.
        """
        if "Reação adversa" in self.categorias:  # já é prioridade e tem orientação própria
            return
        if self.encaminhamento and self.encaminhamento.get("historico"):  # já foi feito
            return
        numeros = dict.fromkeys(numeros_citados(self.mensagem) + list(self.pedidos))
        for numero in numeros:
            contatos = [c for c in pedidos.historico(numero)
                        if any(mesmo_motivo(c["categoria"], categoria) for categoria in self.categorias)]
            if contatos:
                self.passar_volta(numero, contatos, len(numeros) > 1)
                return

    def passar_volta(self, numero, contatos, varios_pedidos):
        self.caso, self.voltou = ABERTO, True
        if numero not in self.pedidos:
            self.consultar_pedido(numero, "conferir se o cliente está voltando")
        self.anotar_historico(numero, pedidos.historico(numero), "conferência automática do código")
        self.anotar("trava", "O cliente está voltando pelo mesmo pedido e motivo",
                    "uma pessoa assume, e o caso só fecha se o cliente confirmar")
        motivo = "o cliente está voltando pelo mesmo pedido e motivo"
        if self.encaminhamento is None:
            self.encaminhar_para_pessoa(motivo)
        else:  # já ia para uma pessoa por outra razão: somamos o resumo e a prioridade
            self.encaminhamento["motivo"] += "; " + motivo
            self.encaminhamento["prioridade"] = "alta"
            self.anotar("encaminhou", "A prioridade passou a ser alta", motivo)

        ultimo = contatos[-1]
        falta = [ultimo["falta"]]
        outros = [c for c in self.categorias if not any(mesmo_motivo(c, x["categoria"]) for x in contatos)]
        if outros:
            falta.append("Tratar também: " + ", ".join(outros))
        if varios_pedidos:
            falta.append("Confirmar de qual pedido o cliente fala, porque ele citou mais de um")
        informado = {}
        for contato in contatos:
            informado.update(contato["ja_informado"])
        self.encaminhamento["historico"] = {
            "pedido": numero, "motivo": ultimo["categoria"], "ja_informado": informado,
            "ja_tentado": [f"{c['data'].strftime('%d/%m')}: {c['ja_tentado']}" for c in contatos],
            "falta": falta, "proxima_acao": ultimo["proxima_acao"],
        }

    def usar(self, nome, argumentos):
        """Executa a ferramenta que o modelo pediu, se ela existir na lista."""
        permitidas = {
            "consultar_pedido": self.consultar_pedido,
            "consultar_politica": self.consultar_politica,
            "registrar_acao": self.registrar_acao,
            "encaminhar_para_pessoa": self.pedir_encaminhamento,
            "consultar_historico": self.consultar_historico,
            "responder_com_ficha": self.responder_com_ficha,
        }
        if nome not in permitidas:
            return {"erro": "ferramenta não existe"}
        try:
            return permitidas[nome](**argumentos)
        except TypeError:  # faltou argumento ou veio um que não existe
            return {"erro": "argumentos inválidos"}


# ---------- Descrição das ferramentas, no formato que o Groq pede ----------
def _ferramenta(nome, descricao, campos, obrigatorios):
    return {"type": "function", "function": {
        "name": nome, "description": descricao,
        "parameters": {"type": "object", "properties": campos, "required": obrigatorios}}}


_TEXTO = {"type": "string"}
_CATEGORIA = {"type": "string", "enum": list(POLITICA)}

DESCRICOES = [
    _ferramenta("consultar_politica",
        "Primeiro passo. Informe TODOS os assuntos da mensagem e receba as regras.",
        {"categorias": {"type": "array", "items": _CATEGORIA},
         "entendimento": {"type": "string", "description": "O que o cliente quer, em uma frase"}},
        ["categorias", "entendimento"]),
    _ferramenta("consultar_pedido", "Busca um pedido pelo número que o cliente escreveu.",
        {"numero_pedido": _TEXTO, "motivo": _TEXTO}, ["numero_pedido", "motivo"]),
    _ferramenta("registrar_acao",
        "Registra a ação da categoria. O sistema define o status e avisa se faltar algo.",
        {"categoria": _CATEGORIA, "numero_pedido": _TEXTO,
         "data_recebimento": {"type": "string", "description": "dd/mm, só se o cliente escreveu; senão, vazio"},
         "motivo": _TEXTO}, ["categoria", "motivo"]),
    _ferramenta("encaminhar_para_pessoa", "Passa o caso para uma pessoa da equipe.",
        {"motivo": _TEXTO, "resumo": _TEXTO}, ["motivo", "resumo"]),
    _ferramenta("consultar_historico", "Mostra se já houve contato sobre o pedido.",
        {"numero_pedido": _TEXTO, "motivo": _TEXTO}, ["numero_pedido", "motivo"]),
    _ferramenta("responder_com_ficha",
        "Para Dúvida sobre produto. Indique os campos da ficha que respondem. O sistema escreve ao cliente.",
        {"campos": {"type": "array", "items": _TEXTO, "description": "Nomes dos campos, iguais aos da ficha. Vazio se nenhum responde"},
         "falta_resposta": {"type": "boolean", "description": "true se alguma parte da pergunta não está na ficha"},
         "sobre_uso_ou_saude": {"type": "boolean", "description":
             "true se a pergunta é se alguém pode usar ou se é seguro, ou se cita gravidez (mesmo indireta, como 'está de 5 meses'), "
             "bebê, idade ou saúde. Na dúvida, true"},
         "numero_pedido": _TEXTO}, ["campos", "falta_resposta", "sobre_uso_ou_saude"]),
]
