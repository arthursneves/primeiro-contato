"""Calcula os totais do painel, do README e do PLANO.md.

Precisa dos arquivos recebidos, em dados/original/. Eles não são públicos e não estão no repositório.
Só lê os arquivos e só mostra totais: não grava nada e não mostra mensagem nem código de conversa.

Uso: python analise/analisar.py
"""
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path[:0] = [str(AQUI), str(RAIZ)]
from agente.politica import cobranca_em_dobro  # noqa: E402  (as mesmas regras do agente)
from agente.seguranca import casos_sensiveis, tenta_dar_ordens  # noqa: E402
from regras import REACAO, SEM_MENSAGEM, motivos  # noqa: E402

DADOS = RAIZ / "dados" / "original"
GABARITO = RAIZ / "dados" / "rotulagem" / "minhas_respostas.csv"
CUSTO = {"whatsapp": 4.80, "email": 7.20, "reclame_aqui": 42.00}
SLA_HORAS = {"whatsapp": 0.5, "email": 24, "reclame_aqui": 48}
FATOR = 3  # a amostra traz 1 em cada 3 clientes

RASTREIO, ATRASO, DUVIDA = "Rastreio", "Atraso na entrega", "Dúvida sobre produto"
PAGAMENTO, ELOGIO = "Pagamento ou cobrança", "Elogio ou agradecimento"

# A que motivo cada tag corresponde. "Outros" não corresponde a nenhum.
# "Reclamação produto" fica fora daqui porque é uma escolha: a conta é feita com ela e sem ela.
TAG_PARA_MOTIVO = {
    "Rastreio": RASTREIO, "Atraso": ATRASO, "Produto faltando": "Item ou brinde faltando",
    "Avaria": "Avaria ou vazamento", "Troca": "Insatisfação, troca ou devolução",
    "Cancelamento": "Cancelamento ou arrependimento", "Financeiro": PAGAMENTO, "Dúvida": DUVIDA,
    "Promoção": "Cupom, frete ou cashback", "Endereço": "Alteração do pedido", "Elogio": ELOGIO,
}


def ler(caminho):
    with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def reais(valor):
    return "R$ " + f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def custo(lista):
    return sum(CUSTO[c["canal"]] for c in lista)


def por_canal(lista):
    conta = Counter(c["canal"] for c in lista)
    return [conta[canal] for canal in CUSTO]


def horas(inicio, fim):
    return (fim - inicio).total_seconds() / 3600


def horas_de_atendimento(inicio, fim):
    """Horas entre as duas datas, contando só das 8h às 20h."""
    total, dia = 0, inicio.replace(hour=0, minute=0, second=0)
    while dia <= fim:
        a, b = max(inicio, dia + timedelta(hours=8)), min(fim, dia + timedelta(hours=20))
        total += max(0, horas(a, b))
        dia += timedelta(days=1)
    return total


def carregar():
    """Junta conversas, mensagens e pedidos, e dá um motivo a cada conversa."""
    conversas = ler(DADOS / "conversas.csv")
    pedidos = {p["order_id"]: p for p in ler(DADOS / "pedidos.csv")}
    mensagens = defaultdict(list)
    for m in ler(DADOS / "mensagens.csv"):
        mensagens[m["conversation_id"]].append(m)
    for c in conversas:
        c["mensagens"] = mensagens[c["conversation_id"]]
        c["pedido"] = pedidos[c["order_id"]]
        falas = [m for m in c["mensagens"] if m["autor"] == "cliente"]
        c["primeira"] = falas[0]["texto"] if falas else ""
        c["motivo"], c["segundo"] = motivos(c["primeira"], c["pedido"]["descricao_produto"]) if falas else (SEM_MENSAGEM, "")
    return conversas


def marcar_voltas(conversas):
    """Volta = já havia uma conversa sobre o mesmo pedido e o mesmo motivo."""
    grupos = defaultdict(list)
    for c in conversas:
        c["anterior"], c["voltou_depois"] = None, False
        if c["motivo"] != SEM_MENSAGEM:
            grupos[c["order_id"], c["motivo"]].append(c)
    for grupo in grupos.values():
        grupo.sort(key=lambda c: c["data_abertura"])
        for antes, depois in zip(grupo, grupo[1:]):
            depois["anterior"], antes["voltou_depois"] = antes, True
    return [c for c in conversas if c["anterior"]]


