"""Mostra plano-b/site como o Cloudflare Pages: endereços sem .html e página 404 própria. Uso: python plano-b/servir.py <porta>"""
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

SITE = Path(__file__).resolve().parent / "site"


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a):
        super().__init__(*a, directory=str(SITE))

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlsplit(self.path)
        if u.path.endswith(".html"):
            self.send_response(308)
            self.send_header("Location", u.path[:-5] + ("?" + u.query if u.query else ""))
            self.end_headers()
            return
        f = (SITE / unquote(u.path).lstrip("/")).resolve()
        if u.path != "/" and f.is_relative_to(SITE):
            if f.with_name(f.name + ".html").is_file():
                self.path = u.path + ".html"
            elif not f.is_file():
                corpo = (SITE / "404.html").read_bytes()
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(corpo)
                return
        super().do_GET()


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
