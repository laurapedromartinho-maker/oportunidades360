"""Ligação ao Blogger pela API oficial: cria, actualiza e retira só as publicações feitas pelo robô.

Cada publicação leva uma marca (data-robo) com o identificador da oportunidade. O registo.json guarda o que já foi
tratado, incluindo o que o dono apagou, para nada ser criado duas vezes.
Credenciais: variável BLOGGER_CREDENCIAIS, criada por autorizar.py. Nunca ficam no código nem no relatório.
"""
import datetime as dt
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html import escape, unescape

API = "https://www.googleapis.com/blogger/v3/blogs/"
FICHA = "https://oauth2.googleapis.com/token"
MARCA = re.compile(r"data-robo=[\"']([^\"']+)[\"']")
MODOS = ("rascunho", "publicar")
# O Blogger limita a velocidade: a 31/12/2026 recusou a sexta publicação seguida, com 2 segundos entre elas
ENTRE_NOVAS = 20
ESPERAS = (60, 120, 240)


class Erro(Exception):
    """Falha do Blogger. A mensagem pode ir para o relatório público: nunca leva credenciais."""
    def __init__(self, texto, codigo=None):
        super().__init__(texto)
        self.codigo = codigo


def enviar(metodo, url, dados=None, cabecalhos=None, repetir=True):
    """Pedido HTTP com resposta JSON. Só repete pedidos que não criam nada."""
    pedido = urllib.request.Request(url, data=dados, method=metodo, headers=cabecalhos or {})
    for n in range(3):
        try:
            with urllib.request.urlopen(pedido, timeout=60) as r:
                texto = r.read().decode("utf-8")
                return json.loads(texto) if texto.strip() else {}
        except urllib.error.HTTPError as e:
            if repetir and (e.code in (500, 502, 503) or e.code == 429 and metodo == "GET") and n < 2:
                time.sleep(5 * (n + 1))
                continue
            raise Erro(f"HTTP {e.code}{motivo(e)}", e.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if repetir and n < 2:
                time.sleep(5 * (n + 1))
                continue
            raise Erro(f"sem resposta ({type(e).__name__})") from None


def motivo(e):
    """Só o código curto do erro, por exemplo rateLimitExceeded ou invalid_grant."""
    try:
        d = json.loads(e.read().decode("utf-8", "replace"))["error"]
        nome = d if isinstance(d, str) else (d.get("errors") or [{}])[0].get("reason") or d.get("status", "")
        return ": " + re.sub(r"[^\w.]", "", nome)[:60] if nome else ""
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return ""


class Blogger:
    def __init__(self, blogue, credenciais, enviar=enviar):
        self.base, self.enviar = API + blogue, enviar
        try:
            c = json.loads(credenciais)
            corpo = {k: c[k] for k in ("client_id", "client_secret", "refresh_token")}
        except (ValueError, KeyError, TypeError):
            raise Erro("BLOGGER_CREDENCIAIS incompleta. Corra de novo robo/autorizar.py") from None
        try:
            r = enviar("POST", FICHA, urllib.parse.urlencode({**corpo, "grant_type": "refresh_token"}).encode())
        except Erro as e:
            raise Erro(f"o Google recusou a autorização ({e}). Corra de novo robo/autorizar.py") from None
        self.cab = {"Authorization": "Bearer " + r["access_token"], "Content-Type": "application/json; charset=utf-8"}

    def pedir(self, metodo, caminho="", parametros=(), corpo=None, repetir=True):
        url = self.base + caminho + ("?" + urllib.parse.urlencode(list(parametros)) if parametros else "")
        return self.enviar(metodo, url, None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode("utf-8"), self.cab, repetir)

    def confirmar(self, dominio):
        """Garante que o robô está a mexer no blogue certo."""
        d = self.pedir("GET")
        if urllib.parse.urlsplit(d.get("url", "")).hostname != dominio:
            raise Erro("o número do blogue não corresponde a " + dominio)

    def marcadas(self):
        """{identificador: publicação} de tudo o que o robô criou e ainda está no blogue."""
        saida, pagina = {}, None
        while True:
            par = [("status", s) for s in ("LIVE", "DRAFT", "SCHEDULED")] + [("view", "ADMIN"), ("fetchBodies", "true"), ("maxResults", 100)]
            d = self.pedir("GET", "/posts", par + ([("pageToken", pagina)] if pagina else []))
            for p in d.get("items", []):
                m = MARCA.search(p.get("content") or "")
                if m:
                    saida[unescape(m[1])] = p
            pagina = d.get("nextPageToken")
            if not pagina:
                return saida

    def criar(self, titulo, corpo, etiquetas, rascunho):
        # Sem repetição: se a resposta se perder, a marca mostra na recolha seguinte se ficou criada
        return self.pedir("POST", "/posts", [("isDraft", "true" if rascunho else "false")],
                          {"kind": "blogger#post", "title": titulo, "content": corpo, "labels": etiquetas}, repetir=False)

    def actualizar(self, post, corpo, etiquetas=None, titulo=None):
        return self.pedir("PATCH", "/posts/" + post, (), {"content": corpo, **({"labels": etiquetas} if etiquetas else {}), **({"title": titulo} if titulo else {})})

    def passar_a_rascunho(self, post):
        return self.pedir("POST", f"/posts/{post}/revert")

    def para_o_lixo(self, post):
        """O Blogger guarda no lixo, de onde o dono ainda pode recuperar."""
        return self.pedir("DELETE", "/posts/" + post, [("useTrash", "true")])


def marcar(corpo, ident):
    if not corpo.startswith("<div>"):
        raise ValueError("o corpo tem de começar por <div>")
    return f'<div data-robo="{escape(ident)}">' + corpo[5:]


def sincronizar(blog, itens, registo, cfg, agora, preparar, invalidos=(), pausa=time.sleep):
    """Retira o que expirou, renova os cursos e cria o que falta. Altera o registo. Devolve (linhas do relatório, houve erros).

    itens: por ordem de prioridade, os novos e os já tratados. preparar(item) devolve title, labels e body.
    """
    hoje, linhas = agora.date().isoformat(), []
    modo = cfg["modo"]
    if modo not in MODOS:
        raise Erro(f"modo desconhecido em config.json: {modo}")
    falhas, limitado, esperas = 0, False, list(ESPERAS)

    def tentar(texto, accao, descanso=2):
        nonlocal falhas, limitado
        try:
            while True:
                try:
                    r = accao()
                    break
                except Erro as e:
                    # 429 quer dizer que o pedido foi recusado, por isso repetir não cria nada em duplicado
                    if e.codigo != 429 or not esperas:
                        raise
                    pausa(esperas.pop(0))
            linhas.append(texto)
            pausa(descanso)
            return r if r is not None else {}
        except Erro as e:
            if e.codigo == 429:
                limitado = True
                raise
            falhas += 1
            linhas.append(f"ERRO do Blogger: {texto}: {e}")
            if e.codigo in (401, 403) or falhas >= 3:
                raise
        return None

    no_blogue = blog.marcadas()
    # O que está no blogue e falta no registo (por exemplo, se a gravação falhou da última vez)
    for ident, p in no_blogue.items():
        prazo = next((e[7:] for e in p.get("labels", []) if re.fullmatch(r"Prazo: \d{4}-\d\d-\d\d", e)), None)
        r = registo.setdefault(ident, {"criado": hoje, "prazo": prazo})
        r["post"] = p["id"]
    atuais = {i["id"]: i for i in itens}
    ligar_percursos(cfg.get("percursos", []), atuais, cfg.get("titulos", {}), no_blogue, registo, invalidos)

    try:
        # 1. As fontes de emprego exigem que as vagas expiradas saiam
        for ident, r in registo.items():
            if r.get("retirado") or not ident.startswith(("himalayas:", "jobicy:")) or not r.get("prazo") or r["prazo"] >= hoje:
                continue
            if ident not in no_blogue or tentar(f"retirada para o lixo (vaga expirada): {no_blogue[ident]['title']}", lambda: blog.para_o_lixo(r["post"])) is not None:
                r["retirado"] = hoje

        # Muitas mudanças seguidas parecem spam ao Google: as actualizações também têm limite por dia
        mudadas = sum(r.get("actualizado") == hoje for r in registo.values())
        adiadas = 0

        # 2. Vagas e programas: quando os requisitos ou o prazo passam a ser conhecidos ou mudam, actualiza o texto e as etiquetas
        for ident, p in no_blogue.items():
            r, c = registo[ident], atuais.get(ident)
            if c and versao(c) and not c.get("por_confirmar") and r.get("versao") != versao(c):
                if mudadas >= cfg["maximo_actualizacoes"]:
                    adiadas += 1
                    continue
                novo = preparar(c)
                if tentar(f"informação actualizada: {p['title']}", lambda: blog.actualizar(p["id"], marcar(novo["body"], ident), novo["labels"], novo["title"] if c.get("oficial") else None), ENTRE_NOVAS) is not None:
                    r.update(versao=versao(c), prazo=c["prazo"], actualizado=hoje)
                    mudadas += 1

        # 3. Cursos do YouTube: dados com menos de 30 dias; os que deixaram de se poder ver passam a rascunho
        limite = (agora - dt.timedelta(days=cfg["renovar_ate_dias"])).date().isoformat()
        # Primeiro os que estão há mais tempo sem confirmar
        for ident, p in sorted(no_blogue.items(), key=lambda x: registo[x[0]].get("visto", registo[x[0]]["criado"])):
            if not ident.startswith("yt:"):
                continue
            r, c = registo[ident], atuais.get(ident)
            if c and c["confirmado"]:
                if r.get("dados") == dados(c):
                    r["visto"] = hoje
                    continue
                if mudadas >= cfg["maximo_actualizacoes"]:
                    adiadas += 1
                    continue
                novo = preparar(c)
                if tentar(f"dados renovados: {p['title']}", lambda: blog.actualizar(p["id"], marcar(novo["body"], ident), novo["labels"], novo["title"])) is not None:
                    r.update(visto=hoje, dados=dados(c), actualizado=hoje)
                    mudadas += 1
            elif p.get("status") == "LIVE" and (ident in invalidos or r.get("visto", r["criado"]) < limite):
                tentar(f"passou a rascunho (o curso já não se pode confirmar): {p['title']}", lambda: blog.passar_a_rascunho(p["id"]))
        if adiadas:
            linhas.append(f"{adiadas} actualizações ficam para outro dia (máximo {cfg['maximo_actualizacoes']} por dia)")

        # 4. Novidades, com limite por dia mesmo que o robô corra várias vezes
        feitos = [r for r in registo.values() if r.get("criado") == hoje and "rascunho" in r]
        restam = {False: cfg["maximo_por_dia"] - sum(not r["rascunho"] for r in feitos),
                  True: cfg["maximo_rascunhos"] - sum(r["rascunho"] for r in feitos)}
        recusadas = criadas = 0
        for c in itens:
            tipo = bool(c.get("rascunho"))
            if c["id"] in registo or not c["confirmado"] or restam[tipo] <= 0:
                continue
            p, rascunho = preparar(c), tipo or modo == "rascunho"
            try:
                feito = tentar(("rascunho criado: " if rascunho else "PUBLICADO: ") + p["title"],
                               lambda: blog.criar(p["title"], marcar(p["body"], c["id"]), p["labels"], rascunho), ENTRE_NOVAS)
            except Erro as e:
                if e.codigo != 403:
                    raise
                # Tudo o resto já funcionou, por isso não é a autorização. Tenta uma publicação diferente:
                # se também for recusada, o Blogger não aceita mais por agora
                recusadas += 1
                if recusadas == 2:
                    linhas.append("O Blogger não aceita mais publicações novas por agora. O resto fica para a próxima recolha.")
                    if criadas:
                        falhas -= recusadas
                    break
                pausa(ESPERAS[0])
                continue
            if feito is not None:
                criadas += 1
                restam[tipo] -= 1
                registo[c["id"]] = {"post": feito["id"], "criado": hoje, "prazo": c.get("prazo"), "rascunho": tipo}
                if c["id"].startswith("yt:"):
                    registo[c["id"]].update(visto=hoje, dados=dados(c))
                if versao(c):
                    registo[c["id"]]["versao"] = versao(c)
    except Erro:
        linhas.append("O Blogger pediu para abrandar. O resto fica para a próxima recolha." if limitado else "Parei por aqui. O resto fica para a próxima recolha.")
    return linhas or ["nada a fazer"], falhas > 0


def versao(c):
    """Muda quando mudam os requisitos, o prazo ou o título curto escritos por nós. Vazia se não houver nenhum."""
    partes = [c.get("datas"), c.get("detalhes")] + ([c["titulo"], c["oficial"]] if c.get("oficial") else [])
    return hashlib.sha256(json.dumps(partes, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12] if any(partes) else None


def ligar_percursos(percursos, atuais, titulos, no_blogue=None, registo=None, invalidos=()):
    """Diz a cada curso em que passo está e que cursos vêm antes e depois. Só há ligação para os que estão publicados."""
    no_blogue, registo = no_blogue or {}, registo or {}
    for p in percursos:
        passos = []
        for s in p["passos"]:
            ident = "yt:" + s["id"]
            post = no_blogue.get(ident, {})
            url = post.get("url") if post.get("status") == "LIVE" and ident not in invalidos else None
            if url:
                url = re.sub(r"^http:", "https:", url)
            if ident in invalidos or s["id"] not in titulos:
                continue
            canal = (registo.get(ident, {}).get("dados") or [None])[0] or s.get("canal")
            passos.append(dict(id=ident, titulo=titulos[s["id"]], nota=s["nota"], url=url, canal=canal))
        if len(passos) > 1:
            for s in passos:
                if s["id"] in atuais:
                    atuais[s["id"]]["percurso"] = dict(nome=p["nome"], frase=p["frase"], passos=passos)


def dados(c):
    """O que pode mudar num curso do YouTube."""
    base = [c.get("canal"), c.get("aulas"), c.get("minutos"), c.get("primeira")]
    if c.get("lista_aulas"):
        # O número muda quando muda o aspecto da lista, para os cursos já publicados se actualizarem
        base.append("5:" + hashlib.sha256(json.dumps([c["titulo"], c["lista_aulas"]], ensure_ascii=False).encode()).hexdigest()[:12])
    if c.get("percurso"):
        base.append("p3:" + hashlib.sha256(json.dumps(c["percurso"], ensure_ascii=False).encode()).hexdigest()[:12])
    return base