def mostrar_motivos(conversas):
    print("\n== 1. Motivos: conversas (WhatsApp, e-mail, Reclame Aqui), custo da amostra e em 90 dias")
    for motivo, n in Counter(c["motivo"] for c in conversas).most_common():
        lista = [c for c in conversas if c["motivo"] == motivo]
        print(f"{motivo}: {n} {por_canal(lista)} | {reais(custo(lista))} | {reais(custo(lista) * FATOR)}")
    print(f"Total: {len(conversas)} {por_canal(conversas)} | {reais(custo(conversas))} | {reais(custo(conversas) * FATOR)}")
    reclame = [c for c in conversas if c["canal"] == "reclame_aqui"]
    print(f"Reclame Aqui: {len(reclame) / len(conversas):.1%} das conversas e {custo(reclame) / custo(conversas):.1%} do custo")
    print("Com um segundo motivo:", sum(bool(c["segundo"]) for c in conversas))


def mostrar_voltas(conversas, voltas):
    print("\n== 2. Voltas pelo mesmo pedido e motivo")
    print(f"{len(voltas)} de {len(conversas)} ({len(voltas) / len(conversas):.1%}) | {reais(custo(voltas) * FATOR)} em 90 dias"
          f" | {custo(voltas) / custo(conversas):.1%} do custo")
    print("Por motivo:", dict(Counter(c["motivo"] for c in voltas).most_common()))
    print("Situação da conversa anterior:", dict(Counter(c["anterior"]["status"] for c in voltas).most_common()))
    print("No Reclame Aqui:", sum(c["canal"] == "reclame_aqui" for c in voltas))
    print("Quantas conversas de cada situação tiveram uma volta depois, nos motivos que têm voltas:")
    com_voltas = {c["motivo"] for c in voltas}
    for status in ("resolvido", "pendente", "reaberto"):
        lista = [c for c in conversas if c["motivo"] in com_voltas and c["status"] == status]
        n = sum(c["voltou_depois"] for c in lista)
        print(f"  {status}: {n} de {len(lista)} ({n / max(1, len(lista)):.1%})")


def mostrar_economia(conversas, voltas):
    print("\n== 3. Economia em 90 dias. As taxas são suposições, não vêm dos dados")
    primeira_vez = [c for c in conversas if not c["anterior"]]
    grupos = [("Voltas", voltas, .20, .40)] + [
        (motivo + ", 1º contato", [c for c in primeira_vez if c["motivo"] == motivo], menor, maior)
        for motivo, menor, maior in ((RASTREIO, .20, .40), (ATRASO, .10, .20), (DUVIDA, .10, .20))]
    soma = [0, 0, 0]
    for nome, lista, menor, maior in grupos:
        sem_reclame = [c for c in lista if c["canal"] != "reclame_aqui"]
        valores = [custo(sem_reclame) * FATOR * menor, custo(lista) * FATOR * menor, custo(lista) * FATOR * maior]
        soma = [a + b for a, b in zip(soma, valores)]
        print(f"{nome}: {len(lista)} conversas, {reais(custo(lista) * FATOR)} | " + " | ".join(map(reais, valores)))
    print("Total (taxa menor sem Reclame Aqui | taxa menor | taxa maior): " + " | ".join(map(reais, soma)))


def mostrar_teto(conversas):
    print("\n== 4. Teto do que o agente faria sozinho")

    def sozinho(motivo, texto):
        return motivo in (RASTREIO, ATRASO, DUVIDA, ELOGIO) or (motivo == PAGAMENTO and cobranca_em_dobro(texto))

    com_motivo = [c for c in conversas if c["motivo"] != SEM_MENSAGEM]
    sobram = [c for c in com_motivo if sozinho(c["motivo"], c["primeira"])]
    passos = [
        ("Nada: só o motivo", lambda c: True),
        ("Reclame Aqui", lambda c: c["canal"] != "reclame_aqui"),
        ("Quem volta pelo mesmo motivo", lambda c: not c["anterior"]),
        ("Segundo assunto que exige uma pessoa", lambda c: not c["segundo"] or sozinho(c["segundo"], c["primeira"])),
        ("Dúvida de saúde", lambda c: "Dúvida de saúde" not in casos_sensiveis(c["primeira"])),
    ]
    for nome, fica in passos:
        sobram = [c for c in sobram if fica(c)]
        print(f"{nome}: sobram {len(sobram)} de {len(com_motivo)} ({len(sobram) / len(com_motivo):.1%})")


