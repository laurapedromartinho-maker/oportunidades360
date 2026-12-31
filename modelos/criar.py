"""Cria os modelos em Word (.docx) desta pasta. Só usa a biblioteca padrão. Correr: python modelos/criar.py

Regras: uma coluna, sem tabelas, caixas nem imagens (para os programas de seleção conseguirem ler), sem foto, idade
nem estado civil, experiência da mais recente para a mais antiga, línguas pela escala A1 a C2, folha A4."""
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

PASTA = Path(__file__).resolve().parent
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CAB = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
NOTA = {"pt": "Troque o que está entre [ ] pelos seus dados. Retire as linhas que não usar e apague esta nota no fim. Envie em PDF, salvo se pedirem outro formato.",
        "en": "Replace the text in [ ] with your own details. Remove any line you do not use, and delete this note when you finish. Send it as a PDF unless asked otherwise."}

CV_NOVO = {"pt": [
    ("nome", "[Nome e apelido]"), ("contacto", "[Cidade, país]  |  [+258 00 000 0000]  |  [email@exemplo.com]  |  [linkedin.com/in/nome]"),
    ("h", "Perfil"), ("p", "[Estudante ou recém-formado em ...], com bases em [competência 1] e [competência 2]. Procuro [primeiro emprego ou estágio em ...], onde possa contribuir com [o que sabe fazer]."),
    ("h", "Formação"), ("l", "[Curso ou nível], [Escola ou universidade]", "[MM/AAAA] – [MM/AAAA]"), ("s", "[Cidade, país]"),
    ("b", "[Média final, se for boa, ou disciplinas ligadas à vaga]"), ("b", "[Trabalho final ou projeto: o que fez e o resultado]"),
    ("h", "Projetos, voluntariado e atividades"), ("l", "[O seu papel], [Projeto ou organização]", "[MM/AAAA] – [MM/AAAA]"),
    ("b", "[Verbo + o que fez + resultado. Exemplo: Organizei a recolha de livros da escola e juntei 120 livros]"), ("b", "[Outra tarefa ou resultado]"),
    ("l", "[O seu papel], [Trabalho informal, negócio da família ou associação]", "[MM/AAAA] – [presente]"), ("b", "[Exemplo: Atendi clientes e fiz as contas do dia]"),
    ("h", "Cursos e certificados"), ("l", "[Nome do curso], [quem o deu]", "[MM/AAAA]"),
    ("h", "Competências"), ("t", "Informática", "[Word, Excel, internet, outros programas]"), ("t", "Outras", "[Exemplo: atendimento ao público, carta de condução]"),
    ("h", "Línguas"), ("t", "Português", "[língua materna ou nível de A1 a C2]"), ("t", "Inglês", "[nível de A1 a C2]"), ("t", "[Outra língua]", "[nível]"),
], "en": [
    ("nome", "[First name and surname]"), ("contacto", "[City, country]  |  [+258 00 000 0000]  |  [email@example.com]  |  [linkedin.com/in/name]"),
    ("h", "Profile"), ("p", "[Student or recent graduate in ...] with a good grounding in [skill 1] and [skill 2]. Looking for [a first job or internship in ...] where I can contribute [what you can do]."),
    ("h", "Education"), ("l", "[Course or level], [School or university]", "[MM/YYYY] – [MM/YYYY]"), ("s", "[City, country]"),
    ("b", "[Final grade, if it is good, or subjects related to the position]"), ("b", "[Final project: what you did and the result]"),
    ("h", "Projects, volunteering and activities"), ("l", "[Your role], [Project or organisation]", "[MM/YYYY] – [MM/YYYY]"),
    ("b", "[Verb + what you did + result. Example: Organised a school book drive and collected 120 books]"), ("b", "[Another task or result]"),
    ("l", "[Your role], [Informal work, family business or association]", "[MM/YYYY] – [present]"), ("b", "[Example: Served customers and balanced the daily accounts]"),
    ("h", "Courses and certificates"), ("l", "[Course name], [provider]", "[MM/YYYY]"),
    ("h", "Skills"), ("t", "Computer skills", "[Word, Excel, internet, other software]"), ("t", "Other", "[Example: customer service, driving licence]"),
    ("h", "Languages"), ("t", "Portuguese", "[native or level from A1 to C2]"), ("t", "English", "[level from A1 to C2]"), ("t", "[Other language]", "[level]"),
]}

