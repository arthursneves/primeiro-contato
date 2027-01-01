"""Liga o site ao agente. O agente está congelado: aqui ele só é usado, nunca alterado."""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # não cria arquivos dentro da pasta agente/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agente import pedidos  # noqa: E402
from agente.agente import MAX_PASSOS, PERGUNTAS, atender  # noqa: E402
from agente.modelo import ErroModelo, chamar_groq  # noqa: E402
from agente.politica import POLITICA  # noqa: E402
from contador import ErroContador, escolher_limites  # noqa: E402
from protecao import abrir, assinar  # noqa: E402

MAX_LETRAS = 500       # tamanho máximo da mensagem do visitante
ESPERA_MAXIMA = 20     # segundos que o site aceita esperar quando o Groq pede uma pausa

AVISOS = {
    "cota": "A cota de IA de hoje acabou. Os exemplos gravados continuam disponíveis.",
    "ocupada": "A IA está ocupada ou fora do ar. Espere um minuto e envie de novo. Esta mensagem não foi descontada.",
    "visitante": "Você já usou todas as mensagens de hoje. Os exemplos gravados continuam disponíveis.",
    "desligada": "A IA está desligada neste momento. Os exemplos gravados continuam disponíveis.",
    "conversa": "Esta conversa venceu ou foi alterada. Comece uma nova conversa.",
    "vazia": "Escreva uma mensagem.",
    "longa": f"A mensagem pode ter no máximo {MAX_LETRAS} letras.",
}

limites = escolher_limites()


def groq_do_site(mensagens, ferramentas):
    return chamar_groq(mensagens, ferramentas, espera_maxima=ESPERA_MAXIMA)


def devolver(visitante):
    """Devolve a mensagem ao visitante. Se o banco falhar aqui, a conta fica como está."""
    try:
        limites.devolver_mensagem(visitante)
    except ErroContador:
        pass


def para_a_tela(resultado):
    """Escolhe o que o visitante pode ver. O texto descartado pela trava não sai do servidor."""
    encaminhamento = resultado["encaminhamento"]
    return {
        "categorias": resultado["categorias"],
        "nivel": resultado["nivel"],
        "passos": [{"tipo": p["tipo"], "texto": p["texto"], "porque": p["porque"]} for p in resultado["passos"]],
        "acoes": [{"acao": a["acao"], "pedido": a["pedido"], "status": a["status"], "conferir": a["conferir"],
                   "anterior": bool(a.get("anterior"))} for a in resultado["acoes"]],
        "encaminhamento": encaminhamento and {
            "motivo": encaminhamento["motivo"], "prioridade": encaminhamento["prioridade"],
            "historico": encaminhamento.get("historico")},
        "para_a_pessoa": resultado["para_a_pessoa"],  # as mensagens já vêm com os dados pessoais escondidos
        "caso": resultado["caso"],
        "resposta": resultado["resposta"],
        "perguntas": resultado["perguntas"],
        "chamadas_ao_modelo": resultado["chamadas_ao_modelo"],
    }


def responder(corpo, visitante, chamar=groq_do_site):
    """Atende uma mensagem do site. Devolve (código HTTP, dicionário).

    chamar: a função que fala com a IA. None deixa a IA desligada.
    """
    def recusar(codigo, motivo):
        return codigo, {"aviso": AVISOS[motivo], "motivo": motivo}

    mensagem = corpo.get("mensagem")
    if not isinstance(mensagem, str) or not mensagem.strip():
        return recusar(400, "vazia")
    if len(mensagem) > MAX_LETRAS:
        return recusar(400, "longa")
    conversa = None
    if corpo.get("conversa"):
        conversa = abrir(corpo["conversa"])
        if conversa is None:
            return recusar(400, "conversa")
    try:
        if not limites.usar_mensagem(visitante):
            return recusar(429, "visitante")
    except ErroContador:
        # Sem contar, a IA não pode ser usada. As respostas fixas do código, como a de
        # reação adversa, não gastam a cota e continuam.
        chamar = None

    problema = []   # por que a IA não respondeu, se for o caso
    primeira = [True]

    def chamar_com_limite(mensagens, ferramentas):
        """Fica entre o agente e a IA. Confere a cota antes de cada chamada."""
        if chamar is None:
            problema.append("desligada")
            raise ErroModelo("IA desligada")
        # Só começa se couber um atendimento inteiro na cota.
        precisa, primeira[0] = (MAX_PASSOS if primeira[0] else 1), False
        try:
            pode = limites.usar_chamada(precisa)
        except ErroContador:
            problema.append("desligada")
            raise ErroModelo("o contador falhou") from None
        if not pode:
            problema.append("cota")
            raise ErroModelo("cota do site")
        try:
            return chamar(mensagens, ferramentas)
        except ErroModelo as erro:
            # O Groq diz quantos segundos esperar. Espera longa quer dizer que a cota do dia acabou.
            espera = re.search(r"espera pedida: (\d+)s", str(erro))
            if espera and int(espera[1]) > 120:
                problema.append("cota")
                try:
                    limites.marcar_esgotada()
                except ErroContador:
                    pass  # a próxima chamada ao Groq vai avisar de novo
            else:
                problema.append("ocupada")
            raise

    try:
        resultado = atender(mensagem, chamar=chamar_com_limite, conversa=conversa)
    except Exception:
        devolver(visitante)
        raise
    if problema:  # a IA falhou: a conversa volta ao ponto anterior e o visitante pode tentar de novo
        devolver(visitante)
        return recusar(503, problema[0])

    tela = para_a_tela(resultado)
    tela["conversa"] = assinar(resultado["conversa"])
    tela["mensagens"] = resultado["conversa"]["mensagens"]  # sem os dados pessoais: é o que o navegador guarda
    try:
        tela["mensagens_restantes"] = limites.situacao(visitante, MAX_PASSOS)["mensagens_restantes"]
    except ErroContador:
        tela["mensagens_restantes"] = None  # a tela não mostra número nenhum
    return 200, tela


def hoje():
    """O "hoje" fictício do agente, para as telas. Fica só em agente/pedidos.py."""
    return pedidos.HOJE.strftime("%d/%m/%Y")


def estado(visitante, ia_ligada):
    """O que a tela do agente precisa saber ao abrir."""
    try:
        situacao = limites.situacao(visitante, MAX_PASSOS)
    except ErroContador:  # o banco falhou: a IA ao vivo desliga e os exemplos continuam
        ia_ligada, situacao = False, {"mensagens_restantes": None, "cota_disponivel": False}
    aviso = ""
    if not ia_ligada:
        aviso = AVISOS["desligada"]
    elif not situacao["cota_disponivel"]:
        aviso = AVISOS["cota"]
    elif situacao["mensagens_restantes"] <= 0:
        aviso = AVISOS["visitante"]
    return {
        "aviso": aviso,
        "mensagens_restantes": situacao["mensagens_restantes"],
        "pedidos": [{"numero": n, "produto": p["produto"], "status": p["status"],
                     "prazo": p["prazo_entrega"].strftime("%d/%m/%Y")} for n, p in pedidos.PEDIDOS.items()],
    }
