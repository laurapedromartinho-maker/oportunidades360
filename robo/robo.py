"""Robô do Oportunidades em 360°.

Recolhe cursos, empregos, bolsas e programas, prepara as publicações e grava-as em robo/ensaio/ para revisão.

Uso:  python robo/robo.py              ensaio: não mexe no blogue
      python robo/robo.py --blogger    envia para o Blogger, no modo indicado em config.json (rascunho ou publicar)
      python robo/robo.py --actualizar só mexe no que já está no blogue, sem criar nada
As chaves são lidas das variáveis de ambiente YOUTUBE_API_KEY, GEMINI_API_KEY e BLOGGER_CREDENCIAIS (nunca do código).
Só usa a biblioteca padrão do Python.
"""
import datetime as dt
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
import time
import urllib.error
import urllib.parse
from html import escape
from pathlib import Path

from blogger import Blogger, Erro, enviar, sincronizar, ligar_percursos
from comum import MUNDO, duracao, encurtar, intercalar, ligacao_segura, limpar, minutos_iso, momento, obter_json
from detalhes import completar, provar
from empregos import ler_himalayas, ler_jobicy
from guias import ler_guias
from programas import ler_erasmus, ler_oficiais, linha_oficial

PASTA = Path(__file__).resolve().parent
AREAS = {"Informática e programação", "Competências digitais", "Línguas", "Negócios e finanças",
         "Design e multimédia", "Preparação para o emprego", "Ofícios e técnica", "Beleza e moda", "Culinária", "Agricultura",
         "Saúde e cuidados", "Escola e estudos"}
# O portal terá anúncios: só entram fontes cujos termos foram lidos e o permitem
ANUNCIOS_ACEITES = {"permitidos", "com condições"}
# Limites do Blogger segundo fontes não oficiais
MAX_ETIQUETAS, MAX_LETRAS = 20, 200


# ---------- Fontes ----------

def ler_microsoft(cfg, agora):
    dados = obter_json("https://learn.microsoft.com/api/catalog/", {"locale": "pt-br", "type": "learningPaths"})
    return escolher_microsoft(dados["learningPaths"], cfg)


def escolher_microsoft(percursos, cfg):
    fora = re.compile(cfg["excluir_titulo"], re.I)
    negocios = re.compile(cfg["titulo_negocios"], re.I)
    saida = []
    for p in percursos:
        papeis, titulo = set(p.get("roles", [])), limpar(p.get("title"))
        if not str(p.get("locale", "")).startswith("pt") or "beginner" not in p.get("levels", []):
            continue
        if not papeis & set(cfg["publicos"]) or fora.search(titulo):
            continue
        if (p.get("popularity") or 0) < cfg["popularidade_minima"] or not ligacao_segura(p.get("url"), "learn.microsoft.com"):
            continue
        if papeis & {"developer", "data-analyst", "data-engineer", "ai-engineer"} or re.search(cfg["titulo_informatica"], titulo, re.I):
            area = "Informática e programação"
        elif negocios.search(titulo):
            area = "Negócios e finanças"
        else:
            area = "Competências digitais"
        saida.append(dict(id="ms:" + p["uid"], fonte="Microsoft Learn", titulo=titulo, url=p["url"], area=area,
                          nivel="Iniciante", minutos=p.get("duration_in_minutes"), resumo=encurtar(limpar(p.get("summary"))),
                          lingua="Português (Brasil)", ordem=-(p.get("popularity") or 0), confirmado=True))
    return ordenar_series(saida)


def serie(titulo):
    """("introdução ao c#", 2) para um título que diga "Parte 2"; (título, 0) nos restantes."""
    m = re.search(r"(?:\(([^()]*?),\s*)?\bparte (\d+)", titulo, re.I)
    if not m:
        return titulo.lower(), 0
    nome = (m[1] or titulo[:m.start()]).lower()
    return re.sub(r"\bde\b|\W+$", " ", nome).split(), int(m[2])


def ordenar_series(cursos):
    """Mais populares primeiro, mas com as partes de cada série seguidas e pela ordem certa."""
    chaves = {c["id"]: (str(serie(c["titulo"])[0]), serie(c["titulo"])[1]) for c in cursos}
    melhor = {}
    for c in cursos:
        nome = chaves[c["id"]][0]
        melhor[nome] = min(melhor.get(nome, 0), c["ordem"])
    return sorted(cursos, key=lambda c: (melhor[chaves[c["id"]][0]], *chaves[c["id"]]))


