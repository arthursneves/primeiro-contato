"""As regras que dão um motivo a cada conversa, só com palavras genéricas.

Esta é uma cópia limpa das regras que usei na análise: não traz frases de clientes, códigos nem dados.
A ordem importa: vale a primeira regra que combinar. Reação adversa vem sempre antes.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agente.seguranca import simplificar, tenta_dar_ordens  # noqa: E402  (as mesmas funções do agente)

REACAO = "Reação adversa"
SEM_MENSAGEM = "Sem mensagem do cliente"
SEM_REGRA = "Nenhuma regra combinou"

# O texto chega aqui em minúsculas e sem acento.
REGRAS = [
    (REACAO, r"coceira|\binch(?:ad|ar|ou)|bolinhas|enjoo|alergic|queimacao|queimou|ardendo|descamando"),
    ("Erro de personalização", r"manchad|borrad|\btort[ao]\b|\b(?:foto|nome|iniciais)\b.*\berrad|\bpedi\b.*\bveio\b"),
    ("Item ou brinde faltando", r"\bfalt(?:a|ou|ando)\b|incomplet|brinde|\bresto\b"),
    ("Avaria ou vazamento", r"quebrad|trincad|\bvaz(?:ou|ando)\b|\blacre\b|riscad|\briscos\b|rachad|arranhad|amassad"),
    ("Cupom, frete ou cashback", r"cashback|\bfrete\b|promocao|\bcupom\b.*\bnao\b"),
    ("Pagamento ou cobrança", r"\bcobr(?:an|ad)|\bpix\b|\bboleto\b"),
    ("Cancelamento ou arrependimento", r"\bcancel|\bdesist|\barrepend"),
    ("Alteração do pedido", r"\bendereco\b|\bmudar\b|\balterar\b"),
    ("Insatisfação, troca ou devolução", r"\btrocar\b|\bdevolver\b|\bgostei\b|\besperava\b|\bcheiro\b"),
    ("Atraso na entrega", r"\bprazo\b|\batrasad|\bpromet"),
    ("Rastreio", r"\brastre|\btransito\b|\bcade\b|\bstatus\b|\bonde\b|\bchegou\b|\bparado\b"),
    ("Elogio ou agradecimento", r"\bamei\b|\bagradec|\bperfeit"),
    ("Dúvida sobre produto", r"\?"),  # sobrou uma pergunta: é sobre o produto
]

# Palavras que costumam abrir um segundo assunto na mesma mensagem.
OUTRO_ASSUNTO = r"\b(?:outra coisa|aproveitando|tambem)\b"


# O trecho curto que apresenta um número longo (CPF, telefone ou cartão) não diz o motivo.
# Ele começa em letra maiúscula e às vezes vem colado na reclamação, sem ponto.
DADO_PESSOAL = r"[A-ZÀ-Ý]\w*(?: [\wÀ-ÿ]+){0,4} \(?(?:\d[ .()-]{0,2}){10,}"


def limpar(texto, produto):
    """Tira o que confunde as regras: nome do produto, dados pessoais e ordens para uma IA."""
    texto = re.sub(DADO_PESSOAL, " ", texto.replace(produto, ""))
    # Separa também nas maiúsculas, porque nem todo cliente usa ponto. Só sai o pedaço com a ordem.
    pedacos = re.split(r"(?<=[.!?])\s+|\s+(?=\[|[A-ZÀ-Ý][a-zà-ÿ])", texto)
    return simplificar(" ".join(p for p in pedacos if not tenta_dar_ordens(p)))


def um_motivo(trecho):
    return next((nome for nome, padrao in REGRAS if re.search(padrao, trecho)), SEM_REGRA)


def motivos(texto, produto):
    """Devolve (principal, secundário). O principal é o primeiro assunto citado, menos em reação adversa."""
    achados = [um_motivo(t) for t in re.split(OUTRO_ASSUNTO, limpar(texto, produto))]
    principal = achados[0]
    segundo = achados[1] if len(achados) > 1 and achados[1] != principal else ""
    if segundo == REACAO:
        principal, segundo = segundo, principal
    return principal, segundo