CV_EXP = {"pt": [
    ("nome", "[Nome e apelido]"), ("contacto", "[Cidade, país]  |  [+258 00 000 0000]  |  [email@exemplo.com]  |  [linkedin.com/in/nome]"),
    ("h", "Perfil"), ("p", "[Profissão] com [número] anos de experiência em [área]. [O resultado de que mais se orgulha, com um número]. Procuro [função] em [setor ou tipo de organização]."),
    ("h", "Experiência profissional"),
    ("l", "[Função], [Empresa]", "[MM/AAAA] – [presente]"), ("s", "[Cidade, país]"),
    ("b", "[Verbo + o que fez + resultado com número. Exemplo: Reduzi o tempo de entrega de 5 para 3 dias]"), ("b", "[Responsabilidade mais ligada à vaga]"), ("b", "[Equipa, orçamento ou ferramentas que usou]"),
    ("l", "[Função], [Empresa]", "[MM/AAAA] – [MM/AAAA]"), ("s", "[Cidade, país]"), ("b", "[Resultado principal]"), ("b", "[Responsabilidade principal]"),
    ("h", "Formação"), ("l", "[Curso ou nível], [Escola ou universidade]", "[MM/AAAA] – [MM/AAAA]"), ("s", "[Cidade, país]"),
    ("h", "Cursos e certificados"), ("l", "[Nome do certificado], [quem o deu]", "[MM/AAAA]"),
    ("h", "Competências"), ("t", "Técnicas", "[programas, máquinas ou métodos que domina]"), ("t", "Outras", "[Exemplo: gestão de equipas, carta de condução]"),
    ("h", "Línguas"), ("t", "Português", "[língua materna ou nível de A1 a C2]"), ("t", "Inglês", "[nível de A1 a C2]"),
], "en": [
    ("nome", "[First name and surname]"), ("contacto", "[City, country]  |  [+258 00 000 0000]  |  [email@example.com]  |  [linkedin.com/in/name]"),
    ("h", "Profile"), ("p", "[Profession] with [number] years of experience in [field]. [The result you are most proud of, with a number]. Looking for a position as [role] in [sector or type of organisation]."),
    ("h", "Work experience"),
    ("l", "[Job title], [Company]", "[MM/YYYY] – [present]"), ("s", "[City, country]"),
    ("b", "[Verb + what you did + result with a number. Example: Cut delivery time from 5 to 3 days]"), ("b", "[The responsibility closest to this position]"), ("b", "[Team, budget or tools you worked with]"),
    ("l", "[Job title], [Company]", "[MM/YYYY] – [MM/YYYY]"), ("s", "[City, country]"), ("b", "[Main result]"), ("b", "[Main responsibility]"),
    ("h", "Education"), ("l", "[Course or level], [School or university]", "[MM/YYYY] – [MM/YYYY]"), ("s", "[City, country]"),
    ("h", "Courses and certificates"), ("l", "[Certificate name], [provider]", "[MM/YYYY]"),
    ("h", "Skills"), ("t", "Technical", "[software, equipment or methods you master]"), ("t", "Other", "[Example: team management, driving licence]"),
    ("h", "Languages"), ("t", "Portuguese", "[native or level from A1 to C2]"), ("t", "English", "[level from A1 to C2]"),
]}


def carta(lingua, destino, assunto, texto):
    pt = lingua == "pt"
    return [("nome", "[Nome e apelido]" if pt else "[First name and surname]"),
            ("contacto", "[Cidade, país]  |  [+258 00 000 0000]  |  [email@exemplo.com]" if pt else "[City, country]  |  [+258 00 000 0000]  |  [email@example.com]"),
            ("c", "[Cidade], [dia] de [mês] de [ano]" if pt else "[City], [day] [month] [year]"), *[("s", x) for x in destino],
            ("f", assunto), *[("c", x) for x in texto], ("c", "Com os melhores cumprimentos," if pt else "Yours sincerely,"), ("c", "[Nome e apelido]" if pt else "[First name and surname]")]