def ler_nau(cfg, agora):
    # Os termos da NAU exigem autorização escrita da FCT. Sem ela, esta fonte não corre.
    if not cfg.get("autorizacao_fct"):
        raise RuntimeError("falta a autorização escrita da FCT")
    cursos, pagina = [], 1
    while True:
        d = obter_json("https://lms.nau.edu.pt/api/courses/v1/courses/", {"page_size": 100, "page": pagina})
        cursos += d["results"]
        if pagina >= d["pagination"]["num_pages"]:
            break
        pagina += 1
        time.sleep(1)
    return escolher_nau(cursos, cfg, agora)


def escolher_nau(cursos, cfg, agora):
    fora, saida, nomes = re.compile(cfg["excluir_titulo"], re.I), [], set()
    for c in cursos:
        titulo = limpar(c["name"])
        fins = [momento(c[k]) for k in ("enrollment_end", "end") if c.get(k)]
        inicios = [momento(c[k]) for k in ("enrollment_start", "start") if c.get(k)]
        if c.get("hidden") or c.get("invitation_only") or any(f <= agora for f in fins) or any(i > agora for i in inicios):
            continue
        if c["org"] in cfg["excluir_entidades"] or fora.search(titulo) or titulo.lower() in nomes:
            continue
        area = next((a for a, padrao in cfg["areas"].items() if re.search(padrao, titulo, re.I)), None)
        if not area:
            continue
        nomes.add(titulo.lower())
        # A descrição não é usada: em vários cursos contém texto de teste.
        saida.append(dict(id="nau:" + c["course_id"], fonte="NAU", titulo=titulo, area=area, nivel=None, minutos=None,
                          url="https://lms.nau.edu.pt/courses/" + urllib.parse.quote(c["course_id"], safe=":+") + "/about",
                          resumo="", lingua=None, prazo=min(fins).date().isoformat() if fins else None, confirmado=True))
    return saida


