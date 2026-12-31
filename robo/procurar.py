"""Procura no YouTube listas que possam ser cursos completos em português. Não mexe no blogue.

Escreve robo/ensaio/candidatos.json, com o que é preciso para uma pessoa escolher. Os dados do YouTube não se podem guardar
mais de 30 dias: o ficheiro vai para um ramo à parte (candidatos), que se apaga depois da escolha.
Gasta uma pesquisa por linha de PESQUISAS (o limite é 100 por dia) e cerca de 2 a 4 unidades por candidato (limite: 10 000 por dia).
"""
import datetime as dt
import json
import os
import sys
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from comum import limpar, minutos_iso, obter_json

PASTA = Path(__file__).resolve().parent
API = "https://www.googleapis.com/youtube/v3/"
PESQUISAS = """curso completo contabilidade básica
curso contabilidade moçambique
curso contabilidade angola
curso educação financeira completo
curso empreendedorismo completo
curso gestão de pequenos negócios
curso marketing digital completo gratuito
curso vendas e atendimento ao cliente
curso gestão de projetos completo
curso recursos humanos completo
curso logística completo
curso secretariado auxiliar administrativo completo
curso elaborar currículo e entrevista de emprego
curso oratória e comunicação completo
curso redação e português completo
curso gramática portuguesa completo
curso francês para iniciantes completo
curso espanhol para iniciantes completo
curso inglês intermediário completo português
curso inglês para o trabalho
curso alemão para iniciantes português
curso mandarim para iniciantes português
curso libras língua gestual completo
curso eletricista instalações elétricas completo
curso eletricidade básica completo
curso eletrónica básica completo
curso energia solar fotovoltaica completo
curso refrigeração e ar condicionado completo
curso mecânica de automóveis completo
curso mecânica de motos completo
curso canalizador encanador completo
curso construção civil pedreiro completo
curso soldadura solda completo
curso carpintaria marcenaria completo
curso corte e costura iniciantes completo
curso modelagem de roupa completo
curso cabeleireiro completo
curso manicure completo
curso maquilhagem maquiagem profissional completo
curso barbeiro completo
curso confeitaria bolos completo
curso panificação pão completo
curso culinária básica completo
curso agricultura horta completo
curso criação de galinhas avicultura completo
curso primeiros socorros completo
curso cuidador de idosos completo
curso matemática básica completo
curso matemática ensino médio completo
curso física completo
curso química completo
curso biologia completo
curso estatística básica completo
curso metodologia científica TCC completo
curso word completo iniciantes
curso powerpoint completo
curso informática básica completo iniciantes
curso excel avançado completo
curso power bi completo
curso google sheets planilhas completo
curso manutenção de computadores completo
curso redes de computadores completo
curso linux completo iniciantes
curso segurança da informação cibersegurança completo
curso javascript completo
curso php completo
curso git e github completo
curso inteligência artificial para iniciantes completo
curso análise de dados python completo
curso wordpress criar site completo
curso edição de vídeo capcut completo
curso edição de vídeo premiere davinci completo
curso illustrator completo
curso figma ui ux completo
curso autocad completo
curso fotografia completo
curso sketchup completo
curso violão iniciantes completo""".splitlines()


def lotes(x, n=50):
    return [x[i:i + n] for i in range(0, len(x), n)]


