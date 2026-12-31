"""Fontes de empregos do robô. Só entram fontes que autorizam por escrito o uso em sites comerciais.

Himalayas: https://himalayas.app/terms (cláusula 113). Obriga a usar a ligação deles sem alterações, a mostrar
a fonte e a retirar vagas expiradas. Proíbe reenviar as vagas a terceiros e usar dados estruturados JobPosting.
Jobicy: https://jobicy.com/terms-and-conditions (secção 4.7). Obriga a dar crédito com ligação directa.
"""
import datetime as dt
import re
import time

from comum import MUNDO, intercalar, ligacao_segura, limpar, obter_json
from detalhes import so_texto

PAISES = {"Angola": "Angola", "Mozambique": "Moçambique", "Brazil": "Brasil", "Portugal": "Portugal", "Cape Verde": "Cabo Verde",
          "Cabo Verde": "Cabo Verde", "Guinea-Bissau": "Guiné-Bissau", "Sao Tome and Principe": "São Tomé e Príncipe",
          "São Tomé and Príncipe": "São Tomé e Príncipe", "Timor-Leste": "Timor-Leste", "East Timor": "Timor-Leste"}
NIVEIS = {"Entry-level": "Início de carreira", "Mid-level": "Com experiência"}
CONTRATOS = {"full time": "Tempo inteiro", "part time": "Tempo parcial", "contractor": "Prestação de serviços", "contract": "Prestação de serviços",
             "freelance": "Prestação de serviços", "temporary": "Temporário", "intern": "Estágio", "internship": "Estágio", "volunteer": "Voluntariado"}
PERIODOS = {"hourly": "por hora", "weekly": "por semana", "fortnightly": "por quinzena", "monthly": "por mês", "annual": "por ano", "yearly": "por ano"}


def arrumar(titulo):
    """Tira emojis, códigos internos e espaços a mais."""
    titulo = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", limpar(titulo))
    titulo = re.sub(r"\(\s*#?\d{4,}\s*\)|[-–|]?\s*#\d+", "", titulo)
    titulo = re.sub(r"\(\s+", "(", re.sub(r"\s+", " ", titulo))
    return titulo.strip(" -–|")


def salario(minimo, maximo, moeda, periodo):
    valores = [float(v) for v in (minimo, maximo) if v]
    if not valores or not moeda or periodo not in PERIODOS:
        return None
    n = [f"{v:,.0f}".replace(",", " ") if v == int(v) else f"{v:.2f}".replace(".", ",") for v in sorted(set(valores))]
    return f"{' a '.join(n)} {moeda} {PERIODOS[periodo]}"


def vaga(fonte, ident, titulo, empresa, url, paises, niveis, contrato, publicado, expira, valor, texto=None):
    contrato = CONTRATOS.get((contrato or "").lower().replace("-", " "))
    estagio = contrato in ("Estágio", "Voluntariado")
    return dict(id=f"{fonte.lower()}:{ident}", tipo="vaga", fonte=fonte, titulo=f"{titulo} ({empresa})", cargo=titulo, empresa=empresa,
                url=url, paises=paises, nivel=niveis[0] if len(niveis) == 1 else None, contrato=contrato, salario=valor,
                publicado=publicado, prazo=expira.date().isoformat(), categoria="Estágios" if estagio else "Emprego",
                rascunho=estagio, confirmado=True, texto=texto)


def aceitar(titulo, empresa, publicado, expira, cfg, agora):
    """Regras comuns: recente, por expirar, sem direcção nem anúncios com sinais de esquema."""
    return (titulo and empresa and publicado and expira
            and agora - dt.timedelta(days=cfg["idade_maxima_dias"]) <= publicado and expira > agora + dt.timedelta(days=2)
            and not re.search(cfg["excluir_titulo"], titulo, re.I) and not re.search(cfg["excluir_lingua_ou_zona"], titulo, re.I)
            and empresa.lower() not in (e.lower() for e in cfg["excluir_empresas"]))


