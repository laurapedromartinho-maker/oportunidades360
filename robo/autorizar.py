"""Autoriza o robô a publicar no blogue. Corre-se uma vez, no computador do dono: python robo/autorizar.py

Abre a página do Google, onde o dono escolhe a conta do blogue e carrega em Permitir. No fim, copia para a área de
transferência o texto a colar no segredo BLOGGER_CREDENCIAIS do GitHub. Não mostra nem grava nada em ficheiros.
"""
import base64
import hashlib
import json
import re
import secrets
import subprocess
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

from blogger import FICHA, Erro, enviar

AMBITO = "https://www.googleapis.com/auth/blogger"


def endereco(cliente, volta, estado, verificador):
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(dict(
        client_id=cliente, redirect_uri=volta, response_type="code", scope=AMBITO, state=estado, access_type="offline",
        prompt="consent select_account", code_challenge=desafio, code_challenge_method="S256"))


def ler_resposta(caminho, estado):
    """Código devolvido pelo Google, None se o pedido não for a resposta esperada."""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(caminho).query)
    if not secrets.compare_digest(q.get("state", [""])[0], estado):
        return None
    if "code" not in q:
        raise Erro("a autorização foi recusada: " + q.get("error", ["sem código"])[0][:60])
    return q["code"][0]


def esperar_codigo(servidor, estado):
    resultado = {}

    class Pagina(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                resultado["codigo"] = ler_resposta(self.path, estado)
                texto = "Já pode fechar esta página e voltar à janela do robô." if resultado["codigo"] else "Pedido desconhecido."
            except Erro as e:
                resultado["erro"], texto = e, "A autorização foi recusada. Volte à janela do robô."
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"<!DOCTYPE html><meta charset='utf-8'><title>Robô</title><p style='font:20px sans-serif'>{texto}".encode())

        def log_message(self, *a):
            """O endereço traz o código: não se escreve no ecrã."""

    servidor.RequestHandlerClass = Pagina
    while not resultado.get("codigo"):
        servidor.handle_request()
        if "erro" in resultado:
            raise resultado["erro"]
    return resultado["codigo"]


def copiado():
    """O texto que está na área de transferência."""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, text=True, errors="replace")
    return r.stdout.strip()


def pedir(instrucao, valido, engano):
    """Lê o valor copiado, sem o mostrar nem obrigar a colar. Insiste até estar certo."""
    while True:
        input(instrucao)
        valor = copiado()
        if valido(valor):
            print("   Recebido.\n")
            return valor
        print("   " + engano + "\n")


def main():
    print("Não precisa de colar nada aqui. Basta copiar na página do Google e carregar em Enter.\n")
    cliente = pedir("1. Copie o ID do cliente e carregue em Enter nesta janela. ",
                    lambda v: re.fullmatch(r"[\w-]+\.apps\.googleusercontent\.com", v),
                    "O que está copiado não é o ID do cliente. Termina em .apps.googleusercontent.com")
    segredo = pedir("2. Copie a chave secreta do cliente e carregue em Enter nesta janela. ",
                    lambda v: re.fullmatch(r"[\w-]{20,100}", v),
                    "O que está copiado não parece a chave secreta. Copie-a de novo.")
    estado, verificador = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    with HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as servidor:
        volta = f"http://127.0.0.1:{servidor.server_port}"
        print("\n3. Na página que se abriu, escolha a conta DONA DO BLOGUE e carregue em Permitir.")
        webbrowser.open(endereco(cliente, volta, estado, verificador))
        codigo = esperar_codigo(servidor, estado)
    r = enviar("POST", FICHA, urllib.parse.urlencode(dict(client_id=cliente, client_secret=segredo, code=codigo, code_verifier=verificador,
                                                         redirect_uri=volta, grant_type="authorization_code")).encode(), repetir=False)
    if not r.get("refresh_token"):
        raise Erro("o Google não devolveu a autorização permanente. Corra o programa outra vez.")
    texto = json.dumps(dict(client_id=cliente, client_secret=segredo, refresh_token=r["refresh_token"]))
    subprocess.run(["clip"], input=texto.encode("ascii"), check=True)
    print("\nPronto. O texto está copiado. Cole-o (Ctrl+V) no segredo BLOGGER_CREDENCIAIS do GitHub.")
    input("Depois de colar, carregue em Enter para limpar a área de transferência. ")
    subprocess.run(["clip"], input=b"", check=True)


if __name__ == "__main__":
    try:
        main()
    except Erro as e:
        sys.exit(f"Não resultou: {e}")
