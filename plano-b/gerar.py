"""Plano B: gera o portal inteiro em ficheiros simples, sem o Blogger, com o mesmo tema.

Uso: python plano-b/gerar.py <tema.xml> <publicacoes.json> <paginas.json> [--juntar robo/ensaio/previa.json] [endereço final]
Os JSON são cópias dos feeds do Blogger. O resultado fica em plano-b/site.
Com --juntar, entram também as novidades do ensaio do robô que já estão confirmadas e não são rascunho.
Com --tudo, entram também as que falta confirmar, com um aviso. Só serve para ver neste computador: não aceita endereço final.
Sem endereço final, o site sai marcado para os motores de busca não o mostrarem.
"""
import datetime as dt, html, json, re, shutil, sys, unicodedata
from pathlib import Path
from urllib.parse import quote, urlsplit

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "plano-b" / "site"
TITULO = "Oportunidades em 360°"
DESCRICAO = "Bolsas, cursos, emprego e programas internacionais, com o prazo à vista e a ligação à fonte."
CATEGORIAS = ["Bolsas de Estudo", "Cursos", "Emprego", "Estágios", "Empreendedorismo", "Internacional", "Guias"]
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
FEED = "'/feeds/posts/summary?alt=json&max-results=150&start-index='+i"
MARCA = "CORPO-DA-PUBLICACAO"
LOTE = 150
AVISO = '<p class="por-confirmar"><strong>Por confirmar.</strong> Esta página só aparece na cópia deste computador.</p>'

tudo = "--tudo" in sys.argv
if tudo:
    sys.argv.remove("--tudo")
novas = ""
if "--juntar" in sys.argv[:-1]:
    i = sys.argv.index("--juntar")
    novas = sys.argv[i + 1]
    del sys.argv[i:i + 2]
if len(sys.argv) not in (4, 5):
    sys.exit(__doc__)
if tudo and len(sys.argv) == 5:
    sys.exit("--tudo inclui publicações por confirmar e não pode ser usado com o endereço final.")
tema, f_pub, f_pag = sys.argv[1:4]
base = sys.argv[4].rstrip("/") if len(sys.argv) == 5 else ""
sys.argv = ["simulador", tema]
sys.path.insert(0, str(RAIZ / "testes"))
import simulador as sim  # o mesmo leitor do tema que a pré-visualização usa
sys.path.insert(0, str(RAIZ / "robo"))
import programas  # os títulos curtos dos mestrados
ERASMUS = json.loads((RAIZ / "robo" / "config.json").read_text(encoding="utf-8"))["fontes"]["erasmus"]


def com_nome(ident, titulo, corpo):
    """Título curto nos mestrados copiados do blogue antes de ele existir. O nome oficial passa para a primeira linha."""
    curto = programas.titulo_curto(ident, ERASMUS)
    if not curto or "nome-oficial" in corpo:
        return titulo, corpo
    return curto, re.sub(r"^(\s*<div[^>]*>)", lambda m: m[1] + programas.linha_oficial(titulo.removeprefix("Mestrado Erasmus Mundus: ")), corpo, count=1)


def caminho(e):
    """Endereço sem .html, que é como os alojamentos de ficheiros o mostram."""
    u = next(x["href"] for x in e["link"] if x["rel"] == "alternate")
    return re.sub(r"\.html$", "", urlsplit(u).path)


def curta(texto):
    """Descrição para os motores de busca: sem a linha do nome oficial."""
    texto = re.sub(r"^Nome oficial: «[^»]*»\s*", "", texto)
    return texto[:140].rsplit(" ", 1)[0] + "…" if len(texto) > 140 else texto


def montar(titulo, etiquetas, url, data, mudou, corpo, miniatura=""):
    video = re.search(r"youtube(?:-nocookie)?\.com/embed/([\w-]{11})(?![\w-])", corpo)
    capa = f"https://img.youtube.com/vi/{video[1]}/mqdefault.jpg" if video and video[1] != "videoseries" else re.sub(r"/default\.jpg$", "/mqdefault.jpg", miniatura)
    texto = " ".join(html.unescape(re.sub(r"(?s)<(style|script).*?</\1>|<!--.*?-->|<[^>]+>", " ", corpo.replace(AVISO, ""))).split())
    return dict(title=titulo, labels=etiquetas, url=url, date=data, mudou=mudou, corpo=corpo, capa=capa, inicio=texto[:300], resumo=curta(texto))


def juntar(ficheiro, posts):
    """Novidades do ensaio do robô, só as confirmadas e que não são rascunho."""
    agora, usados, saida = dt.datetime.now(dt.timezone.utc), {p["url"] for p in posts}, []
    for x in json.loads(Path(ficheiro).read_text(encoding="utf-8")):
        falta = x["rascunho"] or not x["confirmado"]
        x["title"], x["body"] = com_nome(x["id"], x["title"], x["body"])
        if falta and not tudo:
            continue
        if falta:
            x["body"] = "<div>" + AVISO + x["body"].removeprefix("<div>")
        nome = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFD", x["title"]).encode("ascii", "ignore").decode().lower())[:60].strip("-")
        url = base_url = f"/{agora:%Y/%m}/{nome}"
        n = 2
        while url in usados:
            url, n = f"{base_url}-{n}", n + 1
        usados.add(url)
        data = agora.isoformat(timespec="seconds")
        saida.append(montar(x["title"], x["labels"], url, data, data, x["body"]))
    return saida + posts


