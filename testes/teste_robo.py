"""Testes do robô, sem internet. Correr: python testes/teste_robo.py"""
import datetime as dt, json, sys, unittest, xml.etree.ElementTree as E
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
import empregos
import programas
import robo

CFG = json.loads((RAIZ / "robo/config.json").read_text(encoding="utf-8"))
AGORA = dt.datetime(2026, 12, 31, 12, tzinfo=dt.timezone.utc)


def ms(**k):
    return {**dict(uid="a", title="Introdução à programação", locale="pt-br", levels=["beginner"], roles=["student", "developer"],
                   popularity=.9, url="https://learn.microsoft.com/pt-br/x/?WT.mc_id=api_CatalogApi", summary="<p>Olá &amp; bem-vindo</p>", duration_in_minutes=95), **k}


def nau(**k):
    return {**dict(course_id="course-v1:X+Y+Z", name="Princípios de programação", org="portugaldigital", hidden=False, invitation_only=False,
                   enrollment_start=None, start="2025-01-01T00:00:00Z", enrollment_end="2027-12-10T00:00:00Z", end="2027-12-20T00:00:00Z"), **k}


def api(privacidade="public", total=60, maus=0):
    def pedir(url, par, cab):
        if url.endswith("playlists"):
            return {"items": [{"status": {"privacyStatus": privacidade}, "snippet": {"channelTitle": "Canal"}}]}
        if url.endswith("playlistItems"):
            i = int(par.get("pageToken", 0))
            d = {"items": [{"contentDetails": {"videoId": str(n)}} for n in range(i, min(i + 50, total))]}
            return {**d, "nextPageToken": str(i + 50)} if i + 50 < total else d
        return {"items": [{"id": v, "status": {"embeddable": int(v) >= maus, "privacyStatus": "public"}, "contentDetails": {"duration": "PT10M30S"}} for v in par["id"].split(",")]}
    return pedir


def hima(**k):
    s = int(AGORA.timestamp())
    return {**dict(title="Data Analyst", companyName="Acme", guid="https://himalayas.app/companies/acme/jobs/x", seniority=["Entry-level"], employmentType="Full Time",
                   applicationLink="https://himalayas.app/companies/acme/jobs/x?utm_source=api", locationRestrictions=[], pubDate=s - 86400, expiryDate=s + 86400 * 40,
                   minSalary=1500, maxSalary=2000, currency="USD", salaryPeriod="monthly"), **k}


def jobi(**k):
    return {**dict(id=7, url="https://jobicy.com/jobs/7-x", jobTitle="Support", companyName="Beta", jobGeo="Argentina,  Brazil", jobLevel="Any", jobType=["Full-Time"],
                   pubDate="2026-12-30T00:00:00+00:00", expiryDate="2027-01-30T23:59:59+00:00"), **k}


