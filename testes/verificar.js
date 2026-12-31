/* Na consola de uma página do simulador: await eval(await (await fetch('/verificar.js')).text()) */
(async () => {
  const abrir = u => new Promise(ok => {
    const f = document.createElement('iframe');
    f.style.cssText = 'width:1300px;height:900px;position:absolute;left:-9999px';
    f.onload = () => setTimeout(() => ok(f.contentDocument), 700);
    f.src = u; document.body.appendChild(f);
  });
  sessionStorage.clear();
  const [ini, exp, todas, area, invalida, barra, futura, fim, aviso, guia, cat, mz, palop, semexp, breve, vaga] = await Promise.all(
    ['/', '/p/explorar.html', '/p/explorar.html?estado=todas', '/p/explorar.html?area=Inform%C3%A1tica', '/2026/12/p7.html', '/2026/12/p8.html',
      '/2026/12/p2.html', '/2026/12/p3.html', '/2026/12/p10.html', '/2026/12/p9.html', '/search/label/Bolsas%20de%20Estudo',
      '/p/explorar.html?mz=1', '/p/explorar.html?palop=1', '/p/explorar.html?semexp=1', '/p/explorar.html?estado=breve', '/2026/12/p6.html'].map(abrir));
  const t = (d, s) => { const e = d.querySelector(s); return e && !e.hidden ? e.textContent : ''; };
  const etq = (d, nome) => { const c = [...d.querySelectorAll('.card')].find(c => c.querySelector('h3').textContent.includes(nome)); if (!c) return 'sem cartao'; const e = c.querySelector('.falta'); return e && e.textContent; };
  const nomes = d => [...d.querySelectorAll('.grelha .card h3')].map(h => h.textContent).join('|');
  const r = {
    'terminam em breve por ordem': [...ini.querySelectorAll('#breve h3')].map(h => h.textContent.slice(0, 14)).join('|') === 'Bolsa termina |Bolsa de mestr|Fellowship glo' || [...ini.querySelectorAll('#breve h3')].map(h => h.textContent).join('|'),
    'breve sem encerradas nem por abrir': !/encerrada|so abre/.test(t(ini, '#breve')),
    'atalhos no inicio': ini.querySelectorAll('.atalhos a').length === 3,
    'aceita mocambicanos': nomes(mz).includes('Estagio de verao') && nomes(mz).includes('Curso online') && !nomes(mz).includes('Emprego'),
    'todos os PALOP': palop.querySelectorAll('.grelha .card').length === 1,
    'sem experiencia': nomes(semexp) === 'Emprego sem prazo' && semexp.querySelector('[name=semexp]').checked,
    'pesquisa breve por ordem': nomes(breve).startsWith('Bolsa termina hoje|Bolsa de mestrado'),
    'aviso de burlas so nas vagas': !!vaga.querySelector('.burla') && !futura.querySelector('.burla'),
    'cartoes leves': !/Publicado a|Abre a|Texto/.test(t(ini, '#principal .grelha') + t(ini, '#cursos') + t(ini, '#guias')),
    'sem repetir bolsas nem proximo prazo': !ini.querySelector('#bolsas') && !ini.querySelector('.proximo'),
    'ultimas sem cursos nem guias': !/Curso online|Guia:/.test(t(ini, '#principal')),
    'ultimas sem encerradas': !t(ini, '#principal .grelha').includes('ncerrad'),
    'ultimas sem repetir as que terminam em breve': ini.querySelectorAll('#principal .card').length === 5 && !t(ini, '#principal').includes('termina hoje'),
    'cursos e guias nas suas partes': t(ini, '#cursos').includes('Curso online') && t(ini, '#guias').includes('Guia:'),
    'destaques aparecem': t(ini, '#destaques').includes('Fellowship'),
    'futura continua na pesquisa': t(exp, '.grelha').includes('Abre a '),
    'aviso fora da pesquisa normal': !t(exp, '.grelha').includes('Aviso do portal'),
    'aviso em Todas, sem falso prazo': [...todas.querySelectorAll('.card')].some(c => c.textContent.includes('Aviso do portal') && !c.textContent.includes('Prazo na')),
    'encerradas em Todas': t(todas, '.grelha').includes('Encerrado'),
    'filtro area': area.querySelectorAll('.grelha .card').length === 1 && t(area, '.grelha').includes('31/01/2027'),
    'data impossivel recusada': t(invalida, '.prazo').includes('Confirmar na fonte'),
    'data com barras aceite': t(barra, '.prazo').includes('31 jan 2027'),
    'artigo futuro': t(futura, '.prazo').includes('Abre a '),
    'artigo encerrado': t(fim, '.fechado').includes('encerraram'),
    'aviso sem caixa de prazo nem relacionados': !t(aviso, '.prazo') && !t(aviso, '#relacionados'),
    'guia sem caixa de prazo': !t(guia, '.prazo'),
    'dias em falta no cartao': etq(exp, 'mestrado em Lisboa') === 'Faltam 5 dias' && etq(exp, 'Estagio de verao') === 'Faltam 90 dias' && etq(exp, 'termina hoje') === 'Termina hoje',
    'dias para abrir no cartao': etq(exp, 'so abre') === 'Abre daqui a 20 dias',
    'encerrada no cartao': etq(todas, 'Bolsa encerrada') === 'Encerrado',
    'sem prazo nao inventa dias': etq(exp, 'Curso online') === null && etq(exp, 'data invalida') === null,
    'dias em falta na pagina de categoria': etq(cat, 'mestrado em Lisboa') === 'Faltam 5 dias',
    'dias em falta nas ultimas': /Faltam 90 dias/.test(t(ini, '#principal')),
    'pagina de categoria mostra encerradas': t(cat, '.grelha').includes('Encerrado')
  };
  document.querySelectorAll('iframe').forEach(f => f.remove());
  return JSON.stringify({ falhas: Object.keys(r).filter(k => !r[k]), passaram: Object.values(r).filter(Boolean).length, total: Object.keys(r).length });
})()