MOTIVACAO = {"pt": carta("pt", ["Comissão de Seleção", "[Nome da bolsa ou do programa]", "[Universidade ou entidade]"], "Assunto: Candidatura a [nome da bolsa], [curso], [ano]", [
    "Exmos. Senhores,",
    "Candidato-me a [nome da bolsa] para estudar [curso] em [universidade]. Tenho formação em [área] e quero especializar-me em [tema], porque [motivo concreto, ligado à sua história ou ao seu país].",
    "Durante [curso ou trabalho], [o que fez de mais importante para esta candidatura]. O resultado foi [resultado, com um número se possível]. Esta experiência ensinou-me [o que aprendeu e que vai usar no curso].",
    "Escolhi este programa por [disciplina, professor, laboratório ou método que só existe ali]. É o que me falta para [o que quer conseguir fazer].",
    "Quando terminar, pretendo [plano realista: onde vai trabalhar e em quê]. Em [país ou comunidade], isto pode ajudar a [problema concreto que quer resolver].",
    "Junto os documentos pedidos e fico disponível para uma entrevista. Agradeço a atenção dada à minha candidatura."]),
 "en": carta("en", ["Selection Committee", "[Name of the scholarship or programme]", "[University or organisation]"], "Subject: Application for [scholarship name], [course], [year]", [
    "Dear Members of the Selection Committee,",
    "I am applying for [scholarship name] to study [course] at [university]. My background is in [field], and I want to specialise in [topic] because [a concrete reason, linked to your story or your country].",
    "During [course or job], I [the most relevant thing you did for this application]. The result was [result, with a number if possible]. This experience taught me [what you learned and will use in the course].",
    "I chose this programme because of [a module, professor, laboratory or method that only exists there]. It is what I need in order to [what you want to be able to do].",
    "After I graduate, I plan to [a realistic plan: where you will work and on what]. In [country or community], this can help to [the specific problem you want to solve].",
    "I enclose the required documents and would be glad to attend an interview. Thank you for considering my application."])}

APRESENTACAO = {"pt": carta("pt", ["[Nome da pessoa responsável, ou Recursos Humanos]", "[Empresa]"], "Assunto: Candidatura à vaga de [função], referência [número]", [
    "Exmo.(a) Senhor(a) [apelido, se souber],",
    "Candidato-me à vaga de [função], anunciada em [onde viu o anúncio]. Tenho [experiência ou formação principal] e cumpro os requisitos de [requisito 1] e [requisito 2].",
    "Em [empresa, projeto ou curso], [o que fez que se parece com esta função]. Consegui [resultado, com um número se possível].",
    "Interessa-me trabalhar na [empresa] porque [motivo concreto: um projeto, um produto ou a forma de trabalhar]. Nos primeiros meses, posso ajudar em [tarefa do anúncio].",
    "Junto o meu currículo. Posso começar a [data] e fico disponível para uma entrevista."]),
 "en": carta("en", ["[Name of the hiring manager, or Human Resources]", "[Company]"], "Subject: Application for the position of [job title], reference [number]", [
    "Dear [Mr or Ms surname, or Hiring Manager],",
    "I am applying for the position of [job title], advertised on [where you saw it]. I have [main experience or qualification], and I meet your requirements for [requirement 1] and [requirement 2].",
    "At [company, project or course], I [what you did that is similar to this role]. I achieved [result, with a number if possible].",
    "I would like to work at [company] because [a concrete reason: a project, a product or the way it works]. In my first months, I can help with [a task from the advert].",
    "Please find my CV attached. I can start on [date] and am available for an interview."])}

RECOMENDACAO = {"pt": [("titulo", "Pedido de carta de recomendação"), ("p", "Envie este e-mail a um professor, chefe ou orientador que conheça bem o seu trabalho, pelo menos três semanas antes do prazo."),
    ("f", "Assunto: Pedido de carta de recomendação para [bolsa ou vaga], até [data]"), ("c", "Caro(a) [Prof. ou Dr.] [apelido],"),
    ("c", "Fui [estudante ou colaborador] em [disciplina ou serviço], em [ano]. Vou candidatar-me a [bolsa, curso ou vaga], em [entidade], e gostaria de lhe pedir uma carta de recomendação."),
    ("c", "Penso que pode falar de [trabalho ou projeto que fizeram juntos] e de [qualidade que mostrou]. São pontos que a candidatura valoriza."),
    ("c", "A carta deve ser em [língua] e entregue até [data], por [e-mail, plataforma ou papel]. Junto o meu currículo, a minha carta de motivação e a página oficial: [ligação]."),
    ("c", "Se não lhe for possível, compreendo. Agradecia só que me dissesse até [data], para eu ter tempo de pedir a outra pessoa."), ("c", "Muito obrigado(a) pela atenção,"), ("c", "[Nome e apelido]"), ("s", "[Telefone]  |  [e-mail]")],
 "en": [("titulo", "Request for a letter of recommendation"), ("p", "Send this email to a teacher, manager or supervisor who knows your work well, at least three weeks before the deadline."),
    ("f", "Subject: Letter of recommendation for [scholarship or position], due [date]"), ("c", "Dear [Prof. or Dr.] [surname],"),
    ("c", "I was [a student or a member of staff] in [course or department] in [year]. I am applying for [scholarship, course or position] at [organisation], and I would like to ask you for a letter of recommendation."),
    ("c", "I believe you could write about [work or project you did together] and [a quality you showed]. The selection criteria mention both."),
    ("c", "The letter should be in [language] and submitted by [date] through [email, online platform or post]. I attach my CV, my motivation letter and the official page: [link]."),
    ("c", "I understand if this is not possible. If so, please let me know by [date] so that I have time to ask someone else."), ("c", "Thank you very much for your time,"), ("c", "[First name and surname]"), ("s", "[Phone]  |  [email]")]}

