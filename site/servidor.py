"""Servidor do site, só com o que já vem no Python.

Abrir o site:          python site/servidor.py
Sem gastar o Groq:     python site/servidor.py --sem-ia

A classe se chama "handler" porque é esse nome que o Vercel procura.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import atendimento  # noqa: E402
import fila  # noqa: E402

PORTA = 8000
MAX_CORPO = 60_000  # tamanho máximo do que o navegador pode enviar

# Só estes arquivos podem ser abertos. Qualquer outro caminho dá "não encontrado".
ARQUIVOS = {
    "/": ("index.html", "text/html"),
    "/fila": ("fila.html", "text/html"),
    "/agente": ("agente.html", "text/html"),
    "/como-foi-feito": ("como-foi-feito.html", "text/html"),
    "/primeiro-contato.css": ("primeiro-contato.css", "text/css"),
    "/painel.js": ("painel.js", "text/javascript"),
    "/fila.js": ("fila.js", "text/javascript"),
    "/casos.js": ("casos.js", "text/javascript"),
    "/passos.js": ("passos.js", "text/javascript"),
    "/agente.js": ("agente.js", "text/javascript"),
    "/como-foi-feito.js": ("como-foi-feito.js", "text/javascript"),
    "/numeros.json": ("numeros.json", "application/json"),
    "/exemplos.json": ("exemplos.json", "application/json"),
}


def versao_do_codigo():
    """Muda quando algum arquivo .py do site ou do agente é salvo."""
    return {str(p): p.stat().st_mtime_ns for pasta in (AQUI, AQUI.parent / "agente") for p in pasta.glob("*.py")}


class Servidor(ThreadingHTTPServer):
    # No Windows, o padrão do Python deixa dois servidores na mesma porta, sem avisar.
    # Assim, o segundo não abre enquanto o primeiro estiver ligado.
    allow_reuse_address = os.name != "nt"


class handler(BaseHTTPRequestHandler):
    codigo_ao_ligar = None  # preenchido só ao rodar neste computador
    ia = staticmethod(atendimento.groq_do_site)  # None = IA desligada
    timeout = 30  # desiste de conexões paradas

    def enviar(self, codigo, conteudo, tipo="application/json"):
        if isinstance(conteudo, dict):
            conteudo = json.dumps(conteudo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        self.send_header("Cache-Control", "no-store")
        # Pede aos buscadores para não mostrar o site nos resultados.
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        # O navegador só aceita código e estilo vindos deste próprio site.
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(conteudo)

    def visitante(self):
        """Quem está usando. No Vercel, o endereço vem em um cabeçalho escrito por ele."""
        if os.environ.get("VERCEL"):
            return self.headers.get("x-forwarded-for", "").split(",")[0].strip() or "desconhecido"
        return self.client_address[0]

    def desatualizado(self):
        """O Python lê o código só ao ligar. Se ele mudou, avisa em vez de mostrar o site quebrado."""
        if self.codigo_ao_ligar is None or self.codigo_ao_ligar == versao_do_codigo():
            return False
        aviso = "O código do site mudou depois que este servidor foi ligado. Feche o servidor com Ctrl+C e ligue de novo."
        if self.command == "POST":
            self.enviar(503, {"aviso": aviso})
        else:
            self.enviar(503, aviso.encode("utf-8"), "text/plain")
        return True

    def do_GET(self):
        if self.desatualizado():
            return
        caminho = self.path.split("?")[0]
        if caminho == "/api/estado":
            return self.enviar(200, atendimento.estado(self.visitante(), self.ia is not None))
        if caminho == "/api/fila":
            gravacoes = (AQUI / "publico" / ARQUIVOS["/exemplos.json"][0]).read_text(encoding="utf-8")
            return self.enviar(200, fila.montar_fila(json.loads(gravacoes)))
        if caminho in ARQUIVOS:
            nome, tipo = ARQUIVOS[caminho]
            conteudo = (AQUI / "publico" / nome).read_bytes()
            if tipo == "text/html":  # a data entra aqui para aparecer mesmo se o resto da tela falhar
                conteudo = conteudo.replace(b"{{hoje}}", atendimento.hoje().encode("utf-8"))
            return self.enviar(200, conteudo, tipo)
        self.enviar(404, "Página não encontrada.".encode("utf-8"), "text/plain")

    def do_POST(self):
        if self.desatualizado():
            return
        if self.path != "/api/mensagem":
            return self.enviar(404, {"aviso": "Endereço não encontrado."})
        # Exigir JSON impede que outro site envie mensagens pelo navegador do visitante.
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.enviar(415, {"aviso": "Formato não aceito."})
        try:
            tamanho = int(self.headers.get("Content-Length", ""))
            if not 0 < tamanho <= MAX_CORPO:
                return self.enviar(413, {"aviso": "Mensagem grande demais."})
            corpo = json.loads(self.rfile.read(tamanho))
            if not isinstance(corpo, dict):
                raise ValueError
        except ValueError:
            return self.enviar(400, {"aviso": "Não consegui ler a mensagem."})
        try:
            codigo, resposta = atendimento.responder(corpo, self.visitante(), self.ia)
        except Exception as erro:  # o visitante não vê detalhes internos
            print("erro no atendimento:", type(erro).__name__)
            codigo, resposta = 500, {"aviso": "Algo deu errado no servidor. Tente de novo."}
        if codigo == 200:
            try:
                resposta["equipe"] = fila.para_a_equipe(resposta)
            except Exception as erro:  # é só um complemento: sem ele, a resposta sai como sempre
                print("erro ao montar o caso ao vivo:", type(erro).__name__)
        self.enviar(codigo, resposta)

    def log_message(self, formato, *partes):
        pass  # não registra endereço de visitante nem mensagem


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--sem-ia" in sys.argv:
        handler.ia = None
    try:
        # 127.0.0.1: só este computador consegue abrir.
        servidor = Servidor(("127.0.0.1", PORTA), handler)
    except OSError:
        sys.exit(f"Não liguei: a porta {PORTA} já está em uso, talvez por outro servidor do site. "
                 "Feche o outro com Ctrl+C e tente de novo.")
    handler.codigo_ao_ligar = versao_do_codigo()
    print(f"Site aberto em http://localhost:{PORTA}" + (" (IA desligada)" if handler.ia is None else ""))
    print("Para fechar, aperte Ctrl+C.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("Site fechado.")
