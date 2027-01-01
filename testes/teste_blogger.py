"""Testes da ligação ao Blogger, com um Blogger simulado. Sem internet. Correr: python testes/teste_blogger.py"""
import contextlib, datetime as dt, http.server, io, json, os, sys, tempfile, threading, unittest, urllib.parse, urllib.request
from pathlib import Path
from unittest import mock
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "robo"))
import autorizar
import blogger
import robo

AGORA = dt.datetime(2026, 12, 31, 12, tzinfo=dt.timezone.utc)
CRED = json.dumps(dict(client_id="c", client_secret="SEGREDO", refresh_token="PERMANENTE"))
CFG = dict(modo="publicar", renovar_ate_dias=25, maximo_por_dia=10, maximo_rascunhos=10, maximo_actualizacoes=10)


class Simulado:
    """Guarda publicações e responde como a API. falhar: {método: código ou função}"""
    def __init__(self):
        self.posts, self.pedidos, self.falhar, self.n = {}, [], {}, 0
        self.posts["dono"] = dict(id="dono", title="Texto do dono", content="<p>meu</p>", labels=["Guias"], status="LIVE")

    def __call__(self, metodo, url, dados=None, cab=None, repetir=True):
        u = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(u.query)
        if u.hostname == "oauth2.googleapis.com":
            return {"access_token": "t"}
        assert cab["Authorization"] == "Bearer t"
        partes = u.path.split("/")[5:]
        self.pedidos.append((metodo, "/".join(partes)))
        erro = self.falhar.get(metodo)
        if erro and metodo != "GET":
            raise blogger.Erro(f"HTTP {erro}", erro)
        if metodo == "GET" and not partes:
            return {"url": "http://x.blogspot.com/"}
        if metodo == "GET":
            assert q["status"] == ["LIVE", "DRAFT", "SCHEDULED"] and q["fetchBodies"] == ["true"]
            itens, i = list(self.posts.values()), int(q.get("pageToken", ["0"])[0])
            return {"items": itens[i:i + 2], **({"nextPageToken": str(i + 2)} if i + 2 < len(itens) else {})}
        corpo = json.loads(dados) if dados else {}
        if metodo == "POST" and partes == ["posts"]:
            self.n += 1
            assert not repetir
            self.posts[str(self.n)] = {**corpo, "url": f"http://x.blogspot.com/{self.n}.html", "id": str(self.n), "status": "DRAFT" if q["isDraft"] == ["true"] else "LIVE"}
            return self.posts[str(self.n)]
        if metodo == "PATCH":
            self.posts[partes[1]].update(corpo)
        elif metodo == "DELETE":
            assert q["useTrash"] == ["true"]
            del self.posts[partes[1]]
        elif partes[-1] == "revert":
            self.posts[partes[1]]["status"] = "DRAFT"
        return {}


def curso(n=1, **k):
    return {**dict(id=f"yt:{n}", titulo=f"Curso {n}", area="Línguas", fonte="YouTube", url="https://a.b/", canal="C", aulas=10, minutos=60, confirmado=True), **k}


def vaga(n=1, prazo="2027-01-20", **k):
    return {**dict(id=f"jobicy:{n}", tipo="vaga", fonte="Jobicy", titulo=f"Vaga {n}", cargo="C", empresa="E", url="https://jobicy.com/1", paises=["Brasil"], nivel=None,
                   contrato=None, salario=None, publicado=AGORA, prazo=prazo, categoria="Emprego", rascunho=False, confirmado=True), **k}


