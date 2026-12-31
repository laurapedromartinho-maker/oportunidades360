"""Guias escritos por nós, na pasta guias/. A primeira linha de cada ficheiro é o título, em <h1>. O resto é o texto.

{{modelos:nome,nome}} põe os botões para baixar os modelos de Word da pasta modelos/.
O número no início do ficheiro é só a ordem de publicação: não o mude depois de publicar, porque faz parte da identificação."""
import hashlib
import re
from html import escape, unescape
from pathlib import Path

PASTA = Path(__file__).resolve().parent
MODELOS = PASTA.parent / "modelos"
DESCARGA = "https://github.com/laurapedromartinho-maker/oportunidades360/raw/main/modelos/"
NOMES = {"curriculo-primeiro-emprego": "Currículo para o primeiro emprego", "curriculo-com-experiencia": "Currículo com experiência",
         "carta-de-motivacao-bolsa": "Carta de motivação para bolsa", "carta-de-apresentacao-emprego": "Carta de apresentação para emprego",
         "pedido-de-recomendacao": "Pedido de carta de recomendação", "lista-de-documentos": "Lista de documentos para estudar fora"}
LINGUAS = {"pt": "Em português", "en": "Em inglês"}


def botoes(nomes):
    h = "<div style='background:#EAF6F8;border-radius:24px;padding:22px 26px;margin:1.6em 0'><h2 style='margin:0 0 .5em'>Baixe e preencha</h2>"
    for n in nomes.split(","):
        ligacoes = "".join(f"<a href='{DESCARGA}{n}-{k}.docx' style='display:inline-block;padding:9px 18px;margin:6px 8px 0 0;border-radius:99px;background:#07272F;color:#fff;font-weight:700;text-decoration:none'>{v}</a>"
                           for k, v in LINGUAS.items() if (MODELOS / f"{n}-{k}.docx").exists())
        if not ligacoes:
            raise ValueError(f"não existe o modelo {n}")
        h += f"<p style='margin:0 0 1em'><strong>{escape(NOMES[n])}</strong><br/>{ligacoes}</p>"
    return h + "<p style='margin:0;font-size:.92em'>Ficheiros Word. Abrem também no Google Docs, no telemóvel ou no computador.</p></div>"


def ler_guias(cfg, agora):
    saida = []
    for f in sorted((PASTA / "guias").glob("*.html")):
        titulo, texto = re.fullmatch(r"\s*<h1>(.*?)</h1>\s*(.*?)\s*", f.read_text(encoding="utf-8"), re.S).groups()
        texto = re.sub(r"\{\{modelos:([\w,-]+)\}\}", lambda m: botoes(m[1]), texto)
        saida.append(dict(id="guia:" + f.stem, tipo="guia", categoria="Guias", paises=[], fonte="Oportunidades em 360°", titulo=unescape(titulo), html=texto,
                          prazo=None, confirmado=True, rascunho=False, datas=[hashlib.sha256((titulo + texto).encode()).hexdigest()[:12]]))
    return saida
