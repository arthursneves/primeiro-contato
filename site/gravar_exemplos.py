"""Grava os exemplos do site com a IA de verdade. GASTA A COTA DO GROQ.

Rodar só depois da prova final:  python site/gravar_exemplos.py

- Grava só os exemplos pendentes. Se a cota acabar no meio, basta rodar de novo depois.
- Casos que vão para a fila ganham um rascunho para o atendente: no máximo 1 chamada a mais por caso.
- O resultado é guardado como saiu, mesmo que não seja o esperado.
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from atendimento import atender, chamar_groq, para_a_tela  # noqa: E402
from agente import rascunho  # noqa: E402

ARQUIVO = Path(__file__).resolve().parent / "publico" / "exemplos.json"


def sem_pressa(mensagens, ferramentas):
    return chamar_groq(mensagens, ferramentas, espera_maxima=65)


def gravar(exemplo, chamar=sem_pressa):
    """Devolve quantas chamadas usou e se deu certo. Só preenche o exemplo se a IA não falhou."""
    conversa, turnos, chamadas, resultado = None, [], 0, None
    for mensagem in exemplo["mensagens"]:
        resultado = atender(mensagem, chamar=chamar, conversa=conversa)
        chamadas += resultado["chamadas_ao_modelo"]
        if any(p["tipo"] == "erro" for p in resultado["passos"]):
            return chamadas, False
        conversa = resultado["conversa"]
        turnos.append(para_a_tela(resultado))
    # Se o rascunho falhar, fica vazio (None) e a gravação vale do mesmo jeito.
    chamadas += rascunho.cabe_rascunho(resultado)
    exemplo["rascunho"] = rascunho.escrever(resultado, chamar)
    exemplo["turnos"], exemplo["gravado_em"] = turnos, date.today().strftime("%d/%m/%Y")
    return chamadas, True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    exemplos = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    total = 0
    for exemplo in exemplos:
        if exemplo["gravado_em"]:
            print(f"{exemplo['titulo']}: já estava gravado")
            continue
        chamadas, certo = gravar(exemplo)
        total += chamadas
        if not certo:
            print(f"{exemplo['titulo']}: a IA falhou. Continua pendente. Pare e tente mais tarde.")
            break
        ARQUIVO.write_text(json.dumps(exemplos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{exemplo['titulo']}: gravado com {chamadas} chamadas")
    print(f"Total: {total} chamadas ao Groq")