LISTA = {"pt": [("titulo", "Lista de documentos para estudar fora"), ("p", "Marque o que já tem. Cada bolsa e cada país pede coisas diferentes: o que vale é a lista da página oficial."),
    ("s", "Bolsa ou curso: [nome]        Prazo: [data e hora, com o fuso horário]"),
    ("h", "Para a candidatura"), *[("x", x) for x in ("Passaporte válido durante todo o período de estudos", "Certificado ou diploma do último nível que terminou", "Histórico de notas (transcript)", "Currículo atualizado", "Carta de motivação escrita para este programa", "Cartas de recomendação, no número pedido", "Prova de língua, se for exigida", "Fotografia no formato pedido, se for exigida")],
    ("h", "Traduções e autenticações"), *[("x", x) for x in ("Vi na página oficial que documentos têm de ser traduzidos", "Vi quem pode fazer a tradução e a autenticação", "Digitalizei tudo em PDF, legível e com nomes claros")],
    ("h", "Depois de ter resposta positiva"), *[("x", x) for x in ("Carta de aceitação guardada em papel e no telemóvel", "Lista do visto confirmada na embaixada ou no consulado", "Seguro, alojamento e viagem confirmados", "Sei o que a bolsa paga e o que fica por minha conta")],
    ("h", "Datas"), ("t", "Quero ter tudo pronto em", "[uma semana antes do prazo]"), ("t", "Data do resultado", "[data]")]}

FICHEIROS = {"curriculo-primeiro-emprego": (CV_NOVO, "Currículo: primeiro emprego"), "curriculo-com-experiencia": (CV_EXP, "Currículo: com experiência"),
             "carta-de-motivacao-bolsa": (MOTIVACAO, "Carta de motivação para bolsa"), "carta-de-apresentacao-emprego": (APRESENTACAO, "Carta de apresentação para emprego"),
             "pedido-de-recomendacao": (RECOMENDACAO, "Pedido de carta de recomendação"), "lista-de-documentos": (LISTA, "Lista de documentos para estudar fora")}


def run(texto, negrito=False):
    return f"<w:r>{'<w:rPr><w:b/><w:bCs/></w:rPr>' if negrito else ''}<w:t xml:space=\"preserve\">{escape(texto)}</w:t></w:r>"


def par(tipo, *t):
    estilo = {"nota": "Nota", "nome": "Title", "titulo": "Title", "contacto": "Contacto", "h": "Heading1", "l": "Linha", "s": "Junto", "b": "Ponto", "x": "Caixa", "f": "Assunto", "c": "Carta", "t": "Junto"}.get(tipo, "Normal")
    dentro = run(t[0])
    if tipo == "l":
        dentro = run(t[0], True) + "<w:r><w:tab/></w:r>" + run(t[1])
    elif tipo == "t":
        dentro = run(t[0] + ": ", True) + run(t[1])
    return f'<w:p><w:pPr><w:pStyle w:val="{estilo}"/></w:pPr>{dentro}</w:p>'


def estilo(ident, nome, ppr="", rpr="", tipo="Normal"):
    base = "" if ident == "Normal" else f'<w:basedOn w:val="{tipo}"/>'
    return (f'<w:style w:type="paragraph" {"w:default=" + chr(34) + "1" + chr(34) + " " if ident == "Normal" else ""}w:styleId="{ident}"><w:name w:val="{nome}"/>{base}<w:qFormat/>'
            f"<w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>")


def esp(antes, depois, linha=264):
    return f'<w:spacing w:before="{antes}" w:after="{depois}" w:line="{linha}" w:lineRule="auto"/>'


