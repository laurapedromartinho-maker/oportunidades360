"""Bolsas e outros programas. Saem sempre como rascunho, para o dono confirmar antes de publicar.

Erasmus Mundus: feed do catálogo da União Europeia, com licença CC BY 4.0 (exige crédito e indicar alterações):
https://commission.europa.eu/legal-notice_en
Oficiais: textos escritos por nós em config.json, com ligação à página de quem dá a bolsa. O robô só abre essa
página para confirmar que os factos continuam lá. Se mudaram, não prepara nada e avisa.
"""
import datetime as dt
import re
import xml.etree.ElementTree as E
from concurrent.futures import ThreadPoolExecutor
from html import escape

from comum import MUNDO, ligacao_segura, limpar, obter_texto

MESES = {m: n for n, m in enumerate("jan fev mar abr mai jun jul ago set out nov dez".split(), 1)}


def programa(**k):
    return {**dict(tipo="programa", rascunho=True, confirmado=True, nivel=None, abre=None, prazo=None, oficial=None, ficha={}, requisitos=[], rever=[], credito=None), **k}


# ---------- Erasmus Mundus ----------

def ler_erasmus(cfg, agora):
    return juntar_prazos(escolher_erasmus(obter_texto(cfg["feed"]), cfg, agora), cfg, agora)


def juntar_prazos(itens, cfg, agora, abrir=None):
    """Prazos lidos por nós no site de cada mestrado. Só contam enquanto a página oficial disser o mesmo."""
    prazos, hoje, avisos, saida = cfg.get("prazos", {}), agora.date().isoformat(), [], []

    def ler(c):
        try:
            return (abrir or obter_texto)(prazos[c["id"]]["pagina"])
        except Exception as e:  # um site em baixo não pára os outros
            return e
    com = [c for c in itens if c["id"] in prazos]
    with ThreadPoolExecutor(max_workers=4) as grupo:
        paginas = dict(zip([c["id"] for c in com], grupo.map(ler, com)))
    for c in itens:
        p, html = prazos.get(c["id"]), paginas.get(c["id"])
        if "nomes" in cfg and not c.get("oficial"):
            avisos.append(f"erasmus: {c['titulo']}: FALTA O TÍTULO EM PORTUGUÊS para {c['id']} (nomes, em config.json)")
        # Enquanto não se confirma, o que já está publicado fica como está
        c["por_confirmar"] = bool(p)
        if p and isinstance(html, Exception):
            avisos.append(f"erasmus: {c['titulo']}: não consegui confirmar o prazo ({html})")
        elif p and re.sub(r"\s+", "", p["prova"]).lower() not in compacto(html):
            avisos.append(f"erasmus: {c['titulo']}: A PÁGINA MUDOU, rever o prazo em config.json: {p['pagina']}")
        elif p and p["prazo"] < hoje:
            avisos.append(f"erasmus: {c['titulo']}: encerrado a {p['prazo']}")
            continue
        elif p:
            ficha = {k: v for k, v in c["ficha"].items() if k != "Candidaturas"}
            if p.get("previsto"):
                ficha["Candidaturas"] = f"Datas previstas, ainda por confirmar pelo mestrado: de {dia(p['abre'])} a {dia(p['prazo'])}"
            else:
                c.update(prazo=p["prazo"], abre=p["abre"] if p["abre"] and p["abre"] > hoje else None)
                c["rever"] = [r for r in c["rever"] if not r.startswith("prazo")]
            if p.get("atencao"):
                ficha["Atenção"] = p["atencao"]
            c.update(ficha=ficha, datas=[p["abre"], p["prazo"], bool(p.get("previsto"))], por_confirmar=False)
        saida.append(c)
    return saida, avisos


def dia(iso):
    return "/".join(reversed(iso.split("-")))


def linha_oficial(nome):
    """Primeira linha da publicação. O tema lê o que está entre « » para o mostrar por baixo do título."""
    return f"<p class='nome-oficial'>Nome oficial: «{escape(nome.replace('«', '').replace('»', ''))}»</p>"


def titulo_curto(ident, cfg):
    """O título em português, escrito por nós em config.json. O catálogo só traz o nome oficial, quase sempre em inglês."""
    nome = cfg.get("nomes", {}).get(ident)
    return "Mestrado Erasmus Mundus em " + nome if nome else None


