import sys,re,json,datetime as dt,copy
import xml.etree.ElementTree as E
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,unquote,parse_qs
# Uso: python testes/simulador.py <tema.xml> <porta> [publicacoes.json do ensaio]
TH=sys.argv[1]
B='{http://www.google.com/2005/gml/b}';D='{http://www.google.com/2005/gml/data}';X='{http://www.google.com/2005/gml/expr}'
T=dt.date.today()
def d(n):return 'Prazo: '+(T+dt.timedelta(n)).isoformat()
def ab(n):return 'Abertura: '+(T+dt.timedelta(n)).isoformat()
P=[('Bolsa ja encerrada recente',['Bolsas de Estudo',d(-1)]),('Bolsa de mestrado em Lisboa',['Bolsas de Estudo','País: Portugal','Nível: Mestrado',d(5),'Destaque']),
('Bolsa que so abre daqui a 20 dias',['Bolsas de Estudo','País: Brasil','Nível: Doutoramento',ab(20),d(50)]),
('Bolsa encerrada',['Bolsas de Estudo','País: Angola',d(-3)]),
('Bolsa termina hoje',['Bolsas de Estudo','País: Angola',d(0),'Destaque']),
('Curso online <b>& gratuito</b>',['Cursos','País: Online','Modalidade: Online','Área: Línguas','Prazo: Contínuo']),
('Emprego sem prazo',['Emprego','País: Angola','Nível: Sénior','Experiência: Não pedida']),
('Emprego com data invalida',['Emprego','País: Angola','Prazo: 2027-02-31']),
('Emprego com data 31/01/2027',['Emprego','Prazo: 31/01/2027','Área: Informática']),
('Guia: carta de motivacao',['Guias']),('Aviso do portal sem etiquetas',[]),
('Estagio de verao',['Estágios','País: Moçambique',d(90)]),('Fellowship global',['Internacional','País: Vários',d(25),'Destaque'])]
posts=[dict(title=t,labels=l,url='/2026/12/p%d.html'%i,date='2026-12-%02dT10:00:00Z'%(28-i)) for i,(t,l) in enumerate(P)]
if len(sys.argv)>3:posts=[dict(title=p['title'],labels=p['labels'],body=p['body'],url='/2026/12/p%d.html'%i,date=T.isoformat()+'T10:00:00Z',resumo=' '.join(re.sub(r'<[^>]+>',' ',p['body']).split())[:140]) for i,p in enumerate(json.load(open(sys.argv[3],encoding='utf8')))]
root=E.parse(TH).getroot()
inc={i.get('id'):i for i in root.iter(B+'includable')}
def cond(c,v,ctx):
  tbl={'data:view.isHomepage':v=='home','data:view.isError':v=='err','data:view.isPost':v=='post','data:view.isPage':v=='page','data:posts.empty':not ctx['posts'],'data:view.search.label':ctx.get('label'),**{'data:view.search.label == "%s"'%x:ctx.get('label')==x for x in('Cursos','Guias','Emprego','Estágios')},'data:view.search.query':ctx.get('query')}
  return bool(tbl.get(c,False))
def val(p,ctx):
  po=ctx.get('post') or {}
  m={'post.title':po.get('title'),'post.url':po.get('url'),'post.date.iso8601':po.get('date'),'post.date':(po.get('date')or'')[:10],'label.name':ctx.get('lab'),'view.search.label':ctx.get('label'),'view.search.query':ctx.get('query'),
  'post.body':'Texto.','post.snippets.short':po.get('resumo','Resumo'),'blog.languageDirection':'ltr','view.title.escaped':'Portal'}
  p=p.replace('.jsonEscaped','')
  return m.get(p) or ('/' if 'Url' in p else 'Portal' if 'title' in p else '')
def add(out,s):
  if not s:return
  if len(out):out[-1].tail=(out[-1].tail or '')+s
  else:out.text=(out.text or '')+s
def kids(n,out,v,ctx):
  add(out,n.text)
  for c in n:
    ren(c,out,v,ctx);add(out,c.tail)