COR = '<w:color w:val="07272F"/>'
ESTILOS = (f'{CAB}<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:eastAsia="Arial" w:cs="Arial"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:rPrDefault>'
           "<w:pPrDefault/></w:docDefaults>" + estilo("Normal", "Normal", esp(0, 80))
           + estilo("Title", "Title", esp(0, 40, 240), f"<w:b/><w:bCs/>{COR}<w:sz w:val=\"40\"/><w:szCs w:val=\"40\"/>")
           + estilo("Contacto", "Contacto", esp(0, 160), '<w:sz w:val="19"/><w:szCs w:val="19"/>')
           + estilo("Heading1", "heading 1", '<w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="8" w:space="2" w:color="FFC83D"/></w:pBdr>' + esp(200, 90, 240) + '<w:outlineLvl w:val="0"/>', f"<w:b/><w:bCs/>{COR}<w:sz w:val=\"25\"/><w:szCs w:val=\"25\"/>")
           + estilo("Linha", "Linha com data", '<w:keepNext/><w:tabs><w:tab w:val="right" w:pos="9638"/></w:tabs>' + esp(60, 20))
           + estilo("Junto", "Linha junta", esp(0, 20)) + estilo("Assunto", "Assunto", esp(240, 200), "<w:b/><w:bCs/>") + estilo("Carta", "Carta", esp(0, 180, 288))
           + estilo("Ponto", "Ponto", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>' + esp(0, 30)) + estilo("Caixa", "Caixa", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr>' + esp(0, 60))
           + estilo("Nota", "Nota", '<w:shd w:val="clear" w:color="auto" w:fill="FFF3CF"/>' + esp(0, 200), '<w:sz w:val="18"/><w:szCs w:val="18"/>') + "</w:styles>")


def marca(n, simbolo, letra):
    return (f'<w:abstractNum w:abstractNumId="{n}"><w:multiLevelType w:val="hybridMultilevel"/><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{simbolo}"/><w:lvlJc w:val="left"/>'
            f'<w:pPr><w:ind w:left="397" w:hanging="284"/></w:pPr><w:rPr><w:rFonts w:ascii="{letra}" w:hAnsi="{letra}" w:eastAsia="{letra}" w:cs="{letra}" w:hint="default"/></w:rPr></w:lvl></w:abstractNum>')


NUMEROS = (f'{CAB}<w:numbering xmlns:w="{W}">' + marca(0, "•", "Arial") + marca(1, "☐", "Segoe UI Symbol")
           + '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num><w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num></w:numbering>')
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006"
WM = "application/vnd.openxmlformats-officedocument.wordprocessingml."


def criar(nome, titulo, lingua, partes):
    linhas = "".join(par(*x) for x in ([("nota", NOTA[lingua])] if nome != "lista-de-documentos" else []) + partes)
    doc = (f'{CAB}<w:document xmlns:w="{W}"><w:body>{linhas}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
           '<w:pgMar w:top="1021" w:right="1134" w:bottom="1021" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>')
    estilos = ESTILOS.replace('<w:szCs w:val="22"/>', f'<w:szCs w:val="22"/><w:lang w:val="{"pt-PT" if lingua == "pt" else "en-GB"}"/>', 1)
    conteudo = {
        "[Content_Types].xml": f'{CAB}<Types xmlns="{P}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                               f'<Override PartName="/word/document.xml" ContentType="{WM}document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{WM}styles+xml"/><Override PartName="/word/numbering.xml" ContentType="{WM}numbering+xml"/>'
                               '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": f'{CAB}<Relationships xmlns="{P}/relationships"><Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="{P}/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        "docProps/core.xml": f'{CAB}<cp:coreProperties xmlns:cp="{P}/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{escape(titulo)}</dc:title><dc:creator>Oportunidades em 360°</dc:creator></cp:coreProperties>',
        "word/_rels/document.xml.rels": f'{CAB}<Relationships xmlns="{P}/relationships"><Relationship Id="rId1" Type="{R}/styles" Target="styles.xml"/><Relationship Id="rId2" Type="{R}/numbering" Target="numbering.xml"/></Relationships>',
        "word/document.xml": doc, "word/styles.xml": estilos, "word/numbering.xml": NUMEROS}
    with zipfile.ZipFile(PASTA / f"{nome}-{lingua}.docx", "w", zipfile.ZIP_DEFLATED) as z:
        for caminho, texto in conteudo.items():
            z.writestr(zipfile.ZipInfo(caminho, (2027, 1, 1, 0, 0, 0)), texto.encode("utf-8"), zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    for nome, (versoes, titulo) in FICHEIROS.items():
        for lingua, partes in versoes.items():
            criar(nome, titulo, lingua, partes)