def procurar(chave, ja, pesquisas=PESQUISAS, pedir=obter_json, agora=None):
    """Devolve (candidatos, avisos)."""
    agora = agora or dt.datetime.now(dt.timezone.utc)
    cab, avisos, origem = {"X-Goog-Api-Key": chave}, [], {}

    def pesquisar(q):
        try:
            return pedir(API + "search", {"part": "snippet", "type": "playlist", "q": q, "relevanceLanguage": "pt", "maxResults": 25}, cab).get("items", [])
        except (urllib.error.URLError, TimeoutError) as e:
            return e
    with ThreadPoolExecutor(4) as grupo:
        for q, r in zip(pesquisas, grupo.map(pesquisar, pesquisas)):
            if isinstance(r, Exception):
                avisos.append(f"pesquisa falhou: {q}: {r}")
                continue
            for i in r:
                ident = i["id"].get("playlistId")
                if ident and ident not in ja:
                    origem.setdefault(ident, q)
    listas = []
    for lote in lotes(list(origem)):
        for p in pedir(API + "playlists", {"part": "snippet,status,contentDetails", "id": ",".join(lote), "maxResults": 50}, cab).get("items", []):
            if p["status"]["privacyStatus"] == "public" and 6 <= p["contentDetails"]["itemCount"] <= 200:
                listas.append(p)
    canais = {}
    for lote in lotes(sorted({p["snippet"]["channelId"] for p in listas})):
        for c in pedir(API + "channels", {"part": "statistics", "id": ",".join(lote), "maxResults": 50}, cab).get("items", []):
            canais[c["id"]] = int(c["statistics"].get("subscriberCount", 0))
    # Por pesquisa, as listas dos 8 canais com mais seguidores
    por_pesquisa = {}
    for p in sorted(listas, key=lambda p: -canais.get(p["snippet"]["channelId"], 0)):
        por_pesquisa.setdefault(origem[p["id"]], []).append(p)
    escolhidas = [p for v in por_pesquisa.values() for p in v[:8]]

    def examinar(p):
        try:
            videos, pagina = [], None
            while True:
                d = pedir(API + "playlistItems", {"part": "contentDetails", "playlistId": p["id"], "maxResults": 50, **({"pageToken": pagina} if pagina else {})}, cab)
                videos += [v["contentDetails"]["videoId"] for v in d.get("items", [])]
                pagina = d.get("nextPageToken")
                if not pagina:
                    break
            bons = {}
            for lote in lotes(videos):
                for v in pedir(API + "videos", {"part": "snippet,status,contentDetails,statistics", "id": ",".join(lote)}, cab).get("items", []):
                    if v["status"].get("embeddable") and v["status"].get("privacyStatus") == "public":
                        bons[v["id"]] = v
        except (urllib.error.URLError, TimeoutError, KeyError) as e:
            return f"{limpar(p['snippet']['title'])}: {type(e).__name__}"
        ordem = [bons[v] for v in dict.fromkeys(videos) if v in bons]
        if not ordem or len(ordem) < 0.9 * len(videos):
            return None
        titulos = [limpar(v["snippet"]["title"]) for v in ordem]
        vistas = sorted(int(v.get("statistics", {}).get("viewCount", 0)) for v in ordem)
        linguas = [v["snippet"].get("defaultAudioLanguage", "?")[:2] for v in ordem]
        return dict(id=p["id"], pesquisa=origem[p["id"]], titulo=limpar(p["snippet"]["title"]), canal=limpar(p["snippet"]["channelTitle"]),
                    seguidores=canais.get(p["snippet"]["channelId"], 0), aulas=len(ordem), fora=len(videos) - len(ordem),
                    minutos=sum(minutos_iso(v["contentDetails"].get("duration")) for v in ordem) // 60, vistas=vistas[len(vistas) // 2],
                    ano=max(v["snippet"]["publishedAt"] for v in ordem)[:4], lingua=max(set(linguas), key=linguas.count),
                    criancas=any(v["status"].get("madeForKids") for v in ordem), aulas_titulos=titulos if len(titulos) <= 9 else titulos[:6] + ["…"] + titulos[-3:])
    saida = []
    with ThreadPoolExecutor(6) as grupo:
        for r in grupo.map(examinar, escolhidas):
            if isinstance(r, str):
                avisos.append("não consegui examinar: " + r)
            elif r and r["lingua"] in ("pt", "?") and r["minutos"] >= 45 and not r["criancas"]:
                saida.append(r)
    return saida, avisos


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    chave = os.environ.get("YOUTUBE_API_KEY")
    if not chave:
        sys.exit("Falta a YOUTUBE_API_KEY")
    cfg = json.loads((PASTA / "config.json").read_text(encoding="utf-8"))
    candidatos, avisos = procurar(chave, {x["id"] for x in cfg["fontes"]["youtube"]["listas"]})
    (PASTA / "ensaio").mkdir(exist_ok=True)
    (PASTA / "ensaio/candidatos.json").write_text(json.dumps(candidatos, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(candidatos)} candidatos de {len(PESQUISAS)} pesquisas")
    print("\n".join(avisos[:40]))
    return 0 if candidatos else 1


if __name__ == "__main__":
    sys.exit(main())