def ler(ficheiro):
    saida = []
    for e in json.loads(Path(ficheiro).read_text(encoding="utf-8"))["feed"].get("entry", []):
        corpo, ident = e["content"]["$t"], re.search(r'data-robo="([^"]+)"', e["content"]["$t"])
        titulo, corpo = com_nome(ident[1] if ident else "", e["title"]["$t"], corpo)
        saida.append(montar(titulo, [c["term"] for c in e.get("category", [])], caminho(e), e["published"]["$t"], e["updated"]["$t"], corpo, e.get("media$thumbnail", {}).get("url", "")))
    return saida
posts, paginas = ler(f_pub), ler(f_pag)
if novas:
    posts = juntar(novas, posts)
val0, cond0 = sim.val, sim.cond


def val(p, ctx):
    po, j = ctx.get("post") or {}, p.endswith(".jsonEscaped")
    p = p.replace(".jsonEscaped", "")
    data = po.get("date") or ""
    m = {"view.title.escaped": ctx.get("titulo"), "blog.title": TITULO, "blog.homepageUrl": base + "/", "post.featuredImage": po.get("capa"),
         "post.lastUpdated.iso8601": po.get("mudou"), "post.date": f"{int(data[8:10])} de {MESES[int(data[5:7]) - 1]} de {data[:4]}" if data else "",
         "post.url": (base if j else "") + (po.get("url") or "")}
    v = m[p] if p in m else val0(p, ctx)
    return json.dumps(v or "", ensure_ascii=False)[1:-1].replace("<", "\\u003c") if j else v or ""


sim.val = val
sim.cond = lambda c, v, ctx: bool((ctx.get("post") or {}).get("capa")) if c == "data:post.featuredImage" else cond0(c, v, ctx)


def cabeca(titulo, desc, url, imagem, tipo):
    a = lambda x: html.escape(x, quote=True)
    t = f'<meta charset="utf-8"><meta name="description" content="{a(desc)}"><meta property="og:title" content="{a(titulo)}"><meta property="og:description" content="{a(desc)}"><meta property="og:type" content="{tipo}"><link rel="icon" href="/favicon.png">'
    if imagem:
        t += f'<meta property="og:image" content="{a(imagem)}">'
    if not base:
        return t + '<meta name="robots" content="noindex">'
    return t + f'<link rel="canonical" href="{a(base + url)}"><meta property="og:url" content="{a(base + url)}">'


def gravar(nome, texto):
    f = SITE / nome
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texto, encoding="utf-8", newline="\n")


def pagina(nome, vista, ctx, titulo, desc, url, corpo=None, imagem="", tipo="website"):
    t = sim.page(vista, dict(ctx, titulo=titulo, body=f"<i>{MARCA}</i>" if corpo is not None else None))
    assert t.count(FEED) == 1, "o tema mudou a forma de ler o feed"
    t = t.replace(FEED, "'/dados/publicacoes-'+i+'.json'")
    if corpo is not None:
        assert t.count(f"<i>{MARCA}</i>") == 1, nome
        t = t.replace(f"<i>{MARCA}</i>", corpo.replace("https://oportaldasoportunidades.blogspot.com/", "/"))
    # Ligações internas sem .html, para não passarem por um redirecionamento
    t = re.sub(r"""(["'])(/(?:p|\d{4}/\d\d)/[\w-]+)\.html(?=["'?#])""", r"\1\2", t)
    t = t.replace("<head>", "<head>" + cabeca(titulo, desc, url, imagem, tipo), 1)
    gravar(nome, t)


def main():
    if SITE.exists():
        shutil.rmtree(SITE)
    pagina("index.html", "home", dict(posts=posts[:6]), TITULO, DESCRICAO, "/")
    pagina("404.html", "err", dict(posts=[]), "Página não encontrada", DESCRICAO, "/404")
    urls = ["/"]
    for c in CATEGORIAS:
        u = "/search/label/" + quote(c)
        pagina(f"search/label/{c}.html", "list", dict(posts=[p for p in posts if c in p["labels"]], label=c), f"{c} | {TITULO}", f"{c}: publicações mais recentes no portal {TITULO}.", u)
        urls.append(u)
    for p, vista in [(p, "post") for p in posts] + [(p, "page") for p in paginas]:
        pagina(p["url"][1:] + ".html", vista, dict(posts=[p]), p["title"], p["resumo"] or DESCRICAO, p["url"], p["corpo"], p["capa"], "article" if vista == "post" else "website")
        urls.append(p["url"])
    for i in range(0, max(len(posts), 1), LOTE):
        en = [dict(title={"$t": p["title"]}, link=[dict(rel="alternate", href=p["url"])], published={"$t": p["date"]}, summary={"$t": p["inicio"]},
                   category=[dict(term=x) for x in p["labels"]], **({"media$thumbnail": dict(url=p["capa"])} if p["capa"] else {})) for p in posts[i:i + LOTE]]
        gravar(f"dados/publicacoes-{i + 1}.json", json.dumps({"feed": {"entry": en, "openSearch$totalResults": {"$t": str(len(posts))}}}, ensure_ascii=False))
    gravar("robots.txt", "User-agent: *\nAllow: /\n" + (f"Sitemap: {base}/sitemap.xml\n" if base else ""))
    if base:
        gravar("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{html.escape(base + u)}</loc></url>" for u in urls) + "</urlset>\n")
    icone = next((RAIZ / "logotipo").glob("*icone*.png"), None)
    if icone:
        shutil.copy(icone, SITE / "favicon.png")
    print(f"{len(posts)} publicações, {len(paginas)} páginas, {sum(1 for f in SITE.rglob('*') if f.is_file())} ficheiros em {SITE}")


main()