def ren(n,out,v,ctx):
  g=n.tag
  if g==B+'if':
    on=cond(n.get('cond'),v,ctx);done=on
    if on:add(out,n.text)
    for c in n:
      if c.tag==B+'elseif':on=not done and cond(c.get('cond'),v,ctx);done=done or on
      elif c.tag==B+'else':on=not done;done=True
      elif on:ren(c,out,v,ctx)
      if on:add(out,c.tail)
  elif g==B+'loop':
    if 'labels' in n.get('values'):
      for l in ctx['post']['labels']:kids(n,out,v,dict(ctx,lab=l))
    else:
      for p in ctx['posts']:kids(n,out,v,dict(ctx,post=p))
  elif g==B+'include':
    if n.get('name') in inc:kids(inc[n.get('name')],out,v,ctx)
  elif g==B+'skin':
    s=E.SubElement(out,'style');s.text=n.text
  elif g==B+'section':
    s=E.SubElement(out,'div',{'class':'section','id':n.get('id')})
    if n.get('id')=='principal':
      w=E.SubElement(s,'div',{'class':'widget Blog'});kids(inc['main'],w,v,ctx)
  elif g.startswith(D):
    k=g[len(D):]
    if k=='post.body' and ctx.get('body'):out.append(E.fromstring(ctx['body']))
    else:add(out,val(k,ctx))
  elif g.startswith(B):pass
  else:
    e=E.SubElement(out,g.split('}')[-1])
    for k,x in n.attrib.items():
      if k.startswith(X):e.set(k[len(X):],val(x.replace('data:','') ,ctx))
      elif not k.startswith('{'):e.set(k,x)
    kids(n,e,v,ctx)
def page(v,ctx):
  h=E.Element('html')
  for c in root:ren(c,h,v,ctx)
  return '<!DOCTYPE html>'+E.tostring(h,encoding='unicode',method='html')
def pagina(p):
  # O texto das páginas está em docs/paginas, com o mesmo nome do endereço
  f=__file__.replace('testes','docs',1).replace('simulador.py','paginas/'+re.sub(r'[^a-z0-9-]','',p[3:-5])+'.html')
  try:return '<div>'+open(f,encoding='utf8').read()+'</div>'
  except OSError:return '<p>Página por escrever no Blogger.</p>'
class H(BaseHTTPRequestHandler):
  def log_message(s,*a):pass
  def do_GET(s):
    u=urlparse(s.path);p=unquote(u.path);q=parse_qs(u.query);code=200;ct='text/html'
    if p.startswith('/feeds'):
      ct='application/json';i=int(q['start-index'][0])-1
      en=[{'title':{'$t':x['title']},'link':[{'rel':'alternate','href':'http://'+s.headers['Host']+x['url']}],'published':{'$t':x['date']},'summary':{'$t':x.get('resumo','Resumo')},'category':[{'term':l} for l in x['labels']]} for x in posts[i:i+150]]
      for e,x in zip(en,posts[i:i+150]):
        v=re.search(r'youtube\.com/embed/([\w-]{11})',x.get('body',''))
        if v:e['media$thumbnail']={'url':'https://img.youtube.com/vi/'+v[1]+'/default.jpg'}
      b=json.dumps({'feed':{'entry':en,'openSearch$totalResults':{'$t':str(len(posts))}}})
    elif p=='/verificar.js':ct='text/javascript';b=open(__file__.replace('simulador.py','verificar.js'),encoding='utf8').read()
    elif p=='/':b=page('home',dict(posts=posts[:6]))
    elif p=='/p/explorar.html':b=page('page',dict(posts=[dict(title='Explorar',labels=[],url=p,date='')],body="<div id='explorar'>.</div>"))
    elif p.startswith('/p/'):b=page('page',dict(posts=[dict(title=p[3:-5].replace('-',' ').capitalize(),labels=[],url=p,date='')],body=pagina(p)))
    elif p.startswith('/search/label/'):
      l=p.split('/')[-1];b=page('list',dict(posts=[x for x in posts if l in x['labels']],label=l))
    elif any(x['url']==p for x in posts):b=page('post',dict(posts=[x for x in posts if x['url']==p],body=next(x for x in posts if x['url']==p).get('body') or "<div><p>Texto</p><p>Estado: <span data-estado='1'>?</span></p><a class='oficial' href='https://example.org/x'>Oficial</a></div>"))
    else:code=404;b=page('err',dict(posts=[]))
    s.send_response(code);s.send_header('Content-Type',ct+'; charset=utf-8');s.end_headers();s.wfile.write(b.encode())
if __name__=='__main__':ThreadingHTTPServer(('127.0.0.1',int(sys.argv[2])),H).serve_forever()