def ler_youtube(cfg, agora):
    chave = os.environ.get("YOUTUBE_API_KEY")
    saida, avisos, invalidos = [], [], []
    for lista in cfg["listas"]:
        try:
            info = confirmar_lista(lista["id"], chave) if chave else previa_lista(lista["id"])
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            avisos.append(f"YouTube: {lista['titulo']}: {e}")
            if isinstance(e, Indisponivel):
                invalidos.append("yt:" + lista["id"])
            continue
        # "ate": só as primeiras aulas, quando o canal juntou ao curso vídeos soltos
        fora, ate = 0, lista.get("ate")
        if ate and info.get("lista") and len(info["lista"]) > ate:
            fora = len(info["lista"]) - ate
            info["lista"] = info["lista"][:ate]
            info.update(aulas=ate, minutos=sum(x[2] for x in info["lista"]) // 60)
        saida.append(dict(id="yt:" + lista["id"], fonte="YouTube", canal=info["canal"],
                          titulo=info.get("titulo") or lista["titulo"],  # como o dono o escreveu no YouTube
                                                   url="https://www.youtube.com/playlist?list=" + lista["id"], area=lista["area"],
                          nivel=lista["nivel"], minutos=info["minutos"], aulas=info["aulas"], resumo=lista["resumo"],
                          lingua=lista["lingua"], incorporar=lista["id"], primeira=info.get("primeira"), lista_aulas=info.get("lista"), fora_da_lista=fora, confirmado=bool(chave)))
    if not chave:
        avisos.append("YouTube: sem YOUTUBE_API_KEY. Só confirmei que as listas existem; falta confirmar se todas as aulas são públicas e incorporáveis.")
    if not saida and not invalidos:
        raise RuntimeError("; ".join(avisos))
    return saida, avisos, invalidos


class Indisponivel(ValueError):
    """O YouTube respondeu e a lista já não serve. Diferente de uma falha de rede."""


def previa_lista(lista):
    d = obter_json("https://www.youtube.com/oembed", {"format": "json", "url": "https://www.youtube.com/playlist?list=" + lista})
    return dict(titulo=limpar(d.get("title")), canal=limpar(d["author_name"]), aulas=None, minutos=None)


def confirmar_lista(lista, chave, pedir=obter_json):
    """Usa a API oficial. Recusa listas privadas ou em que mais de 10% das aulas não se podem ver no portal."""
    api, cab = "https://www.googleapis.com/youtube/v3/", {"X-Goog-Api-Key": chave}
    itens = pedir(api + "playlists", {"part": "snippet,status", "id": lista}, cab).get("items", [])
    if not itens or itens[0]["status"]["privacyStatus"] != "public":
        raise Indisponivel("a lista não existe ou não é pública")
    videos, pagina = [], None
    while True:
        par = {"part": "contentDetails", "playlistId": lista, "maxResults": 50}
        if pagina:
            par["pageToken"] = pagina
        d = pedir(api + "playlistItems", par, cab)
        videos += [v["contentDetails"]["videoId"] for v in d.get("items", [])]
        pagina = d.get("nextPageToken")
        if not pagina:
            break
    bons, segundos, visiveis = 0, 0, {}
    for i in range(0, len(videos), 50):
        d = pedir(api + "videos", {"part": "snippet,status,contentDetails", "id": ",".join(videos[i:i + 50])}, cab)
        for v in d.get("items", []):
            if v["status"].get("embeddable") and v["status"].get("privacyStatus") == "public":
                bons += 1
                tempo = minutos_iso(v["contentDetails"].get("duration"))
                visiveis[v["id"]] = [v["id"], limpar(v.get("snippet", {}).get("title")) or "Aula", tempo]
                segundos += tempo
    if not videos or bons < 0.9 * len(videos):
        raise Indisponivel(f"só {bons} de {len(videos)} aulas são públicas e incorporáveis")
    return dict(titulo=limpar(itens[0]["snippet"].get("title")), canal=limpar(itens[0]["snippet"]["channelTitle"]), aulas=bons, minutos=segundos // 60,
                primeira=next(v for v in videos if v in visiveis),
                lista=[visiveis[v] for v in dict.fromkeys(videos) if v in visiveis])


FONTES = {"guias": ler_guias, "youtube": ler_youtube, "himalayas": ler_himalayas, "jobicy": ler_jobicy, "oficiais": ler_oficiais, "erasmus": ler_erasmus,
          "microsoft": ler_microsoft, "nau": ler_nau}


# ---------- Publicações ----------

def data_pt(iso):
    a, m, d = iso.split("-")
    return f"{int(d)}/{m}/{a}"


def etiquetas(c):
    if c.get("tipo") == "guia":
        return ["Guias"]
    if c.get("tipo") == "vaga":
        return [c["categoria"], *("País: " + p for p in c["paises"]), *(["Nível: " + c["nivel"]] if c["nivel"] else []),
                "Modalidade: Remoto", "Prazo: " + c["prazo"], *(["Experiência: Não pedida"] if (c.get("detalhes") or {}).get("sem_experiencia") else [])]
    if c.get("tipo") == "programa":
        return [c["categoria"], *("País: " + p for p in c["paises"]), *(["Nível: " + c["nivel"]] if c["nivel"] else []),
                *(["Abertura: " + c["abre"]] if c["abre"] else []), *(["Prazo: " + c["prazo"]] if c["prazo"] else [])]
    e = ["Cursos", "Área: " + c["area"], "Modalidade: Online",
         "Prazo: " + (c.get("prazo") or "Contínuo")]
    if c.get("nivel"):
        e.insert(2, "Nível: " + c["nivel"])
    if c.get("canal") and "," not in c["canal"]:
        # Para o cartão dizer de quem é o curso, com o nome tal como está no YouTube. A vírgula separaria etiquetas no Blogger
        e.append("Canal: " + c["canal"])
    p = c.get("percurso")
    if p:
        # Para a página dos cursos seguir a ordem do percurso
        passo = next(n for n, s in enumerate(p["passos"], 1) if s["id"] == c["id"])
        e.append(f"Percurso: {p['nome']} {passo} de {len(p['passos'])}")
    # Um nome de canal muito comprido não pode impedir a publicação: continua na página do curso
    if sum(map(len, e)) > MAX_LETRAS:
        e = [x for x in e if not x.startswith("Canal: ")]
    return e


def lista(titulo, itens, nivel="h2"):
    return f"<{nivel}>{titulo}</{nivel}><ul>" + "".join(f"<li>{escape(x)}</li>" for x in itens) + "</ul>" if itens else ""


def aptidao(c, requisitos=()):
    """O que a pessoa tem de confirmar antes de ir à fonte."""
    d = c.get("detalhes") or {}
    requisitos = d.get("requisitos") or list(requisitos)
    if not requisitos:
        return ""
    return ("<h2>Veja se está apto</h2><p>Confirme cada ponto antes de se candidatar. Se falhar um requisito obrigatório, o mais provável é a candidatura não avançar.</p>"
            + lista("Requisitos obrigatórios", requisitos, "h3") + lista("Ajuda, mas não é obrigatório", d.get("valoriza"), "h3")
            + lista("Condições a ter em conta", d.get("condicoes"), "h3"))


def resto(c):
    d = c.get("detalhes") or {}
    return (lista("O que vai fazer", d.get("tarefas")) + lista("O que oferece", d.get("oferece"))
            + lista("Documentos a preparar", d.get("documentos")) + lista("Como é a seleção", d.get("selecao")))


def corpo_vaga(c):
    d = c.get("detalhes") or {}
    onde = "a partir de qualquer país" if c["paises"] == [MUNDO] else "aberto a candidatos de: " + ", ".join(c["paises"])
    linhas = [("Empresa", c["empresa"]), ("Função", c["cargo"]), ("Aberta a", ", ".join(c["paises"])), ("Nível", c["nivel"]),
              ("Experiência", "O anúncio não a pede" if d.get("sem_experiencia") else None), ("Contrato", c["contrato"]), ("Pagamento", d.get("pagamento") or c["salario"] or "O anúncio não indica"),
              ("Publicada a", data_pt(c["publicado"].date().isoformat())), ("O anúncio expira a", data_pt(c["prazo"]))]
    ficha = "".join(f"<dt>{k}</dt><dd>{escape(v)}</dd>" for k, v in linhas if v)
    url, fonte = escape(c["url"]), escape(c["fonte"])
    resumo = d.get("resumo") or f"A empresa {c['empresa']} procura {c['cargo']}."
    return ("<div>" + f"<p>{escape(resumo)} É trabalho remoto, {escape(onde)}.</p>"
            f"<dl class='ficha' data-expira='1'>{ficha}<dt>Estado</dt><dd><span data-estado='1'>Aberto</span></dd>"
            f"<dt>Fonte</dt><dd><a href='{url}'>{fonte}</a></dd></dl>{aptidao(c)}{resto(c)}"
            f"<p><a class='oficial' href='{url}'>Ver a vaga e candidatar-se em {fonte}</a></p>"
            "<div class='aviso'><p>" + ("Resumo em português feito pelo portal, com ajuda de inteligência artificial, a partir do anúncio. Se houver diferenças, vale o original. " if d else "")
            + "A vaga pode fechar antes da data indicada, e o anúncio original pode estar noutra língua. "
            "Nunca pague para se candidatar nem envie dados bancários antes de ter um contrato.</p></div></div>")


def corpo_programa(c):
    d = c.get("detalhes") or {}
    linhas = [("Oferecido por", c["fonte"]), ("Aberta a", ", ".join(c["paises"])), ("Nível", c["nivel"]), *c["ficha"].items(),
              ("Abre a", c["abre"] and data_pt(c["abre"])), ("Prazo", data_pt(c["prazo"]) if c["prazo"] else "Ver na página oficial")]
    ficha = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in linhas if v)
    if c["prazo"]:
        ficha += "<dt>Estado</dt><dd><span data-estado='1'>Ver prazo</span></dd>"
    credito = f"<p><small><a href='{escape(c['credito'][1])}'>{escape(c['credito'][0])}</a>.</small></p>" if c["credito"] else ""
    oficial = linha_oficial(c["oficial"]) if c.get("oficial") else ""
    return (f"<div>{oficial}<p>{escape(d.get('resumo') or c['resumo'])}</p><dl class='ficha'>{ficha}</dl>{aptidao(c, c['requisitos'])}{resto(c)}"
            f"<p><a class='oficial' href='{escape(c['url'])}'>Ver condições e candidatar-se na página oficial</a></p>{credito}"
            "<div class='aviso'><p>" + ("Resumo feito pelo portal, com ajuda de inteligência artificial, a partir da página oficial. Se houver diferenças, vale a página oficial. " if d else "")
            + "O portal apenas divulga este programa e não recebe candidaturas. As datas e condições podem mudar. "
            "Desconfie de quem pedir dinheiro para garantir uma vaga.</p></div></div>")


