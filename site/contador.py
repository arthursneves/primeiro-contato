"""Contador de uso no Upstash Redis, para o site no Vercel.

No Vercel, várias cópias do site podem rodar ao mesmo tempo, e cada uma tem a sua memória.
Por isso a contagem fica em um banco, igual para todas. Os limites são os mesmos de protecao.py.

Regra principal: se o banco falhar, este arquivo avisa com ErroContador, e a IA ao vivo desliga.
Nunca seguimos sem contar. Usa só o que já vem no Python.
"""
import hashlib
import hmac
import http.client
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone

import protecao

ESPERA = 3  # segundos que aceitamos esperar pelo banco


class ErroContador(Exception):
    """O banco não respondeu, ou respondeu algo que não entendemos."""


def enviar_ao_upstash(comandos):
    """Envia uma lista de comandos. O Redis faz todos juntos, sem ninguém passar no meio."""
    # A integração do Vercel usa os nomes KV_... O site do Upstash usa os nomes UPSTASH_...
    endereco = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
    senha = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    if not endereco or not senha:
        raise ErroContador("o banco não foi configurado")
    try:
        pedido = urllib.request.Request(endereco.rstrip("/") + "/multi-exec", data=json.dumps(comandos).encode(), headers={
            "Authorization": "Bearer " + senha, "Content-Type": "application/json"})
        with urllib.request.urlopen(pedido, timeout=ESPERA) as resposta:
            return [item["result"] for item in json.load(resposta)]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as erro:
        # Só o tipo do erro: a mensagem completa poderia mostrar o endereço do banco.
        raise ErroContador(type(erro).__name__) from None


class LimitesNoBanco:
    """Faz o mesmo que a classe Limites, de protecao.py, mas guarda as contas no banco."""

    def __init__(self, enviar=enviar_ao_upstash):
        self.enviar = enviar  # nos testes, entra aqui um banco falso

    def _pedir(self, *comandos):
        """Devolve um número para cada comando. O que ainda não existe no banco vale zero."""
        try:
            respostas = [int(r or 0) for r in self.enviar(comandos)]
        except (ValueError, TypeError):
            raise ErroContador("resposta estranha") from None
        if len(respostas) != len(comandos):
            raise ErroContador("resposta incompleta")
        return respostas

    def _nomes(self, visitante=""):
        """Os nomes das três contas de hoje. O endereço do visitante nunca vai para o banco."""
        dia = datetime.now(timezone.utc).date().isoformat()
        codigo = hmac.new(protecao.SEGREDO, f"{dia} {visitante}".encode(), hashlib.sha256).hexdigest()[:32]
        return f"primeirocontato:{dia}:visitante:{codigo}", f"primeirocontato:{dia}:chamadas", f"primeirocontato:{dia}:esgotada"

    def _validade(self):
        """Segundos até uma hora depois da virada do dia. Depois disso, o banco apaga a conta."""
        agora = datetime.now(timezone.utc)
        amanha = (agora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return int((amanha - agora).total_seconds()) + 3600

    def _somar(self, conta, quanto):
        """Soma e devolve o total. Como é um passo só, duas pessoas juntas não recebem o mesmo número."""
        return self._pedir(["INCRBY", conta, quanto], ["EXPIRE", conta, self._validade()])[0]

    def usar_mensagem(self, visitante):
        conta = self._nomes(visitante)[0]
        if self._somar(conta, 1) <= protecao.MENSAGENS_POR_VISITANTE:
            return True
        self._somar(conta, -1)  # não valeu: desfaz
        return False

    def devolver_mensagem(self, visitante):
        conta = self._nomes(visitante)[0]
        if self._somar(conta, -1) < 0:  # o dia virou no meio do atendimento
            self._somar(conta, 1)

    def usar_chamada(self, precisa=1):
        _, chamadas, esgotada = self._nomes()
        if self._pedir(["EXISTS", esgotada])[0]:
            return False
        if self._somar(chamadas, 1) - 1 + precisa <= protecao.CHAMADAS_POR_DIA:
            return True
        self._somar(chamadas, -1)
        return False

    def marcar_esgotada(self):
        self._pedir(["INCRBY", self._nomes()[2], 1], ["EXPIRE", self._nomes()[2], self._validade()])

    def situacao(self, visitante, precisa):
        conta, chamadas, esgotada = self._nomes(visitante)
        usadas, feitas, acabou = self._pedir(["GET", conta], ["GET", chamadas], ["EXISTS", esgotada])
        return {"mensagens_restantes": max(0, protecao.MENSAGENS_POR_VISITANTE - usadas),
                "cota_disponivel": not acabou and feitas + precisa <= protecao.CHAMADAS_POR_DIA}


def escolher_limites():
    """No Vercel, sempre o banco, mesmo sem configurar: aí a IA fica desligada. No computador, a memória."""
    return LimitesNoBanco() if os.environ.get("VERCEL") else protecao.Limites()
