"""Funções partilhadas pelas fontes do robô."""
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html import unescape

AGENTE = "PortalOportunidades-robo/1.0"
MUNDO = "Todo o mundo"


def obter_json(url, parametros=None, cabecalhos=None, tentativas=3):
    return json.loads(obter_texto(url, parametros, cabecalhos, tentativas))


def obter_texto(url, parametros=None, cabecalhos=None, tentativas=3):
    if parametros:
        url += "?" + urllib.parse.urlencode(parametros)
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE, **(cabecalhos or {})})
    for n in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or n == tentativas - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if n == tentativas - 1:
                raise
        time.sleep(3 * (n + 1))


def limpar(texto):
    """Texto simples, numa linha, sem HTML nem caracteres invisíveis."""
    texto = unescape(re.sub(r"<[^>]+>", " ", texto or ""))
    texto = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


def encurtar(texto, n=260):
    if len(texto) <= n:
        return texto
    return texto[:n].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def ligacao_segura(url, dominio):
    p = urllib.parse.urlsplit(url or "")
    return p.scheme == "https" and p.hostname == dominio


def duracao(minutos):
    if not minutos:
        return ""
    if minutos < 60:
        return f"{minutos} minutos"
    h, m = divmod(minutos, 60)
    return f"{h} h" + (f" {m} min" if m else "")


def minutos_iso(valor):
    """PT1H2M3S (ou P1DT2H) em segundos."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", valor or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def momento(valor):
    return dt.datetime.fromisoformat(valor.replace("Z", "+00:00")) if valor else None


def intercalar(grupos, limite):
    """Um de cada grupo à vez, até ao limite."""
    grupos, saida = [list(g) for g in grupos if g], []
    while grupos and len(saida) < limite:
        for g in list(grupos):
            if len(saida) < limite:
                saida.append(g.pop(0))
            if not g:
                grupos.remove(g)
    return saida
