"""Conversa com o Groq. Usa só o que já vem no Python, sem instalar nada."""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELO = "openai/gpt-oss-120b"
ARQUIVO_ENV = Path(__file__).resolve().parent.parent / ".env"


class ErroModelo(Exception):
    """Qualquer problema ao falar com o Groq."""


def ler_chave():
    """No Vercel a chave vem do ambiente. No computador, vem do arquivo .env."""
    chave = os.environ.get("GROQ_API_KEY", "")
    if not chave and ARQUIVO_ENV.exists():
        for linha in ARQUIVO_ENV.read_text(encoding="utf-8-sig").splitlines():
            if linha.strip().startswith("GROQ_API_KEY="):
                chave = linha.split("=", 1)[1]
    return chave.strip().strip("\"'")


def chamar_groq(mensagens, ferramentas, espera_maxima=5):
    """Envia a conversa e devolve a mensagem do modelo (texto ou pedido de ferramenta)."""
    chave = ler_chave()
    if not chave:
        raise ErroModelo("a GROQ_API_KEY está vazia no arquivo .env")
    corpo = json.dumps({
        "model": MODELO, "messages": mensagens, "temperature": 0,
        "reasoning_effort": "low", "max_completion_tokens": 900,
        **({"tools": ferramentas, "tool_choice": "auto"} if ferramentas else {}),  # o rascunho não usa ferramentas
    }).encode("utf-8")
    pedido = urllib.request.Request(URL, data=corpo, headers={
        "Authorization": f"Bearer {chave}", "Content-Type": "application/json",
        "User-Agent": "agente-atendimento/1.0"})

    for tentativa in range(3):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as resposta:
                return json.load(resposta)["choices"][0]["message"]
        except urllib.error.HTTPError as erro:
            if erro.code == 429:  # passou do limite do plano grátis
                try:
                    espera = float(erro.headers.get("retry-after") or 10)
                except ValueError:
                    espera = 10
                if espera <= espera_maxima and tentativa < 2:
                    time.sleep(espera + 1)
                    continue
                raise ErroModelo(f"limite do plano grátis atingido (espera pedida: {espera:.0f}s)") from None
            try:
                codigo = json.load(erro)["error"].get("code") or ""
            except (ValueError, KeyError, AttributeError):
                codigo = ""
            # Mostramos só o código do erro. A chave nunca aparece.
            raise ErroModelo(f"erro {erro.code} do Groq {codigo}".strip()) from None
        except (OSError, KeyError, IndexError, ValueError) as erro:
            raise ErroModelo(f"falha na comunicação ({type(erro).__name__})") from None
    raise ErroModelo("o Groq não respondeu")