def percurso(c):
    """O caminho de cursos, por ordem, com o passo desta página em destaque."""
    p = c.get("percurso")
    if not p:
        return ""
    aqui = next(n for n, s in enumerate(p["passos"]) if s["id"] == c["id"])
    linhas = []
    for n, s in enumerate(p["passos"]):
        atual, ultimo = n == aqui, n == len(p["passos"]) - 1
        estado = "Está neste curso" if atual else "Em breve no portal" if not s["url"] else "A seguir" if n == aqui + 1 else ""
        bola = ("background:#FFC83D;border:3px solid #FFC83D" if atual else "background:#fff;border:3px solid #FFC83D" if s["url"] else "background:#fff;border:3px dashed #C9CFD1")
        dentro = (f"<strong style='display:block;line-height:1.35{';text-decoration:underline;text-underline-offset:3px' if s['url'] and not atual else ''}'>{escape(s['titulo'])}</strong><span style='display:block;line-height:1.5'>{escape(s['nota'])}</span>"
                  + (f"<small style='margin-right:10px'>Oferecido por <strong>{escape(s['canal'])}</strong></small>" if s.get("canal") else "")
                  + (f"<small style='display:inline-block;margin-top:4px;padding:2px 12px;border-radius:99px;font-weight:700;color:#0B2B33;background:{'#FFC83D' if atual else '#fff'}'>{estado}</small>" if estado else ""))
        if s["url"] and not atual:
            dentro = f"<a href='{escape(s['url'])}' style='display:block;color:inherit;text-decoration:none'>{dentro}</a>"
        linha = "" if ultimo else "<span style='position:absolute;left:18px;top:40px;bottom:0;width:4px;background:#FFC83D'></span>"
        linhas.append(f"<li style='position:relative;margin:0;padding:0 0 {0 if ultimo else 18}px 60px;min-height:40px'{' aria-current=' + chr(39) + 'step' + chr(39) if atual else ''}>{linha}"
                      f"<span style='position:absolute;left:0;top:0;width:40px;height:40px;box-sizing:border-box;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:800;color:#0B2B33;{bola}'>{n + 1}</span>{dentro}</li>")
    # Fica antes do leitor: quem chega a meio do percurso tem de o saber antes de começar a ver
    if aqui == 0:
        aviso = "Está no primeiro curso. Pode começar já."
    else:
        inicio = next((s for s in p["passos"][:aqui] if s["url"]), None)
        aviso = f"<strong>Atenção: este é o passo {aqui + 1} de {len(p['passos'])}.</strong> Se está a começar, "
        aviso += (f"veja primeiro <a href='{escape(inicio['url'])}' style='color:inherit;font-weight:700'>{escape(inicio['titulo'])}</a>." if inicio
                  else "espere pelos passos anteriores, que saem em breve.")
    return (f"<div id='percurso' style='flex:1 1 280px;min-width:0;box-sizing:border-box;padding:clamp(18px,3vw,28px);border-radius:24px;background:#FFF4D6;color:#0B2B33'>"
            f"<h2 style='margin:0 0 .3em'>Percurso: {escape(p['nome'])}</h2><p style='margin:0 0 1.2em'>{aviso}</p>"
            "<ol style='list-style:none;margin:0;padding:0'>" + "".join(linhas) + "</ol></div>")