def variar(vagas, maximo, prioritarios):
    """Mais recentes primeiro, com um máximo por empresa e sem repetir cargos. Alterna vagas abertas aos países prioritários com as restantes."""
    saida, vistos, conta = [], set(), {}
    for v in sorted(vagas, key=lambda v: v["publicado"], reverse=True):
        chave, e = (v["cargo"].lower(), v["empresa"].lower()), v["empresa"].lower()
        if chave in vistos or conta.get(e, 0) >= maximo:
            continue
        vistos.add(chave)
        conta[e] = conta.get(e, 0) + 1
        saida.append(v)
    alvo = {MUNDO, *prioritarios}
    return intercalar([[v for v in saida if alvo & set(v["paises"])], [v for v in saida if not alvo & set(v["paises"])]], len(saida))


# ---------- Himalayas ----------

def ler_himalayas(cfg, agora):
    brutas = []
    for n, pesquisa in enumerate(cfg["pesquisas"]):
        if n:
            time.sleep(1)
        d = obter_json("https://himalayas.app/jobs/api/search", {"limit": 20, "sort": "recent", "ai_training": "hide", **pesquisa})
        brutas += d["jobs"]
    return escolher_himalayas(brutas, cfg, agora)


def instante(segundos):
    return dt.datetime.fromtimestamp(int(segundos), dt.timezone.utc) if segundos else None


def escolher_himalayas(brutas, cfg, agora):
    saida, vistos = [], set()
    for j in brutas:
        titulo, empresa = arrumar(j.get("title")), arrumar(j.get("companyName"))
        publicado, expira = instante(j.get("pubDate")), instante(j.get("expiryDate"))
        senioridade = j.get("seniority") or []
        if j.get("guid") in vistos or not aceitar(titulo, empresa, publicado, expira, cfg, agora):
            continue
        # Só vagas ao alcance de quem começa ou tem alguma experiência
        if not senioridade or not set(senioridade) <= set(NIVEIS) or not ligacao_segura(j.get("applicationLink"), "himalayas.app"):
            continue
        limites = j.get("locationRestrictions") or []
        paises = sorted({PAISES[p] for p in limites if p in PAISES}) if limites else [MUNDO]
        if not paises:
            continue
        vistos.add(j["guid"])
        saida.append(vaga("Himalayas", j["guid"].split("/companies/")[-1], titulo, empresa, j["applicationLink"], paises,
                          [NIVEIS[s] for s in NIVEIS if s in senioridade], j.get("employmentType"), publicado, expira,
                          salario(j.get("minSalary"), j.get("maxSalary"), j.get("currency"), j.get("salaryPeriod") or "annual")))
    return variar(saida, cfg["maximo_por_empresa"], cfg["paises_prioritarios"])


# ---------- Jobicy ----------

def ler_jobicy(cfg, agora):
    brutas = []
    for n, zona in enumerate(cfg["zonas"]):
        if n:
            time.sleep(2)
        brutas += obter_json("https://jobicy.com/api/jobs", {"count": 100, "geo": zona})["jobs"]
    return escolher_jobicy(brutas, cfg, agora)


def escolher_jobicy(brutas, cfg, agora):
    saida, vistos = [], set()
    for j in brutas:
        titulo, empresa = arrumar(j.get("jobTitle")), arrumar(j.get("companyName"))
        datas = [dt.datetime.fromisoformat(j[k]) if j.get(k) else None for k in ("pubDate", "expiryDate")]
        if j.get("id") in vistos or not aceitar(titulo, empresa, *datas, cfg, agora):
            continue
        if j.get("jobLevel") not in cfg["niveis"] or not ligacao_segura(j.get("url"), "jobicy.com"):
            continue
        # O filtro deles é largo: confirma-se o local escrito na própria vaga
        locais = [limpar(x) for x in (j.get("jobGeo") or "").split(",")]
        paises = [MUNDO] if "Anywhere" in locais else sorted({PAISES[p] for p in locais if p in PAISES} | ({"Brasil"} if "LATAM" in locais else set()))
        if not paises:
            continue
        vistos.add(j["id"])
        tipos = j.get("jobType") or [None]
        saida.append(vaga("Jobicy", j["id"], titulo, empresa, j["url"], paises, [cfg["niveis"][j["jobLevel"]]] if cfg["niveis"][j["jobLevel"]] else [],
                          tipos[0], *datas, salario(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency"), j.get("salaryPeriod")), so_texto(j.get("jobDescription"))))
    return variar(saida, cfg["maximo_por_empresa"], cfg["paises_prioritarios"])