def escolher_erasmus(xml, cfg, agora):
    saida = []
    for i in E.fromstring(xml).iter("item"):
        cat = {}
        for c in i.findall("category"):
            cat.setdefault(c.get("domain"), []).append(limpar(c.text))
        titulo, url = limpar(i.findtext("title")), (i.findtext("link") or "").strip()
        anos = [int(a) for a in cat.get("Years for EMJMD", []) if a.isdigit()]
        # Os programas antigos do catálogo podem já não ter bolsas; os sem https ficam de fora
        if not titulo or not anos or max(anos) < agora.year - cfg["idade_maxima_anos"] or not url.startswith("https://"):
            continue
        nome = re.sub(r"^(Erasmus Mundus (Joint )?Master( Degree| of Science)?|EMJMD) in ", "", titulo)
        areas = [cfg["areas"][a] for a in cat.get("Studies", []) if a in cfg["areas"]]
        meses = re.match(r"(\d+) months", (cat.get("ECTS Duration") or [""])[0])
        n = len(cat.get("EMJMD Universities", []))
        ident = "em:" + (i.findtext("{http://www.w3.org/2005/Atom}id") or url).rsplit("/", 1)[-1]
        curto = titulo_curto(ident, cfg)
        saida.append(programa(
            id=ident, fonte="Erasmus Mundus", titulo=curto or "Mestrado Erasmus Mundus: " + nome, oficial=titulo if curto else None, url=url,
            categoria="Bolsas de Estudo", nivel="Mestrado", paises=[MUNDO],
            resumo=("Mestrado europeu dado em conjunto por universidades de vários países, aberto a candidatos de todo o mundo. "
                    "Os melhores candidatos podem receber uma bolsa que cobre os custos de participação e ajuda na viagem, no visto e na estadia."),
            ficha={"Áreas de estudo": ", ".join(dict.fromkeys(areas)), "Duração": f"{meses[1]} meses" if meses else "",
                   "Universidades": f"{n} no consórcio" if n > 1 else "", "Candidaturas": "Normalmente entre outubro e janeiro. Confirme a data no site do mestrado."},
            requisitos=["Ter uma licenciatura, ou estar no último ano e terminá-la antes de o mestrado começar.", "Candidatar-se diretamente no site do mestrado."],
            rever=["prazo no site do mestrado", "se ainda há bolsas nesta edição"] + ([] if curto else ["título curto em português (nomes, em config.json)"]),
            credito=("Dados adaptados e traduzidos do catálogo Erasmus Mundus, © União Europeia, licença CC BY 4.0", cfg["catalogo"])))
    return saida


# ---------- Programas oficiais, escritos por nós ----------

def ler_oficiais(cfg, agora):
    def abrir(p):
        try:
            return obter_texto(p.get("pagina") or p["url"])
        except Exception as e:  # um site em baixo não pára os outros
            return e
    with ThreadPoolExecutor(max_workers=4) as grupo:
        paginas = list(grupo.map(abrir, cfg["programas"]))
    return escolher_oficiais(paginas, cfg, agora)


def compacto(html):
    """Só as letras visíveis, sem espaços: há sites que partem as palavras com HTML."""
    return re.sub(r"\s+", "", limpar(re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", html))).lower()


def datas_da_pagina(html):
    """Lê "Data de início 04 fev 2026 / 10:00 Data de fim 08 jun 2026 / 15:00" (Gulbenkian)."""
    m = re.search(r"datadeinício(\d\d)(\w{3})(\d{4}).*?datadefim(\d\d)(\w{3})(\d{4})", compacto(html))
    if not m or m[2] not in MESES or m[5] not in MESES:
        return None
    return dt.date(int(m[3]), MESES[m[2]], int(m[1])).isoformat(), dt.date(int(m[6]), MESES[m[5]], int(m[4])).isoformat()


def escolher_oficiais(paginas, cfg, agora):
    saida, avisos, hoje = [], [], agora.date().isoformat()
    for p, html in zip(cfg["programas"], paginas):
        if isinstance(html, Exception):
            avisos.append(f"oficiais: {p['titulo']}: página não abriu ({html})")
            continue
        faltam = [x for x in p["prova"] if re.sub(r"\s+", "", x).lower() not in compacto(html)]
        if faltam:
            avisos.append(f"oficiais: {p['titulo']}: A PÁGINA MUDOU, rever em config.json. Já não diz: {'; '.join(faltam)}")
            continue
        abre, prazo = p.get("abre"), p.get("prazo")
        if p.get("ler_datas"):
            datas = datas_da_pagina(html)
            if not datas:
                avisos.append(f"oficiais: {p['titulo']}: não consegui ler as datas da página")
                continue
            abre, prazo = datas
        if prazo and prazo < hoje:
            avisos.append(f"oficiais: {p['titulo']}: encerrada a {prazo}. Continuo a vigiar.")
            continue
        if not ligacao_segura(p["url"], p["dominio"]):
            avisos.append(f"oficiais: {p['titulo']}: ligação recusada")
            continue
        saida.append(programa(id=f"of:{p['id']}:{prazo or p.get('edicao', '')}", fonte=p["entidade"], titulo=p["titulo"], url=p["url"], categoria=p["categoria"],
                              nivel=p.get("nivel"), paises=p["paises"], resumo=p["resumo"], ficha=p["ficha"], requisitos=p["requisitos"],
                              rever=p["rever"], abre=abre if abre and abre > hoje else None, prazo=prazo))
    return saida, avisos