# Ao tocar numa aula: volta ao leitor e deixa essa aula marcada na lista
TOCAR = ("var a=event.target.closest('a[target=aulas]');if(a){this.querySelectorAll('a[target=aulas]').forEach(function(x){x.style.background=''});"
         "a.style.background='#FFE9AE';this.scrollIntoView()}")


def relogio(segundos):
    h, resto = divmod(segundos, 3600)
    return (f"{h}:{resto // 60:02}" if h else str(resto // 60)) + f":{resto % 60:02}"


def aulas(c):
    """Todas as aulas, em grupos de 10 que abrem e fecham. Cada ligação abre no leitor da página (target), sem código no tema.

    O YouTube exige miniaturas de 120x70 ou mais e o leitor à vista quando começa: por isso a página volta a ele quando se toca numa aula.
    """
    todas = c.get("lista_aulas")
    if not todas:
        return ""
    linhas = [f"<li style='margin:0'><a href='https://www.youtube.com/embed/{escape(v)}?list={escape(c['incorporar'])}&amp;autoplay=1' target='aulas' "
              "style='display:flex;gap:16px;align-items:center;padding:10px;border-radius:16px;color:inherit;text-decoration:none'>"
              f"<img src='https://i.ytimg.com/vi/{escape(v)}/mqdefault.jpg' alt='' width='128' height='72' loading='lazy' style='width:128px;height:72px;margin:0;flex:none;border-radius:10px;object-fit:cover'/>"
              f"<span style='min-width:0;line-height:1.35;overflow-wrap:anywhere'><strong>{n}.</strong> {escape(titulo)}<small style='display:block;margin-top:4px'>{relogio(s)}</small></span></a></li>"
              for n, (v, titulo, s) in enumerate(todas, 1)]
    grupos = [list(range(i, min(i + 10, len(todas)))) for i in range(0, len(todas), 10)]
    if len(grupos) > 1 and len(grupos[-1]) < 4:
        ultimo = grupos.pop()
        grupos[-1] += ultimo
    h = [f"<h2>Todas as aulas ({len(todas)})</h2><p>Toque numa aula para a ver aqui mesmo. Os vídeos são do YouTube.</p>"]
    for n, g in enumerate(grupos):
        lista_ = f"<ol start='{g[0] + 1}' style='list-style:none;margin:0;padding:0 6px 6px'>" + "".join(linhas[i] for i in g) + "</ol>"
        if len(grupos) == 1:
            h.append(lista_)
            continue
        h.append(f"<details{' open=' + chr(39) + 'open' + chr(39) if n == 0 else ''} style='margin:0 0 12px;padding:0;border:2px solid #E3E8E9;border-radius:20px;overflow:hidden'>"
                 f"<summary style='padding:16px 20px;cursor:pointer;font-weight:700'>Aulas {g[0] + 1} a {g[-1] + 1} <small style='font-weight:400'>({relogio(sum(todas[i][2] for i in g))})</small></summary>{lista_}</details>")
    if c.get("fora_da_lista"):
        h.append(f"<p>Mostramos as primeiras {len(todas)} aulas, que formam o curso. O canal tem mais {c['fora_da_lista']} vídeos sobre o tema na mesma lista do YouTube.</p>")
    return "".join(h)


def corpo(c):
    if c.get("tipo") == "guia":
        return f"<div>{c['html']}</div>"
    if c.get("tipo") == "programa":
        return corpo_programa(c)
    if c.get("tipo") == "vaga":
        return corpo_vaga(c)
    linhas = [("Área", c["area"]), ("Nível", c.get("nivel")), ("Duração", duracao(c.get("minutos"))),
              ("Aulas", c.get("aulas")), ("Língua", c.get("lingua")), ("Oferecido por", f"{c['canal']}, no {c['fonte']}" if c.get("canal") else c["fonte"])]
    # O que se deve saber antes de começar: percurso e ficha lado a lado, acima do leitor. Em ecrãs estreitos, um por baixo do outro.
    dt_, dd = "<dt style='margin:0;padding:9px 0;border:0;font-weight:700'>", "<dd style='margin:0;padding:9px 0;border:0;overflow-wrap:anywhere'>"
    ficha = "".join(f"{dt_}{k}</dt>{dd}{escape(str(v))}</dd>" for k, v in linhas if v)
    ficha += f"{dt_}Estado</dt>{dd}<span data-estado='1'>Aberto</span></dd>"
    dono = (f"<strong>Os vídeos não são nossos.</strong> Pertencem ao canal {escape(c['canal'])}, no YouTube, onde estão publicados. O portal só os organiza e mostra aqui."
            if c["fonte"] == "YouTube" and c.get("canal") else "O portal apenas divulga este curso.")
    h = [f"<p>{escape(c['resumo'])}</p>" if c.get("resumo") else "",
         "<div style='display:flex;flex-wrap:wrap;gap:20px;margin:1.4em 0 1.8em'>", percurso(c),
         "<div style='flex:1 1 280px;min-width:0;box-sizing:border-box;padding:clamp(18px,3vw,28px);border-radius:24px;border:2px solid #E3E8E9'><h2 style='margin:0 0 .3em'>Sobre o curso</h2>"
         f"<dl class='ficha' style='display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:18px;margin:0;border:0'>{ficha}</dl>"
         "<p style='margin:1em 0 0;padding-top:1em;border-top:1px solid #E3E8E9;font-size:.92em;line-height:1.5'>" + dono + " As condições e os certificados "
         "são definidos por quem o oferece. Confirme-os na página oficial.</p></div></div>"]
    if c.get("incorporar"):
        # Com a primeira aula no endereço, o Blogger usa a imagem dela no cartão. Só com a lista, mostra uma imagem cinzenta.
        video = c.get("primeira") or "videoseries"
        h.append(f"<div style='scroll-margin-top:100px' onclick=\"{TOCAR}\"><iframe name='aulas' title='Aulas em vídeo' style='width:100%;aspect-ratio:16/9;height:auto;min-height:200px;border:0' loading='lazy' "
                 "allow='autoplay; encrypted-media; fullscreen; picture-in-picture' referrerpolicy='strict-origin-when-cross-origin' allowfullscreen='allowfullscreen' "
                 f"src='https://www.youtube.com/embed/{escape(video)}?list={escape(c['incorporar'])}'></iframe>" + aulas(c) + "</div>")
    h.append(f"<p><a class='oficial' href='{escape(c['url'])}'>Abrir o curso {'no YouTube' if c['fonte'] == 'YouTube' else 'em ' + escape(c['fonte'])}</a></p>")
    return "<div>" + "".join(h) + "</div>"


def problemas(c):
    e, p = etiquetas(c), []
    if not c["titulo"]:
        p.append("sem título")
    if not c.get("tipo") and c["area"] not in AREAS:
        p.append("área desconhecida")
    if len(e) > MAX_ETIQUETAS or sum(map(len, e)) > MAX_LETRAS or any("," in x for x in e):
        p.append("etiquetas fora dos limites do Blogger")
    return p


def recolher(cfg, tratados, agora, fontes=FONTES, tudo=None, invalidos=None):
    """Novidades por fonte e relatório. Em tudo e invalidos, se dados, junta o que já foi tratado e o que deixou de existir."""
    grupos, relatorio, vistos = {}, [], set(tratados)
    # Cada fonte é um site diferente: podem ser lidas ao mesmo tempo
    prontas = [n for n in fontes if cfg["fontes"][n]["ativa"] and cfg["fontes"][n].get("anuncios") in ANUNCIOS_ACEITES]
    with ThreadPoolExecutor(max_workers=4) as grupo:
        pedidos = {n: grupo.submit(fontes[n], cfg["fontes"][n], agora) for n in prontas}
    for nome in fontes:
        c = cfg["fontes"][nome]
        if not c["ativa"]:
            relatorio.append(f"{nome}: desligada ({c['motivo']})")
            continue
        if c.get("anuncios") not in ANUNCIOS_ACEITES:
            relatorio.append(f"{nome}: BLOQUEADA (anúncios no portal: {c.get('anuncios', 'por confirmar')})")
            continue
        try:
            r = pedidos[nome].result()
        except Exception as e:  # uma fonte com erro não pára as outras
            relatorio.append(f"{nome}: ERRO: {type(e).__name__}: {e}")
            continue
        cursos, avisos, maus = (*r, [], [])[:3] if isinstance(r, tuple) else (r, [], [])
        relatorio += avisos
        if invalidos is not None:
            invalidos += maus
        novos = []
        for x in cursos:
            p = problemas(x)
            if p:
                relatorio.append(f"{nome}: recusado: {x['titulo']}: {', '.join(p)}")
                continue
            if tudo is not None:
                tudo[x["id"]] = x
            if x["id"] not in vistos:
                vistos.add(x["id"])
                novos.append(x)
        grupos[nome] = novos
        relatorio.append(f"{nome}: {len(novos)} por publicar")
    return grupos, relatorio


def linha(c):
    detalhe = c.get("area") or ", ".join([c["categoria"], *c["paises"]])
    return f"{c['titulo']} | {detalhe} | {c['fonte']}{'' if c['confirmado'] else ' | POR CONFIRMAR'}{' | RASCUNHO' if c.get('rascunho') else ''}{' | rever: ' + ', '.join(c['rever']) if c.get('rever') else ''}"


def preparar(c):
    return dict(title=c["titulo"], labels=etiquetas(c), body=corpo(c), id=c["id"], fonte=c["fonte"], rascunho=bool(c.get("rascunho")), confirmado=c["confirmado"])


def main(argumentos=()):
    sys.stdout.reconfigure(encoding="utf-8")
    if set(argumentos) - {"--blogger", "--actualizar"}:
        sys.exit("Uso: python robo/robo.py [--blogger | --actualizar]")
    so_actualizar = "--actualizar" in argumentos
    publicar = so_actualizar or "--blogger" in argumentos
    cfg = json.loads((PASTA / "config.json").read_text(encoding="utf-8"))
    if so_actualizar:
        cfg.update(maximo_por_dia=0, maximo_rascunhos=0)
    ficheiro = PASTA / "registo.json"
    registo = json.loads(ficheiro.read_text(encoding="utf-8")) if ficheiro.exists() else {}
    agora = dt.datetime.now(dt.timezone.utc)
    tudo_lido, invalidos = {}, []
    grupos, relatorio = recolher(cfg, registo, agora, FONTES, tudo_lido, invalidos)
    escritos = json.loads((PASTA / "resumos.json").read_text(encoding="utf-8"))
    if publicar:
        for n in [n for n in grupos if not cfg["fontes"][n].get("publicar", True)]:
            relatorio.append(f"{n}: não vai para o blogue ({cfg['fontes'][n]['publicar_motivo']})")
            del grupos[n]
    relatorio += completar(grupos, tudo_lido, escritos, cfg["detalhes"], None if so_actualizar else os.environ.get("GEMINI_API_KEY"), enviar)
    yt = cfg["fontes"]["youtube"]
    percursos, titulos = yt.get("percursos", []), {x["id"]: tudo_lido.get("yt:" + x["id"], x)["titulo"] for x in yt["listas"]}
    ligar_percursos(percursos, tudo_lido, titulos, invalidos=invalidos)
    fila = [c for g in grupos.values() for c in g]
    dia = intercalar([[c for c in g if not c.get("rascunho")] for g in grupos.values()], cfg["maximo_por_dia"])
    dia += intercalar([[c for c in g if c.get("rascunho")] for g in grupos.values()], cfg["maximo_rascunhos"])
    pasta = PASTA / "ensaio"
    pasta.mkdir(exist_ok=True)
    (pasta / "publicacoes.json").write_text(json.dumps([preparar(c) for c in dia], ensure_ascii=False, indent=1), encoding="utf-8")
    # Tudo o que foi recolhido, só para a pré-visualização
    tudo = intercalar(list(grupos.values()), len(fila))
    (pasta / "previa.json").write_text(json.dumps([preparar(c) for c in tudo], ensure_ascii=False, indent=1), encoding="utf-8")
    erros = False
    if publicar:
        b = cfg["blogger"]
        # Alterna automáticos e rascunhos, para um limite do Blogger não deixar sempre os mesmos de fora
        alternados = intercalar([[c for c in dia if not c.get("rascunho")], [c for c in dia if c.get("rascunho")]], len(dia))
        # Por ordem de prioridade: os escolhidos para hoje, o resto da fila e o que já está no blogue
        ordem = list(dict.fromkeys([c["id"] for c in alternados + tudo] + [i for i in tudo_lido if i in registo]))
        try:
            blog = Blogger(b["id"], os.environ.get("BLOGGER_CREDENCIAIS", ""))
            blog.confirmar(b["dominio"])
            linhas, erros = sincronizar(blog, [tudo_lido[i] for i in ordem], registo,
                                        {**b, "percursos": percursos, "titulos": titulos, "maximo_por_dia": cfg["maximo_por_dia"], "maximo_rascunhos": cfg["maximo_rascunhos"]}, agora, preparar, invalidos)
        except Erro as e:
            linhas, erros = [f"ERRO do Blogger: {e}"], True
        finally:
            ficheiro.write_text(json.dumps(registo, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        texto = [f"RECOLHA de {agora:%Y-%m-%d %H:%M} UTC, modo: {b['modo']}", "", *linhas, "", "Fontes:", *relatorio, "", f"Escolhidos para hoje, {len(dia)} de {len(fila)}:"]
    else:
        texto = [f"ENSAIO de {agora:%Y-%m-%d %H:%M} UTC. Nada foi publicado.", "", *relatorio, "", f"Prepararia hoje {len(dia)} de {len(fila)}:"]
    texto += [f"  {i}. {linha(c)}" for i, c in enumerate(dia, 1)]
    escolhidos = {c["id"] for c in dia}
    if not publicar:
        texto += ["", *provar(tudo_lido, cfg["detalhes"], os.environ.get("GEMINI_API_KEY"), enviar)]
    texto += ["", "Ficariam em fila:"] + [f"  - {linha(c)}" for c in fila if c["id"] not in escolhidos]
    (pasta / "relatorio.txt").write_text("\n".join(texto) + "\n", encoding="utf-8")
    print("\n".join(texto))
    return 1 if erros or not fila and any("ERRO" in r for r in relatorio) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
