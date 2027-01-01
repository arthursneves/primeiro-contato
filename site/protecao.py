"""Proteções do site: memória assinada e limites de uso.

Aqui as contagens ficam na memória do servidor e zeram quando ele reinicia.
Isso basta para rodar no computador. No Vercel, quem conta é o contador.py, em um banco.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone

MENSAGENS_POR_VISITANTE = 15  # por dia e por conexão: várias pessoas podem usar a mesma rede
CHAMADAS_POR_DIA = 80         # o plano grátis dá 100; sobra uma folga
VALIDADE = 24 * 60 * 60       # a conversa vale por 24 horas, como os casos guardados no navegador


# ---------- 1. Memória da conversa protegida contra alteração ----------
# A memória fica no navegador do visitante, com uma assinatura feita pelo servidor.
# Quem mudar uma letra não consegue refazer a assinatura, porque não tem o segredo.
def ler_segredo():
    segredo = os.environ.get("SITE_SEGREDO", "")
    if not segredo and os.environ.get("VERCEL"):
        raise RuntimeError("configure SITE_SEGREDO nas variáveis de ambiente do Vercel")
    return (segredo or secrets.token_hex(32)).encode()  # no computador, um segredo novo a cada início


SEGREDO = ler_segredo()


def _assinatura(texto):
    return hmac.new(SEGREDO, texto.encode(), hashlib.sha256).hexdigest()


def assinar(conversa):
    """Transforma a memória em um texto assinado, com hora para vencer."""
    dados = json.dumps({"vence": time.time() + VALIDADE, "conversa": conversa})
    texto = base64.urlsafe_b64encode(dados.encode()).decode()
    return texto + "." + _assinatura(texto)


def abrir(assinado):
    """Devolve a memória, ou None se ela foi alterada ou já venceu."""
    if not isinstance(assinado, str) or not assinado.isascii():
        return None
    texto, _, assinatura = assinado.partition(".")
    if not hmac.compare_digest(_assinatura(texto), assinatura):
        return None
    dados = json.loads(base64.urlsafe_b64decode(texto))
    return dados["conversa"] if dados["vence"] > time.time() else None


# ---------- 2. Limites de uso ----------
class Limites:
    """Conta as mensagens de cada visitante e as chamadas à IA, por dia."""

    def __init__(self):
        self.trava = threading.Lock()  # duas pessoas ao mesmo tempo não bagunçam a conta
        self.dia = None
        self._virar_o_dia()

    def _virar_o_dia(self):
        hoje = datetime.now(timezone.utc).date()
        if hoje != self.dia:
            self.dia, self.visitantes, self.chamadas, self.esgotada = hoje, {}, 0, False

    def usar_mensagem(self, visitante):
        """Gasta uma mensagem do visitante. Devolve False se ele já usou todas."""
        with self.trava:
            self._virar_o_dia()
            if self.visitantes.get(visitante, 0) >= MENSAGENS_POR_VISITANTE:
                return False
            self.visitantes[visitante] = self.visitantes.get(visitante, 0) + 1
            return True

    def devolver_mensagem(self, visitante):
        """Se a IA não respondeu, a mensagem não é cobrada do visitante."""
        with self.trava:
            self.visitantes[visitante] = max(0, self.visitantes.get(visitante, 0) - 1)

    def usar_chamada(self, precisa=1):
        """Gasta uma chamada à IA, se ainda houver pelo menos 'precisa' chamadas."""
        with self.trava:
            self._virar_o_dia()
            if self.esgotada or self.chamadas + precisa > CHAMADAS_POR_DIA:
                return False
            self.chamadas += 1
            return True

    def marcar_esgotada(self):
        """O próprio Groq avisou que a cota do dia acabou."""
        with self.trava:
            self.esgotada = True

    def situacao(self, visitante, precisa):
        with self.trava:
            self._virar_o_dia()
            return {
                "mensagens_restantes": MENSAGENS_POR_VISITANTE - self.visitantes.get(visitante, 0),
                "cota_disponivel": not self.esgotada and self.chamadas + precisa <= CHAMADAS_POR_DIA,
            }
