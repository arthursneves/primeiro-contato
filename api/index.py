"""Porta de entrada do site no Vercel. Usa o mesmo servidor que roda no computador."""
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "site"))
import servidor  # noqa: E402


def caminho_pedido(endereco):
    """O vercel.json manda tudo para /api/index e anota em "caminho" a página que a pessoa pediu.

    Se o Vercel entregar o endereço original, ele já serve como está.
    """
    partes = urlsplit(endereco)
    if partes.path in ("/api/index", "/api/index.py", "/api"):
        return "/" + parse_qs(partes.query).get("caminho", [""])[0].lstrip("/")
    return partes.path


class handler(servidor.handler):  # o Vercel procura por este nome
    def do_GET(self):
        self.path = caminho_pedido(self.path)
        super().do_GET()

    def do_POST(self):
        self.path = caminho_pedido(self.path)
        super().do_POST()