class Testes(unittest.TestCase):
    def setUp(self):
        self.s, self.reg = Simulado(), {}

    def correr(self, itens, dias=0, invalidos=(), **cfg):
        b = blogger.Blogger("1", CRED, self.s)
        return blogger.sincronizar(b, itens, self.reg, {**CFG, **cfg}, AGORA + dt.timedelta(days=dias), robo.preparar, invalidos, pausa=lambda s: None)

    def estados(self):
        return {p["title"]: p["status"] for p in self.s.posts.values() if p["id"] != "dono"}

    def test_percursos(self):
        cfg = dict(percursos=[dict(nome="Inglês & mais", frase="Do zero.", passos=[dict(id=str(n), nota=f"Nota {n}", canal=f"Canal {n}") for n in (1, 2, 3)])], titulos={"1": "Um", "2": "Dois", "3": "Três"})
        self.correr([curso(1), curso(2), curso(4)], **cfg)
        self.assertIn("primeiro curso", self.s.posts["1"]["content"])
        self.assertIn("este é o passo 2 de 3", self.s.posts["2"]["content"])
        self.assertNotIn("x.blogspot.com/2.html", self.s.posts["1"]["content"])  # ainda não estava publicado
        self.assertNotIn("Percurso", self.s.posts["3"]["content"])  # o curso 4 não tem percurso
        # na recolha seguinte ganham as ligações, e depois não se mexe mais
        self.correr([curso(1), curso(2), curso(4)], dias=1, **cfg)
        texto = self.s.posts["1"]["content"]
        self.assertIn("https://x.blogspot.com/2.html", texto)
        self.assertIn("A seguir", texto)
        segundo = self.s.posts["2"]["content"]
        self.assertIn("veja primeiro <a href='https://x.blogspot.com/1.html'", segundo)
        self.assertIn("Em breve no portal", texto)
        self.assertIn("Oferecido por <strong>Canal 3</strong>", texto)  # também nos que ainda não saíram
        self.assertNotIn("x.blogspot.com/1.html", texto)
        self.assertEqual(self.correr([curso(1), curso(2), curso(4)], dias=1, **cfg)[0], ["nada a fazer"])
        # um curso que deixou de existir sai do percurso
        self.correr([curso(1)], dias=2, invalidos=["yt:2"], **cfg)
        self.assertNotIn("Dois", self.s.posts["1"]["content"])

    def test_publica_e_nunca_repete(self):
        itens = [curso(), vaga(), vaga(2, rascunho=True)]
        self.correr(itens)
        self.assertEqual(self.estados(), {"Curso 1": "LIVE", "Vaga 1": "LIVE", "Vaga 2": "DRAFT"})
        linhas, erros = self.correr(itens)
        self.assertEqual((linhas, erros, len(self.s.posts)), (["nada a fazer"], False, 4))

    def test_actualizacoes_com_limite_por_dia(self):
        antes, depois = [[curso(n, aulas=a) for n in range(1, 6)] for a in (10, 11)]
        self.correr(antes)
        conta = lambda: sum(m == "PATCH" for m, _ in self.s.pedidos)
        linhas, erros = self.correr(depois, dias=1, maximo_actualizacoes=2)
        self.assertEqual((conta(), erros), (2, False))
        self.assertIn("3 actualizações ficam para outro dia (máximo 2 por dia)", linhas)
        self.correr(depois, dias=1, maximo_actualizacoes=2)  # a segunda recolha do dia não passa do limite
        self.assertEqual(conta(), 2)
        for dia in (2, 3):
            self.correr(depois, dias=dia, maximo_actualizacoes=2)
        self.assertEqual(conta(), 5)
        self.assertEqual(set(self.estados().values()), {"LIVE"})

    def test_ritmo_combinado_com_o_google(self):
        c = json.loads((RAIZ / "robo/config.json").read_text(encoding="utf-8"))
        self.assertEqual(c["blogger"]["modo"], "rascunho")
        self.assertLessEqual(c["maximo_por_dia"] + c["maximo_rascunhos"], 2)
        self.assertLessEqual(c["blogger"]["maximo_actualizacoes"], 5)

    def test_modo_rascunho_nao_publica_nada(self):
        self.correr([curso(), vaga()], modo="rascunho")
        self.assertEqual(set(self.estados().values()), {"DRAFT"})
        with self.assertRaises(blogger.Erro):
            self.correr([], modo="outro")

    def test_registo_perdido_recupera_do_blogue(self):
        self.correr([curso(), vaga()])
        self.reg = {}
        self.correr([curso(), vaga()])
        self.assertEqual(len(self.s.posts), 3)
        self.assertEqual(self.reg["jobicy:1"]["prazo"], "2027-01-20")

    def test_apagado_pelo_dono_nao_volta(self):
        self.correr([curso(), vaga()])
        del self.s.posts["1"], self.s.posts["2"]
        self.correr([curso(), vaga()])
        self.assertEqual(self.estados(), {})
        self.assertFalse(self.correr([], dias=60)[1])

    def test_por_confirmar_nao_sai(self):
        self.correr([curso(confirmado=False)])
        self.assertEqual(self.estados(), {})

    def test_limite_diario_entre_recolhas(self):
        itens = [vaga(n) for n in range(6)] + [vaga(n, rascunho=True) for n in range(10, 16)]
        for _ in range(2):
            self.correr(itens, maximo_por_dia=3, maximo_rascunhos=2)
        self.assertEqual(sorted(self.estados().values()), ["DRAFT"] * 2 + ["LIVE"] * 3)
        self.correr(itens, dias=1, maximo_por_dia=3, maximo_rascunhos=2)
        self.assertEqual(len(self.estados()), 10)

    def test_vaga_expirada_vai_para_o_lixo_e_o_resto_fica(self):
        bolsa = dict(id="of:x", tipo="programa", titulo="Bolsa", fonte="F", url="https://a.b", categoria="Bolsas de Estudo", nivel=None, paises=["Brasil"], resumo="r", ficha={},
                     requisitos=[], credito=None, abre=None, prazo="2027-01-05", rascunho=True, confirmado=True)
        self.correr([vaga(1, "2026-12-31"), vaga(2), bolsa])
        self.assertEqual(len(self.estados()), 3)
        self.correr([], dias=1)
        self.assertEqual(set(self.estados()), {"Vaga 2", "Bolsa"})
        self.correr([vaga(1, "2026-12-31")], dias=60)
        self.assertEqual(set(self.estados()), {"Bolsa"})
        self.assertEqual(self.s.posts["dono"]["content"], "<p>meu</p>")

    def test_prazo_descoberto_actualiza_o_mestrado(self):
        m = dict(id="em:1", tipo="programa", titulo="Mestrado", fonte="F", url="https://a.b", categoria="Bolsas de Estudo", nivel="Mestrado", paises=["Brasil"], resumo="r", ficha={},
                 requisitos=[], credito=None, abre=None, prazo=None, rascunho=True, confirmado=True)
        self.correr([m])
        self.s.posts["1"]["status"] = "LIVE"
        com = {**m, "prazo": "2027-02-28", "datas": [None, "2027-02-28", False]}
        self.correr([com])
        self.assertIn("Prazo: 2027-02-28", self.s.posts["1"]["labels"])
        self.assertIn("28/02/2027", self.s.posts["1"]["content"])
        self.assertEqual(self.s.posts["1"]["status"], "LIVE")
        # Sem mudança não mexe; se a página falhar, o prazo publicado fica
        self.assertEqual(self.correr([com])[0], ["nada a fazer"])
        self.assertEqual(self.correr([m])[0], ["nada a fazer"])
        self.assertIn("Prazo: 2027-02-28", self.s.posts["1"]["labels"])

    def test_titulo_em_portugues_chega_ao_mestrado_publicado(self):
        m = dict(id="em:1", tipo="programa", titulo="Mestrado: Joint MSc", fonte="F", url="https://a.b", categoria="Bolsas de Estudo", nivel="Mestrado", paises=["Brasil"], resumo="r", ficha={},
                 requisitos=[], credito=None, abre=None, prazo="2027-02-28", datas=[None, "2027-02-28", False], rascunho=True, confirmado=True)
        self.correr([m])
        com = {**m, "titulo": "Mestrado em Engenharia", "oficial": "Joint MSc"}
        self.correr([com])
        self.assertEqual(self.s.posts["1"]["title"], "Mestrado em Engenharia")
        self.assertIn("Nome oficial: «Joint MSc»", self.s.posts["1"]["content"])
        self.assertEqual(self.correr([com])[0], ["nada a fazer"])

    def test_requisitos_novos_actualizam_a_vaga(self):
        self.correr([vaga()])
        com = vaga(detalhes=dict(resumo="Resumo nosso.", requisitos=["Inglês fluente."]))
        self.correr([com])
        self.assertIn("Inglês fluente.", self.s.posts["1"]["content"])
        self.assertIn('data-robo="jobicy:1"', self.s.posts["1"]["content"])
        self.assertEqual(self.correr([com])[0], ["nada a fazer"])
        self.assertEqual(self.correr([vaga()])[0], ["nada a fazer"])  # sem resumo desta vez: fica o que está
        self.assertEqual(self.correr([{**vaga(detalhes=dict(resumo="Outro.", requisitos=["x"])), "por_confirmar": True}])[0], ["nada a fazer"])

    def test_falha_ao_retirar_tenta_de_novo(self):
        self.correr([vaga(1, "2026-12-31")])
        self.s.falhar = {"DELETE": 500}
        self.assertTrue(self.correr([], dias=1)[1])
        self.s.falhar = {}
        self.correr([], dias=1)
        self.assertEqual(self.estados(), {})

    def test_cursos_renovados_ou_retirados(self):
        self.correr([curso(), curso(2), curso(3)])
        antes = len(self.s.pedidos)
        self.correr([curso(aulas=12), curso(3)], dias=1, invalidos=["yt:2"])
        self.assertIn(">12</dd>", self.s.posts["1"]["content"])
        self.assertIn('data-robo="yt:1"', self.s.posts["1"]["content"])
        self.assertIn("Canal: C", self.s.posts["1"]["labels"])
        self.assertEqual(self.estados(), {"Curso 1": "LIVE", "Curso 2": "DRAFT", "Curso 3": "LIVE"})
        self.assertEqual([m for m, _ in self.s.pedidos[antes:] if m != "GET"], ["PATCH", "POST"])
        # Uma falha passageira do YouTube não retira nada; mais de 25 dias sem confirmar, sim
        self.correr([], dias=10)
        self.assertEqual(self.estados()["Curso 1"], "LIVE")
        self.correr([], dias=27)
        self.assertEqual(self.estados()["Curso 1"], "DRAFT")

    def test_titulo_e_canal_seguem_o_dono(self):
        aulas = [["a", "Aula", 60]]
        self.correr([curso(lista_aulas=aulas)])
        self.s.posts["1"]["labels"] = ["Cursos"]
        self.correr([curso(lista_aulas=aulas, titulo="👶 NÍVEL 0 | GRÁTIS", canal="Matheus ⚡️")], dias=1)
        self.assertEqual(self.s.posts["1"]["title"], "👶 NÍVEL 0 | GRÁTIS")
        self.assertIn("Canal: Matheus ⚡️", self.s.posts["1"]["labels"])

    def test_limite_de_velocidade_espera_e_continua(self):
        pausas = []

        def pausa(s):
            pausas.append(s)
            if s == 120:
                self.s.falhar = {}
        self.s.falhar = {"POST": 429}
        linhas, erros = blogger.sincronizar(blogger.Blogger("1", CRED, self.s), [vaga(n) for n in range(3)], self.reg, CFG, AGORA, robo.preparar, pausa=pausa)
        self.assertEqual((erros, len(self.estados()), len(self.reg)), (False, 3, 3))
        self.assertEqual(pausas, [60, 120, 20, 20, 20])

    def test_limite_que_nao_passa_fica_para_depois(self):
        self.s.falhar = {"POST": 429}
        linhas, erros = self.correr([vaga(n) for n in range(5)])
        self.assertFalse(erros)
        self.assertIn("abrandar", linhas[-1])
        self.assertEqual((sum(m == "POST" for m, _ in self.s.pedidos), self.reg), (4, {}))
        self.s.falhar = {}
        self.correr([vaga(n) for n in range(5)])
        self.assertEqual(len(self.estados()), 5)

    def test_acesso_recusado_para_logo(self):
        self.s.falhar = {"POST": 403}
        self.assertTrue(self.correr([vaga(n) for n in range(5)])[1])
        self.assertEqual(sum(m == "POST" for m, _ in self.s.pedidos), 2)

    def test_uma_recusada_nao_trava_as_outras(self):
        criar = blogger.Blogger.criar

        def recusa(maus):
            def f(b, titulo, *resto):
                if any(m in titulo for m in maus):
                    raise blogger.Erro("HTTP 403: forbidden", 403)
                return criar(b, titulo, *resto)
            return mock.patch.object(blogger.Blogger, "criar", f)
        with recusa(["Curso 1"]):
            linhas, erros = self.correr([curso(n) for n in range(4)])
        self.assertEqual((len(self.estados()), erros), (3, True))
        # depois de algumas, o Blogger deixa de aceitar: pára, sem dar a corrida como falhada
        with recusa(["Curso 1", "Curso 6", "Curso 7"]):
            linhas, erros = self.correr([curso(n) for n in (5, 6, 7, 8)], dias=1)
        self.assertFalse(erros)
        self.assertIn("não aceita mais", linhas[-1])
        self.assertEqual(len(self.estados()), 4)

    def test_blogue_errado_e_credenciais(self):
        b = blogger.Blogger("1", CRED, self.s)
        b.confirmar("x.blogspot.com")
        with self.assertRaises(blogger.Erro):
            b.confirmar("outro.blogspot.com")
        for mau in ("", "{}", "[]", "texto SEGREDO"):
            with self.assertRaises(blogger.Erro) as e:
                blogger.Blogger("1", mau, self.s)
            self.assertNotIn("SEGREDO", str(e.exception))

    def test_http_verdadeiro(self):
        vistos = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                vistos.append(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error":"invalid_grant","error_description":"PERMANENTE"}')

            def do_DELETE(self):
                self.send_response(204)
                self.end_headers()

            def log_message(self, *a): pass
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), H) as srv:
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{srv.server_port}/"
            self.assertEqual(blogger.enviar("DELETE", url), {})
            with self.assertRaises(blogger.Erro) as e:
                blogger.enviar("POST", url, b"x=1", repetir=False)
            self.assertEqual((str(e.exception), e.exception.codigo, len(vistos)), ("HTTP 400: invalid_grant", 400, 1))
            srv.shutdown()

    def test_autorizar(self):
        u = autorizar.endereco("c", "http://127.0.0.1:5", "e", "v" * 60)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
        self.assertEqual((q["scope"], q["code_challenge_method"], q["access_type"]), (["https://www.googleapis.com/auth/blogger"], ["S256"], ["offline"]))
        self.assertEqual(autorizar.ler_resposta("/?state=e&code=abc", "e"), "abc")
        self.assertIsNone(autorizar.ler_resposta("/?state=falso&code=abc", "e"))
        self.assertIsNone(autorizar.ler_resposta("/favicon.ico", "e"))
        with self.assertRaises(blogger.Erro):
            autorizar.ler_resposta("/?state=e&error=access_denied", "e")
        srv = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        porta = srv.server_port
        t = threading.Thread(target=lambda: [urllib.request.urlopen(f"http://127.0.0.1:{porta}{c}").read() for c in ("/favicon.ico", "/?state=e&code=abc")])
        with srv, contextlib.redirect_stderr(io.StringIO()):
            t.start()
            self.assertEqual(autorizar.esperar_codigo(srv, "e"), "abc")
            t.join()

    def test_autorizar_le_o_que_foi_copiado(self):
        copias = iter(["texto qualquer", "123-ab.apps.googleusercontent.com", "123-ab.apps.googleusercontent.com", "GOCSPX-" + "x" * 28])
        ecra = io.StringIO()
        with mock.patch.object(autorizar, "copiado", lambda: next(copias)), mock.patch("builtins.input", return_value=""), \
                mock.patch.object(autorizar, "esperar_codigo", return_value="cod"), mock.patch.object(autorizar.webbrowser, "open"), \
                mock.patch.object(autorizar, "enviar", return_value={"refresh_token": "PERMANENTE"}) as env, \
                mock.patch.object(autorizar.subprocess, "run") as run, contextlib.redirect_stdout(ecra):
            autorizar.main()
        self.assertIn(b"client_secret=GOCSPX-", env.call_args.args[2])
        self.assertEqual(json.loads(run.call_args_list[0].kwargs["input"])["refresh_token"], "PERMANENTE")
        self.assertEqual(run.call_args_list[1].kwargs["input"], b"")
        for s in ("GOCSPX", "PERMANENTE", "123-ab"):
            self.assertNotIn(s, ecra.getvalue())

    def test_programa_completo(self):
        """robo.py --blogger do princípio ao fim, com fontes e Blogger simulados."""
        cfg = json.loads((RAIZ / "robo/config.json").read_text(encoding="utf-8"))
        cfg["blogger"].update(dominio="x.blogspot.com", modo="publicar")
        cfg.update(maximo_por_dia=10, maximo_rascunhos=10)
        fontes = {n: (lambda c, a: []) for n in robo.FONTES}
        prazo = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=9)).date().isoformat()
        fontes.update(jobicy=lambda c, a: [vaga(1, prazo), vaga(2, prazo, categoria="Estágios", rascunho=True), vaga(3, prazo, titulo="Sem requisitos")], himalayas=lambda c, a: [vaga(9, prazo, id="himalayas:9", titulo="Não pode sair")],
                      youtube=lambda c, a: ([curso()], ["aviso"], []))
        original = robo.recolher
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(robo, "PASTA", Path(pasta)), mock.patch.object(blogger.time, "sleep"), \
                mock.patch.object(robo, "recolher", lambda c, r, a, f, *x: original(c, r, a, fontes, *x)), \
                mock.patch.object(robo, "Blogger", lambda i, c: blogger.Blogger(i, c, self.s)), mock.patch.object(robo, "sincronizar", lambda *a: blogger.sincronizar(*a, pausa=lambda s: None)), \
                mock.patch.dict(os.environ, BLOGGER_CREDENCIAIS=CRED, GEMINI_API_KEY=""), mock.patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO())):
            (Path(pasta) / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            resumo = dict(resumo="Uma empresa procura quem atenda clientes em português.", requisitos=["Inglês.", "Português."])
            (Path(pasta) / "resumos.json").write_text(json.dumps({"jobicy:1": resumo, "jobicy:2": resumo}), encoding="utf-8")
            self.assertEqual(robo.main([]), 0)
            self.assertEqual((self.estados(), (Path(pasta) / "registo.json").exists()), ({}, False))
            self.assertEqual(robo.main(["--actualizar"]), 0)
            self.assertEqual(self.estados(), {})  # não cria nada
            for _ in range(2):
                self.assertEqual(robo.main(["--blogger"]), 0)
            self.assertEqual(self.estados(), {"Vaga 1": "LIVE", "Curso 1": "LIVE", "Vaga 2": "DRAFT"})
            self.assertEqual(set(json.loads((Path(pasta) / "registo.json").read_text(encoding="utf-8"))), {"jobicy:1", "jobicy:2", "yt:1"})
            relatorio = (Path(pasta) / "ensaio/relatorio.txt").read_text(encoding="utf-8")
            self.assertIn("jobicy: 1 em espera", relatorio)
            self.assertIn("himalayas: não vai para o blogue", relatorio)
            self.assertNotIn("SEGREDO", relatorio)
            with mock.patch.dict(os.environ, BLOGGER_CREDENCIAIS=""):
                self.assertEqual(robo.main(["--blogger"]), 1)


if __name__ == "__main__":
    unittest.main()