class Testes(unittest.TestCase):
    def test_microsoft(self):
        c = CFG["fontes"]["microsoft"]
        r = robo.escolher_microsoft([ms()], c)[0]
        self.assertEqual((r["resumo"], r["area"]), ("Olá & bem-vindo", "Informática e programação"))
        self.assertIn("WT.mc_id", r["url"])
        for mau in (ms(locale="en-us"), ms(levels=["advanced"]), ms(roles=["administrator"]), ms(popularity=.1), ms(title="AZ-104: redes"),
                    ms(url="http://learn.microsoft.com/x"), ms(url="https://exemplo.com/x")):
            self.assertEqual(robo.escolher_microsoft([mau], c), [])
        x = ms(); del x["popularity"]
        self.assertEqual(robo.escolher_microsoft([x], c), [])

    def test_series_por_ordem(self):
        t = ["GitHub parte 2 de 2", "Avulso", "Curso de Python: Parte 1 – a", "GitHub parte 1 de 2", "Escreva (Introdução ao C#, Parte 1)", "Curso Python: Parte 2 – b", "Crie (Introdução ao C#, Parte 2)"]
        r = robo.ordenar_series([dict(id=str(i), titulo=x, ordem=i - 10) for i, x in enumerate(t)])
        self.assertEqual([t.index(c["titulo"]) for c in r], [3, 0, 1, 2, 5, 4, 6])

    def test_html_e_informatica(self):
        r = robo.escolher_microsoft([ms(title="Criar páginas da Web com HTML e CSS", roles=["student", "maker"])], CFG["fontes"]["microsoft"])
        self.assertEqual(r[0]["area"], "Informática e programação")

    def test_nau(self):
        c = CFG["fontes"]["nau"]
        self.assertEqual(robo.escolher_nau([nau()], c, AGORA)[0]["prazo"], "2027-12-10")
        for mau in (nau(enrollment_end="2024-01-01T00:00:00Z"), nau(start="2030-01-01T00:00:00Z"), nau(hidden=True), nau(invitation_only=True), nau(org="PSP"), nau(name="Z_Deprecated programação")):
            self.assertEqual(robo.escolher_nau([mau], c, AGORA), [])
        self.assertEqual(len(robo.escolher_nau([nau(), nau(course_id="outro")], c, AGORA)), 1)

    def test_nau_bloqueada_sem_autorizacao(self):
        self.assertFalse(CFG["fontes"]["nau"]["ativa"])
        with self.assertRaises(RuntimeError):
            robo.ler_nau({**CFG["fontes"]["nau"], "ativa": True}, AGORA)

    def test_youtube(self):
        r = robo.confirmar_lista("x", "k", api())
        self.assertEqual((r["aulas"], r["minutos"]), (60, 630))
        self.assertEqual(r["primeira"], "0")
        r = robo.confirmar_lista("x", "k", api(maus=6))
        self.assertEqual((r["aulas"], r["primeira"]), (54, "6"))
        for mau in (api("private"), api(maus=7), api(total=0)):
            with self.assertRaises(ValueError):
                robo.confirmar_lista("x", "k", mau)

    def test_corpo_seguro_e_etiquetas(self):
        c = dict(titulo="T", area="Línguas", fonte="YouTube", url="https://a.b/?x=1&y='", resumo="<script>x</script>", incorporar="PL1", nivel="Iniciante", minutos=61)
        x = E.fromstring(robo.corpo(c))
        self.assertIsNone(x.find(".//script"))
        self.assertEqual(x.find(".//a").get("href"), c["url"])
        self.assertEqual(robo.etiquetas(c), ["Cursos", "Área: Línguas", "Nível: Iniciante", "Modalidade: Online", "Prazo: Contínuo"])
        self.assertIn("/embed/videoseries?list=PL1", robo.corpo(c))
        self.assertIn("/embed/abc?list=PL1", robo.corpo({**c, "primeira": "abc"}))
        self.assertIn("Abrir o curso no YouTube<", robo.corpo(c))
        self.assertEqual(robo.problemas(c), [])
        self.assertTrue(robo.problemas({**c, "area": "Outra"}))

    def test_recolha(self):
        def boa(c, a): return [dict(id=i, titulo=i, area="Línguas", fonte="F", url="u") for i in ("1", "2", "2")]
        def ma(c, a): raise OSError("caiu")
        cfg = {"fontes": {"a": {"ativa": True, "anuncios": "permitidos"}, "b": {"ativa": True, "anuncios": "permitidos"}, "c": {"ativa": False, "motivo": "m"}}}
        g, r = robo.recolher(cfg, ["1"], AGORA, {"b": ma, "a": boa, "c": ma})
        self.assertEqual([x["id"] for x in g["a"]], ["2"])
        self.assertTrue(any("caiu" in x for x in r))

    def test_fonte_que_proibe_anuncios_nunca_corre(self):
        def nunca(c, a): self.fail("a fonte foi lida")
        for valor in ({"anuncios": "proibidos"}, {"anuncios": "por confirmar"}, {}):
            g, r = robo.recolher({"fontes": {"x": {"ativa": True, **valor}}}, [], AGORA, {"x": nunca})
            self.assertEqual(g, {})
            self.assertIn("BLOQUEADA", r[0])
        for nome in ("microsoft", "nau"):
            self.assertFalse(CFG["fontes"][nome]["ativa"])
            self.assertEqual(CFG["fontes"][nome]["anuncios"], "proibidos")

    def test_himalayas(self):
        c, dia = CFG["fontes"]["himalayas"], 86400
        ler = lambda *v: empregos.escolher_himalayas(v, c, AGORA)
        r = ler(hima())[0]
        self.assertEqual((r["url"], r["paises"], r["salario"], r["rascunho"]), (hima()["applicationLink"], ["Todo o mundo"], "1 500 a 2 000 USD por mês", False))
        self.assertEqual(ler(hima(locationRestrictions=["Brazil", "Angola", "Chile"]))[0]["paises"], ["Angola", "Brasil"])
        e = ler(hima(employmentType="Intern"))[0]
        self.assertEqual((e["categoria"], e["rascunho"]), ("Estágios", True))
        for mau in (hima(locationRestrictions=["United States"]), hima(seniority=["Entry-level", "Executive"]), hima(seniority=[]), hima(title="High-Ticket Closer"),
                    hima(title="Head of Sales"), hima(title="Suporte (German speaker)"), hima(title="Vendas (Remote | LATAM Only)"), hima(title="Opener (m/w/d)"), hima(companyName="MICRO1"), hima(applicationLink="https://burla.com/x"), hima(expiryDate=hima()["pubDate"]),
                    hima(pubDate=hima()["pubDate"] - 90 * dia), hima(expiryDate=None)):
            self.assertEqual(ler(mau), [], mau)
        self.assertEqual(len(ler(*[hima(title=f"Cargo {n}", guid=f"https://himalayas.app/companies/acme/jobs/{n}") for n in range(5)])), 2)

    def test_titulos_e_prioridade(self):
        self.assertEqual([empregos.arrumar(x) for x in ("Analista | Noturno (14299)", "Estágio em Garantia - #3958", "Grupo X 💙", "Apoio ( French & English)", "Programador C#")],
                         ["Analista | Noturno", "Estágio em Garantia", "Grupo X", "Apoio (French & English)", "Programador C#"])
        v = [hima(title=f"Cargo {n}", companyName=f"E{n}", guid=f"https://himalayas.app/companies/e/jobs/{n}", locationRestrictions=[p]) for n, p in enumerate(["Brazil", "Brazil", "Mozambique"])]
        r = empregos.escolher_himalayas(v, CFG["fontes"]["himalayas"], AGORA)
        self.assertEqual([x["paises"][0] for x in r], ["Moçambique", "Brasil", "Brasil"])

    def test_jobicy(self):
        ler = lambda **k: empregos.escolher_jobicy([jobi(**k)], CFG["fontes"]["jobicy"], AGORA)
        self.assertEqual(ler()[0]["paises"], ["Brasil"])
        self.assertEqual(ler(jobGeo="Anywhere")[0]["paises"], ["Todo o mundo"])
        for mau in (dict(jobGeo="USA"), dict(jobGeo="EMEA"), dict(jobLevel="Director"), dict(expiryDate=None), dict(url="http://jobicy.com/x")):
            self.assertEqual(ler(**mau), [], mau)

    def test_publicacao_de_vaga(self):
        v = empregos.escolher_himalayas([hima(title="A <b>&amp; B")], CFG["fontes"]["himalayas"], AGORA)[0]
        x = E.fromstring(robo.corpo(v))
        self.assertEqual({a.get("href") for a in x.iter("a")}, {v["url"]})
        self.assertIn("Himalayas", "".join(x.itertext()))
        self.assertNotIn("JobPosting", robo.corpo(v))
        self.assertEqual(robo.etiquetas(v), ["Emprego", "País: Todo o mundo", "Nível: Início de carreira", "Modalidade: Remoto", "Prazo: 2027-02-09"])
        self.assertEqual(robo.problemas(v), [])

    def test_erasmus(self):
        def item(titulo, url, ano):
            return (f"<item><title>{titulo}</title><atom:id>https://x/node/{ano}</atom:id><link>{url}</link><category domain='Years for EMJMD'>{ano}</category>"
                    "<category domain='Studies'>Physics (PHY)</category><category domain='Studies'>QUANTIC</category><category domain='ECTS Duration'>24 months / 120 ECTS</category>"
                    "<category domain='EMJMD Universities'>A</category><category domain='EMJMD Universities'>B</category></item>")
        xml = ("<rss xmlns:atom='http://www.w3.org/2005/Atom'><channel>" + item("Erasmus Mundus Joint Master Degree in Q &amp; A", "https://q.eu/", 2026) + item("Velho", "https://v.eu/", 2020)
               + item("Sem https", "http://s.eu/", 2026) + "</channel></rss>")
        r = programas.escolher_erasmus(xml, CFG["fontes"]["erasmus"], AGORA)
        self.assertEqual([(x["titulo"], x["id"], x["rascunho"], x["prazo"]) for x in r], [("Mestrado Erasmus Mundus: Q & A", "em:2026", True, None)])
        self.assertEqual((r[0]["ficha"]["Áreas de estudo"], r[0]["ficha"]["Duração"]), ("física", "24 meses"))
        x = E.fromstring(robo.corpo(r[0]))
        self.assertIn("CC BY 4.0", "".join(x.itertext()))
        self.assertFalse([e for e in robo.etiquetas(r[0]) if e.startswith("Prazo")])

    def test_oficiais(self):
        base = dict(CFG["fontes"]["oficiais"]["programas"][0])
        def ler(html, **k):
            return programas.escolher_oficiais([html], {"programas": [{**base, "prova": ["May 1"], "abre": "2027-01-10", "prazo": "2027-02-20", **k}]}, AGORA)
        r, avisos = ler("<p>Ma<b>y</b> 1</p>")
        self.assertEqual((r[0]["abre"], r[0]["prazo"], r[0]["rascunho"], avisos), ("2027-01-10", "2027-02-20", True, []))
        self.assertEqual(robo.etiquetas(r[0])[-2:], ["Abertura: 2027-01-10", "Prazo: 2027-02-20"])
        self.assertIsNone(ler("May 1", abre="2026-12-01")[0][0]["abre"])
        for html, k, texto in (("<script>May 1</script>June 2", {}, "MUDOU"), (OSError("x"), {}, "não abriu"), ("May 1", dict(prazo="2026-12-30"), "encerrada"),
                               ("May 1", dict(url="https://burla.com/"), "recusada"), ("May 1", dict(ler_datas=True), "não consegui ler")):
            r, avisos = ler(html, **k)
            self.assertEqual(r, [])
            self.assertIn(texto, avisos[0])
        pagina = "May 1 Data de início <b>04 fev 2027</b> / 10:00 Data de fim 08 jun 2027 / 15:00"
        self.assertEqual([(x["abre"], x["prazo"]) for x in ler(pagina, ler_datas=True)[0]], [("2027-02-04", "2027-06-08")])

    def test_programas_da_configuracao_sao_validos(self):
        for p in CFG["fontes"]["oficiais"]["programas"]:
            c = programas.programa(id=p["id"], fonte=p["entidade"], abre="2027-01-01", prazo="2027-02-01", nivel=p.get("nivel"),
                                   **{k: p[k] for k in ("titulo", "url", "categoria", "paises", "resumo", "ficha", "requisitos", "rever")})
            self.assertEqual(robo.problemas(c), [], p["id"])
            E.fromstring(robo.corpo(c))
            self.assertTrue(p["prova"] and p["rever"])

    def test_intercalar_e_duracao(self):
        self.assertEqual(robo.intercalar([[1, 2, 3], [9], []], 3), [1, 9, 2])
        self.assertEqual([robo.duracao(m) for m in (None, 45, 60, 95)], ["", "45 minutos", "1 h", "1 h 35 min"])
        self.assertEqual(robo.minutos_iso("P1DT1H1M1S"), 90061)


if __name__ == "__main__":
    unittest.main()