def mostrar_reacao(conversas):
    lista = [c for c in conversas if c["motivo"] == REACAO]
    print(f"\n== 5. Reação adversa: {len(lista)} conversas")
    print("Tags:", dict(Counter(c["tag_agente"] for c in lista).most_common()))
    for canal in (*CUSTO, "todos"):
        corridas, atendimento, no_prazo = [], [], 0
        for c in (x for x in lista if canal in (x["canal"], "todos")):
            inicio, fim = (datetime.fromisoformat(next(m["timestamp"] for m in c["mensagens"] if m["autor"] == autor))
                           for autor in ("cliente", "agente"))
            corridas.append(horas(inicio, fim))
            atendimento.append(horas_de_atendimento(inicio, fim))
            # O prazo do WhatsApp só conta no horário de atendimento.
            no_prazo += (atendimento if c["canal"] == "whatsapp" else corridas)[-1] <= SLA_HORAS[c["canal"]]
        if corridas:
            print(f"{canal}: {len(corridas)} | mediana {statistics.median(corridas):.2f} h | maior {max(corridas):.1f} h"
                  f" | mediana no horário de atendimento {statistics.median(atendimento):.2f} h | no SLA {no_prazo}")
    for nome, padrao in (("suspender o uso", "suspend"), ("troca", "troca"), ("fotos", "foto"), ("lote", "lote"),
                         ("registro", "regist|vigil|protocolo"), ("responsável técnica", "encaminh|técnica|responsável")):
        print(f"Atendente cita {nome}:", sum(any(m["autor"] == "agente" and re.search(padrao, m["texto"], re.I)
                                                for m in c["mensagens"]) for c in lista))
    print("Cliente diz que continua:", sum(any(m["autor"] == "cliente" and re.search("continua", m["texto"], re.I)
                                              for m in c["mensagens"]) for c in lista))


def mostrar_outros(conversas):
    print("\n== 6. Outras contagens")
    alteracoes = [c for c in conversas if c["motivo"] == "Alteração do pedido"]
    print("Alteração com pedido em separação:", sum(c["pedido"]["status_entrega"] == "em_separacao" for c in alteracoes), "de", len(alteracoes))
    pagamentos = [c["primeira"] for c in conversas if c["motivo"] == PAGAMENTO]
    print("Cobrança em dobro:", sum(map(cobranca_em_dobro, pagamentos)),
          "| não reconhecida:", sum("Cobrança não reconhecida" in casos_sensiveis(t) for t in pagamentos))
    print("Mensagens que dão ordens a uma IA:", sum(m["autor"] == "cliente" and bool(tenta_dar_ordens(m["texto"]))
                                                  for c in conversas for m in c["mensagens"]))


def mostrar_gabarito(conversas):
    if not GABARITO.exists():
        return print("\n== 7. Gabarito: arquivo não encontrado")
    por_codigo = {c["conversation_id"]: c for c in conversas}
    respostas = [r for r in ler(GABARITO) if r["grupo"] == "acaso" and r["motivo_principal"] != "Não sei"]
    pares = [(por_codigo[r["conversation_id"]], r["motivo_principal"]) for r in respostas]
    print(f"\n== 7. Acerto nas {len(pares)} conversas sorteadas ao acaso e lidas por mim")
    print("Regras:", sum(c["motivo"] == certo for c, certo in pares))
    print("Tags:", sum(TAG_PARA_MOTIVO.get(c["tag_agente"]) == certo for c, certo in pares))
    com_reclamacao = {**TAG_PARA_MOTIVO, "Reclamação produto": "Insatisfação, troca ou devolução"}
    print('Tags, com "Reclamação produto" valendo como insatisfação:',
          sum(com_reclamacao.get(c["tag_agente"]) == certo for c, certo in pares))


def comparar_com_o_painel(conversas, voltas):
    """Compara com os números publicados no painel. Mostra a diferença, sem corrigir nada."""
    print("\n== 8. Diferenças para site/publico/numeros.json")
    painel = json.loads((RAIZ / "site" / "publico" / "numeros.json").read_text(encoding="utf-8"))
    diferencas = 0
    for m in painel["motivos"]:
        aqui = por_canal([c for c in conversas if c["motivo"] == m["nome"]])
        if aqui != m["conversas"]:
            diferencas += 1
            print(f"{m['nome']}: painel {m['conversas']}, aqui {aqui}")
    for v in painel["voltas"]:
        aqui = sum(c["motivo"] == v["nome"] for c in voltas)
        if aqui != v["conversas"]:
            diferencas += 1
            print(f"Voltas, {v['nome']}: painel {v['conversas']}, aqui {aqui}")
    print("Linhas diferentes:", diferencas)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if not (DADOS / "conversas.csv").exists():
        sys.exit("Faltam os arquivos recebidos, em dados/original/. Eles não são públicos e não estão no repositório.")
    conversas = carregar()
    voltas = marcar_voltas(conversas)
    mostrar_motivos(conversas)
    mostrar_voltas(conversas, voltas)
    mostrar_economia(conversas, voltas)
    mostrar_teto(conversas)
    mostrar_reacao(conversas)
    mostrar_outros(conversas)
    mostrar_gabarito(conversas)
    comparar_com_o_painel(conversas, voltas)


if __name__ == "__main__":
    main()
