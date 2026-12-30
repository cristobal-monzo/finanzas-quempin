'use strict';
// ---- Pauta de terreno (2026-12-30): los avances de la app de terreno y su oficina -----------------------------------
// La app (repo ENLAFASE/pauta-terreno-quempin, de Enzo) vive en Cloudflare: los técnicos registran fotos y avances desde
// el celular y la oficina los revisa en su web. El procesador copia su estado a publicado/terreno.json
// (Sistema Intercambio/terreno.py) y aquí se muestra: esta vista, el panel «Terreno» de la página del proyecto y las
// jornadas reales en la Planificación semanal. «Oficina» es la web de la app en un marco: ahí se trabaja; el Portal no escribe nada. Un elemento por informe: los ciclos de un contrato
// comparten el N°, por eso la clave es `clave` y nunca `req`. Detalle: docs/terreno.md.
const TER_OFICINA = 'https://enlafase.github.io/pauta-terreno-quempin/oficina/';
// Texto, quién tiene la pelota y color de cada etapa, en el orden de la lista
const TER_ETAPAS = {
  'por-revisar': { texto: 'Por revisar', quien: 'La oficina la revisa' },
  terreno: { texto: 'En terreno', quien: 'La tienen los técnicos' },
  lista: { texto: 'Lista para informe', quien: 'La oficina arma y entrega el informe' },
  entregada: { texto: 'Entregada, sin factura', quien: 'Administración la factura' },
  borrador: { texto: 'En pausa', quien: 'Se reabrió: la oficina la vuelve a publicar' },
  facturada: { texto: 'Facturada', quien: 'Terminada', clase: 'pn-ok' },
  cerrada: { texto: 'Cerrada sin informe', quien: 'Terminada', clase: 'pn-fecha' }
};
const TER_ORDEN = Object.keys(TER_ETAPAS);
const TER_FILTROS = [['terreno', 'En terreno'], ['por-revisar', 'Por revisar'], ['lista', 'Listas para informe'], ['entregada', 'Entregadas sin factura'], ['', 'Todas']];
// filtro null: nadie ha elegido (parte en «Por revisar» si hay alguna; si no, en «En terreno»)
const ter = { datos: null, generado: '', leido: 0, leyendo: null, filtro: null, buscar: '', modo: 'avances', marco: null, tocada: false, integrada: false };

function terAlMostrar() {
  if (!rc.leyendo && (!rc.dir || !rc.leido || Date.now() - rc.leido > RC_RELEER_SEG * 1000)) rcCargar();   // al terminar llama a terAlRecorrido
  else if (rc.dir) terCargar();
  const ida = ter.marco ? null : terIda();              // la vuelta de Microsoft: a la oficina, en la misma pauta
  const pedida = ter.marco ? '' : terPedida();
  if (ida && Date.now() - ida.t < 120000 && texto(ida.url).startsWith(terMarcoUrl(terUrl()))) terModo('oficina', texto(ida.url));
  else if (pedida) terModo('oficina', terEnlace({ clave: pedida }));
  else terModo(ter.modo);
}
/* …/portal/#/terreno/p/<clave>: el enlace que entrega «Compartir» en la oficina (pedido del usuario, 2026-12-30). Se guarda
   hasta que haya una cuenta, porque la vuelta de Microsoft no conserva el «#». */
const TER_PEDIDA = 'quempin_portal_terreno_pedida';   // sessionStorage: { t, clave }
function terPedir(hash) {
  const m = /^#\/?terreno\/p\/([^/]+)$/.exec(hash);
  if (!m) return;
  try {
    const clave = decodeURIComponent(m[1]);
    if (!/^(req|tag|pau):[^\s/\\]{1,80}$/.test(clave)) return;
    sessionStorage.setItem(TER_PEDIDA, JSON.stringify({ t: Date.now(), clave }));
    history.replaceState(null, '', '#/terreno');      // recargar no la vuelve a abrir
  } catch (e) { /* una dirección mal copiada: se abre la vista */ }
}
function terPedida() {
  try {
    const p = JSON.parse(sessionStorage.getItem(TER_PEDIDA) || 'null');
    if (!p) return '';
    const vigente = Date.now() - p.t < 600000;
    if (!vigente || !accHayCuenta() || QuempinCuenta.actual()) sessionStorage.removeItem(TER_PEDIDA);
    return vigente ? texto(p.clave) : '';
  } catch (e) { return ''; }
}
// ---- La oficina de la app, dentro del Portal (pedido del usuario, 2026-12-30) ----
/* Es de otro sitio (enlafase.github.io): el Portal no ve lo que pasa adentro. El marco se crea la primera vez y no se quita,
   para no perder lo que esté a medias al pasar a «Avances» o a otra herramienta. Con una pauta, cambia solo el «#» de la
   dirección: la oficina no se recarga y, si hay cambios sin guardar, ella pregunta. */
function terModo(modo, p) {
  const ir = p === 'nuevo' ? terUrl() + '#/nuevo' : typeof p === 'string' ? p : p ? terEnlace(p) : '';      // una pauta, o el formulario de «Nueva pauta»
  ter.modo = modo;
  const oficina = modo === 'oficina';
  if (oficina && !ter.marco) {
    const f = crear('iframe');
    f.title = 'Oficina de la Pauta de terreno';
    f.src = terMarcoUrl(ir || terUrl());
    ter.marco = f;
    $('#terOficina').append(f);
  } else if (oficina && ir) ter.marco.src = terMarcoUrl(ir);
  $('#vistaTerreno').classList.toggle('con-oficina', oficina);
  $('#terOficina').hidden = !oficina;
  if (!oficina) terVelo(false);
  $('#terCuerpo').hidden = oficina;
  $('#terAbrir').hidden = !oficina;
  $('#terAlDia').hidden = oficina;
  document.querySelectorAll('#terModos button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.modo === modo)));
  terPintar();
}
/* La oficina no pide otra clave (pedido del usuario, 2026-12-30): pregunta quién es la persona y el Portal le entrega el
   comprobante firmado por Microsoft, que su servicio verifica. Solo a esa página y a ese marco. Si el comprobante venció,
   se va y vuelve de Microsoft (casi siempre sin escribir nada) y la oficina se abre donde estaba (TER_IDA). */
// En la nube la oficina no reconoce al Portal: se abre dentro de una página nuestra en GitHub, que sí (terreno-puente.html)
const TER_NUBE = 'https://portal-quempin.panol-quempin.workers.dev';
const TER_PUENTE = 'https://cristobal-monzo.github.io/finanzas-quempin/portal/terreno-puente.html';
const terMarcoUrl = (u) => (location.origin === TER_NUBE ? TER_PUENTE + new URL(u).hash : u);
const TER_SITIO = new URL(terMarcoUrl(TER_OFICINA)).origin;
const TER_IDA = 'quempin_portal_terreno_ida';       // sessionStorage: { t, url }
const terIda = () => { try { return JSON.parse(sessionStorage.getItem(TER_IDA) || 'null'); } catch (e) { return null; } };
async function terIdentidad(correo) {
  const di = (d) => { if (ter.marco) ter.marco.contentWindow.postMessage({ tipo: 'quempin-identidad', ...d }, TER_SITIO); };
  const cuenta = accHayCuenta() ? QuempinCuenta.actual() : null;
  if (!cuenta) { di({ estado: 'sin', mensaje: 'Entra al Portal con tu cuenta de Microsoft y vuelve a intentar.' }); return; }
  if (correo && correo === cuenta.correo) { di({ estado: 'misma' }); return; }
  di({ estado: 'esperando' });
  const token = await QuempinCuenta.identidad();
  if (token) { di({ estado: 'ok', token }); return; }
  const ida = terIda();
  if (ida && Date.now() - ida.t < 120000) {           // recién volvió y sigue sin comprobante: no se da vueltas
    sessionStorage.removeItem(TER_IDA);
    di({ estado: 'sin', mensaje: QuempinCuenta.error() || 'Microsoft no confirmó tu cuenta. Intenta de nuevo.' });
    return;
  }
  if (adPortalOcupado() && !confirm('Para abrir la oficina hay que confirmar tu cuenta con Microsoft y recargar el Portal. Hay algo abierto o sin guardar. ¿Seguir?')) {
    di({ estado: 'sin', mensaje: 'Guarda lo que tienes abierto y vuelve a intentar.' });
    return;
  }
  try { sessionStorage.setItem(TER_IDA, JSON.stringify({ t: Date.now(), url: ter.marco.src })); } catch (e) { /* vuelve a «Avances» */ }
  accEntrar(false);
}
window.addEventListener('message', (e) => {
  if (!ter.marco || e.source !== ter.marco.contentWindow || e.origin !== TER_SITIO || !e.data || e.data.tipo !== 'quempin-identidad') return;
  terIdentidad(texto(e.data.correo).toLowerCase()).catch((err) => { console.error(err); });
});
/* La oficina se ve como parte del Portal (pedido del usuario, 2026-12-30: «parece una ventana dentro de otra»). Al cargar
   saluda («hola») y el Portal le dice su tema: con eso ella esconde su cabecera y usa estos colores, y aquí se quita el
   borde del marco. Con una ventana abierta adentro («velo»), se oscurece también lo que rodea al marco. Una oficina que no
   saluda (la publicada antes del parche) se ve como antes. */
function terTema() {
  if (ter.marco && ter.integrada) ter.marco.contentWindow.postMessage({ tipo: 'quempin-marco', tema: oscuroAhora() ? 'dark' : 'light' }, TER_SITIO);
}
function terVelo(abierto) {
  const v = $('#terVelo');
  v.hidden = !abierto;
  if (!abierto) return;
  const r = ter.marco.getBoundingClientRect();
  v.style.clipPath = `polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${r.left}px ${r.top}px, ${r.right}px ${r.top}px, ${r.right}px ${r.bottom}px, ${r.left}px ${r.bottom}px, ${r.left}px ${r.top}px)`;
}
window.addEventListener('resize', () => { if (!$('#terVelo').hidden) terVelo(true); });
window.addEventListener('message', (e) => {
  if (!ter.marco || e.source !== ter.marco.contentWindow || e.origin !== TER_SITIO || !e.data || e.data.tipo !== 'quempin-marco') return;
  if (e.data.que === 'hola') {
    ter.integrada = true;
    $('#vistaTerreno').classList.add('ter-integrada');
    terVelo(false);
    terTema();
  } else if (e.data.que === 'velo') terVelo(e.data.abierto === true);
});
// Alguien trabajó en la oficina: puede tener algo sin guardar y el Portal no se recarga solo (adPortalOcupado)
window.addEventListener('blur', () => { if (ter.marco && document.activeElement === ter.marco) ter.tocada = true; });
function terAlRecorrido() {
  if (rc.dir && (ter.leido || !$('#vistaTerreno').hidden)) terCargar();
}
function terCargar() {
  if (ter.leyendo) return ter.leyendo;
  const dir = rc.dir;
  if (!dir) return Promise.resolve();
  const antes = ter.generado;
  ter.leyendo = (async () => {
    const sobre = await rcJson(await rcSub(dir, 'publicado'), 'terreno.json');
    ter.datos = sobre && sobre.datos && Array.isArray(sobre.datos.proyectos) ? sobre.datos : null;
    ter.generado = sobre ? texto(sobre.generado) : '';
  })().catch((e) => { console.error(e); }).then(() => {
    ter.leyendo = null;
    ter.leido = Date.now();
    terPintar();
    if (ter.generado !== antes) plRepintarLlegado();      // las jornadas de la semana a la vista
  });
  return ter.leyendo;
}

const terUrl = () => (ter.datos && /^https:\/\//.test(ter.datos.url || '') ? ter.datos.url : TER_OFICINA);
const terEnlace = (p) => terUrl() + '#/p/' + encodeURIComponent(p.clave);
const terReq = (p) => { const n = rcNum(p.req); return n ? String(n) : ''; };
const terEtapa = (p) => TER_ETAPAS[p.etapa] || { texto: texto(p.etapa), quien: '' };
const terCuenta = (t) => `${t.realizadas} de ${t.total} ${t.total === 1 ? 'tarea' : 'tareas'}`;
function terFecha(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
  return m ? new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString('es-CL', { day: 'numeric', month: 'short' }) : '';
}
const terFaltan = (j) => j.personas.filter((x) => !j.reportaron.includes(x));
const terUltima = (p) => p.jornadas[p.jornadas.length - 1] || null;
// El nombre y el TAG los resuelve el Portal por el N°, como en el Pañol; sin cruce, el título que manda la app
const terProyecto = (p) => pnProyecto({ proyecto: p.req, proyectoNombre: p.titulo });
const terNombre = (p) => terProyecto(p).nombre || p.titulo;
const terBuscable = (p) => { const x = terProyecto(p); return norm(['n' + x.n, x.n, x.tag, x.nombre, p.titulo, p.lugar, p.ciclo, p.informe.numero].join(' ')); };
const terFiltro = () => {
  if (ter.filtro !== null) return ter.filtro;
  return ter.datos.proyectos.some((p) => p.etapa === 'por-revisar') ? 'por-revisar' : 'terreno';
};

function terPintar() {
  const cuerpo = $('#terCuerpo');
  if (!cuerpo || $('#vistaTerreno').hidden) return;
  const d = ter.datos;
  $('#terAbrir').href = terUrl();
  $('#terAlDia').textContent = d && ter.generado ? 'datos del ' + new Date(ter.generado).toLocaleString('es-CL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  const buscando = document.activeElement && document.activeElement.id === 'terBuscar';
  cuerpo.replaceChildren();
  if (!d) {
    const v = crear('div', 'pn-vacio');
    v.append(crear('p', '', rc.leyendo || ter.leyendo ? 'Leyendo la Pauta de terreno…'
      : rc.dir ? 'Todavía no hay datos de terreno: llegan con la vuelta del procesador (cada 5 minutos).'
        : 'Conecta la carpeta del equipo para ver los avances. En la oficina se puede trabajar igual.'), terBotonOficina('Ir a la oficina'));
    cuerpo.append(v);
    return;
  }
  const filtro = terFiltro();
  const kpis = crear('div', 'pn-kpis ter-kpis');
  TER_FILTROS.forEach(([id, nombre]) => {
    const b = crear('button', 'rc-kpi pn-kpi');
    b.type = 'button'; b.dataset.filtro = id;
    b.setAttribute('aria-pressed', String(filtro === id));
    b.append(crear('span', 'rc-kpi-n', String(d.proyectos.filter((p) => !id || p.etapa === id).length)), crear('span', 'pn-kpi-t', nombre));
    kpis.append(b);
  });
  const sec = crear('section', 'pn-sec');
  const barra = crear('div', 'pn-barra');
  const q = crear('input', 'pn-buscar');
  q.type = 'search'; q.id = 'terBuscar'; q.placeholder = 'Buscar por N°, TAG, nombre, lugar, ciclo o N° Doc.'; q.value = ter.buscar;
  q.setAttribute('aria-label', 'Buscar en la Pauta de terreno');
  const lista = crear('div', 'ter-lista');
  q.addEventListener('input', () => { ter.buscar = q.value; terPintarLista(lista); });
  barra.append(q);
  sec.append(barra, lista);
  cuerpo.append(kpis, sec);
  terPintarLista(lista);
  if (buscando) q.focus();
}
function terBotonOficina(txt, p) {
  const b = crear('button', 'cx-enlace', txt);
  b.type = 'button';
  b.addEventListener('click', () => terModo('oficina', p));
  return b;
}
function terPintarLista(cont) {
  const palabras = norm(ter.buscar).trim().split(/\s+/).filter(Boolean);
  const filtro = terFiltro();
  const reciente = (p) => (terUltima(p) || {}).fecha || p.mes || '';
  const lista = ter.datos.proyectos.filter((p) => (!filtro || p.etapa === filtro) && palabras.every((x) => terBuscable(p).includes(x)))
    .sort((a, b) => TER_ORDEN.indexOf(a.etapa) - TER_ORDEN.indexOf(b.etapa) || reciente(b).localeCompare(reciente(a)));
  cont.replaceChildren();
  if (!palabras.length && !ter.datos.proyectos.length) {
    const v = crear('div', 'pn-vacio');
    v.append(crear('p', '', 'La app todavía no tiene pautas publicadas.'), terBotonOficina('Ingresar una pauta', 'nuevo'));
    cont.append(v);
    return;
  }
  if (!lista.length) { cont.append(crear('p', 'pn-nada', palabras.length ? 'Sin resultados.' : 'Nada aquí por ahora.')); return; }
  // Los ciclos de un mismo contrato van juntos, bajo su nombre, donde aparece el primero
  const grupos = new Map();
  lista.forEach((p) => { const k = p.contrato || p.clave; if (!grupos.has(k)) grupos.set(k, []); grupos.get(k).push(p); });
  let sueltos = null;
  grupos.forEach((ps) => {
    if (!ps[0].contrato) {
      if (!sueltos) { sueltos = crear('ul', 'pn-lista'); cont.append(sueltos); }
      sueltos.append(terFila(ps[0], false));
      return;
    }
    sueltos = null;
    const g = crear('div', 'pn-grupo ter-contrato');
    const x = terProyecto(ps[0]);
    const h = ponerConFicha(crear('h3'), x.n, [x.tag, terNombre(ps[0])].filter(Boolean).join(' · '));
    h.append(crear('span', 'pn-cuenta', pl(ps.length, 'ciclo', 'ciclos')));
    const ul = crear('ul', 'pn-lista');
    ps.sort((a, b) => b.mes.localeCompare(a.mes)).forEach((p) => ul.append(terFila(p, true)));
    g.append(h, ul);
    cont.append(g);
  });
}
function terFila(p, deContrato) {
  const li = crear('li');
  const b = crear('button', 'pn-fila pn-abre');
  b.type = 'button'; b.dataset.clave = p.clave;
  const x = terProyecto(p);
  const que = crear('span', 'pn-que');
  if (deContrato) que.append(crear('strong', '', p.ciclo || p.titulo));
  else {
    que.append(ponerConFicha(crear('strong'), x.n, terNombre(p)));
    if (x.tag) que.append(crear('span', 'pn-cod', x.tag));
  }
  const u = terUltima(p);
  const det = crear('span', 'pn-quien', [terCuenta(p.tareas), u ? `${terFecha(u.fecha)}: ${u.personas.map(plNomCorto).join(', ')}` : 'sin jornadas',
    p.informe.numero ? 'Doc. ' + p.informe.numero : ''].filter(Boolean).join(' · '));
  const pct = crear('span', 'pn-mini ter-pct', p.avance + '%');
  b.append(pct, que, det, terChips(p));
  b.setAttribute('aria-label', `${x.n ? 'N° ' + x.n + ' ' : ''}${terNombre(p)}${p.ciclo ? ', ' + p.ciclo : ''}: ${terEtapa(p).texto}, ${p.avance} %. Ver el detalle`);
  li.append(b);
  return li;
}
// La etapa y, si la oficina rechazó algo que espera al técnico, cuánto
function terChips(p) {
  const w = crear('span', 'ter-chips');
  const e = terEtapa(p);
  if (p.tareas.porCorregir) w.append(crear('span', 'pn-estado pn-mal', p.tareas.porCorregir + ' por corregir'));
  w.append(crear('span', 'pn-estado' + (e.clase ? ' ' + e.clase : ''), e.texto));
  return w;
}

// ---- El detalle de un informe ----
function terDetalle(clave) {
  const p = ter.datos && ter.datos.proyectos.find((x) => x.clave === clave);
  if (!p) return;
  const x = terProyecto(p), e = terEtapa(p), t = p.tareas, cuerpo = $('#dlgTerCuerpo');
  ponerConFicha($('#dlgTerTit'), x.n, terNombre(p));
  $('#dlgTerAbrir').href = terEnlace(p);
  $('#dlgTerAbrir').dataset.clave = p.clave;
  cuerpo.replaceChildren();
  cuerpo.append(crear('p', 'pn-det-sub', [x.tag, p.ciclo, p.lugar].filter(Boolean).join(' · ')));
  cuerpo.append(crear('p', 'pn-det-estado' + (e.clase === 'pn-ok' ? ' pn-ok' : ''), e.texto + (e.quien ? '. ' + e.quien + '.' : '.')));
  const seccion = (titulo) => { const s = crear('section', 'pn-det-sec'); s.append(crear('h3', '', titulo)); cuerpo.append(s); return s; };
  const ficha = (s, filas) => {
    const dl = crear('dl', 'pn-ficha');
    filas.forEach(([k, v]) => dl.append(crear('dt', '', k), crear('dd', '', String(v))));
    s.append(dl);
  };
  ficha(seccion('Tareas'), [['Realizadas', `${t.realizadas} de ${t.total} (${p.avance} %)`], ['Por revisar', t.porRevisar], ['Por corregir', t.porCorregir],
    ['Aprobadas', t.aprobadas], ['No aplican', t.noAplican], ['Fotos', p.fotos]]);
  const j = seccion('Jornadas');
  if (!p.jornadas.length) j.append(crear('p', 'pn-nada', 'Todavía nadie ha trabajado en esta pauta.'));
  else {
    const ul = crear('ul', 'pn-hist');
    p.jornadas.slice().reverse().forEach((x2) => {
      const faltan = terFaltan(x2);
      const li = crear('li');
      li.append(crear('span', 'pn-fecha-h', terFecha(x2.fecha)), crear('strong', '', plNoms(x2.personas)),
        crear('span', 'pn-quien' + (faltan.length ? ' ter-falta' : ''), faltan.length ? 'Falta el reporte de ' + plNoms(faltan) : 'Todos reportaron'));
      ul.append(li);
    });
    j.append(ul);
  }
  const ent = Date.parse(p.informe.entregado);
  ficha(seccion('Informe'), [['N° Doc.', p.informe.numero || 'Sin asignar'],
    ['Entregado', Number.isFinite(ent) ? new Date(ent).toLocaleDateString('es-CL', { day: 'numeric', month: 'short', year: 'numeric' }) : 'Todavía no'],
    ['Factura', p.informe.factura || 'Sin facturar']]);
  const dlg = $('#dlgTerreno');
  if (!dlg.open) dlg.showModal();
  cuerpo.scrollTop = 0;
}

// ---- En la página de un proyecto en ejecución (ejecucion.js) ----
const terDe = (req) => (ter.datos && req ? ter.datos.proyectos.filter((p) => terReq(p) === String(req)) : []);
// En un contrato, los ciclos abiertos y el último cerrado
function terVisiblesDe(req) {
  const todos = terDe(req);
  const cerrado = (p) => p.etapa === 'facturada' || p.etapa === 'cerrada';
  const ciclos = todos.filter((p) => p.contrato).sort((a, b) => b.mes.localeCompare(a.mes));
  const ultimo = ciclos.find(cerrado);
  return todos.filter((p) => !p.contrato).concat(ciclos.filter((p) => !cerrado(p) || p === ultimo));
}
// La lee una vez por sesión si nadie abrió la vista, y repinta la página del proyecto
function terPedirPara(clave) {
  if (ter.leido || ter.leyendo || !rc.dir) return;
  terCargar().then(() => {
    if (ter.datos && !$('#vistaEjecucion').hidden && ej.clave === clave && !document.querySelector('dialog[open]')) ejPintar();
  });
}

// ---- Las jornadas reales en la Planificación semanal (planificacion.js) ----
/* De la semana a la vista, hasta hoy: { dia, si, extra, falta }, cada uno con [persona, clave del proyecto].
   si: fue como estaba planificado; extra: trabajó sin estar planificado; falta: estaba planificado y la app no tiene nada
   suyo ese día (solo días pasados, y solo proyectos con trabajo abierto en la app o con alguna jornada esa semana: en los
   demás la app no se usa). */
function terJornadas(m, dias) {
  const proys = (ter.datos && ter.datos.proyectos) || [];
  const isos = new Set(dias.map((d) => d.iso));
  const real = new Set(), usan = new Set();
  proys.forEach((p) => {
    const n = terReq(p);
    if (!n) return;
    const c = m.canon('req:' + n);
    if (p.etapa === 'terreno' || p.etapa === 'por-revisar') usan.add(c);
    p.jornadas.forEach((j) => { if (isos.has(j.fecha)) { usan.add(c); j.personas.forEach((per) => real.add(j.fecha + '|' + per + '|' + c)); } });
  });
  return dias.filter((d) => d.hoy || d.pasado).map((d) => {
    const plan = new Set();
    m.personas.forEach((per) => (m.porPersona.get(d.iso + '|' + per) || []).forEach((c) => { if (usan.has(c)) plan.add(per + '|' + c); }));
    const fue = [...real].filter((k) => k.startsWith(d.iso + '|')).map((k) => k.slice(d.iso.length + 1));
    const par = (k) => { const i = k.indexOf('|'); return [k.slice(0, i), k.slice(i + 1)]; };
    return { dia: d, si: fue.filter((k) => plan.has(k)).map(par), extra: fue.filter((k) => !plan.has(k)).map(par),
      falta: d.pasado ? [...plan].filter((k) => !fue.includes(k)).map(par) : [] };
  }).filter((x) => x.si.length || x.extra.length || x.falta.length);
}
function terPanelJornadas(m, dias) {
  if (!ter.leido && !ter.leyendo && rc.dir) terCargar();      // al llegar repinta la semana
  const lista = terJornadas(m, dias);
  if (!lista.length) return null;
  const suma = (k) => lista.reduce((a, x) => a + x[k].length, 0);
  const extra = suma('extra'), falta = suma('falta');
  const det = plPlegable('terreno', 'Jornadas en terreno', [pl(suma('si') + extra, 'jornada', 'jornadas'), extra ? extra + ' sin planificar' : '',
    falta ? falta + ' sin registro' : ''].filter(Boolean).join(' · '));
  det.id = 'plTerreno';
  det.append(lineaInfo('ter-jor-pista', 'Lo planificado frente a lo registrado en la Pauta de terreno', 'Una jornada es una persona que ese día subió fotos o su reporte. «Sin registro»: estaba planificada y la app no tiene nada suyo ese día; solo se mira en los proyectos que usan la app.', 'Qué es una jornada'));
  const ul = crear('ul', 'ter-jor');
  lista.forEach((x) => {
    const li = crear('li');
    li.dataset.iso = x.dia.iso;
    li.append(crear('b', 'ter-jor-dia', x.dia.corto + ' ' + x.dia.fecha.getDate()));
    const w = crear('span', 'ter-jor-chips');
    [['si', '', 'pn-ok'], ['extra', 'sin planificar', ''], ['falta', 'sin registro', 'pn-mal']].forEach(([k, txt, clase]) => x[k].forEach(([per, c]) => {
      const n = plReqDe(c) || (m.proyectos.get(c) || {}).req;
      const chip = crear('span', 'pn-estado ter-jor-chip' + (clase ? ' ' + clase : ''));
      chip.dataset.tipo = k;
      chip.append(crear('b', '', plNomCorto(per)), ' ', conFicha(n, terTituloDe(m, c, n)), txt ? ' · ' + txt : '');
      w.append(chip);
    }));
    li.append(w);
    ul.append(li);
  });
  det.append(ul);
  return det;
}
// Un proyecto que nadie planificó puede no estar en la semana: su nombre sale de la app
function terTituloDe(m, c, n) {
  if (m.proyectos.has(c)) return m.titulo(c);
  const p = terDe(n)[0];
  return p ? terNombre(p) : m.titulo(c);
}

$('#terModos').addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (b) terModo(b.dataset.modo);
});
// (+): crear un proyecto se hace en la oficina, con su cuenta
$('#terNuevo').addEventListener('click', () => terModo('oficina', 'nuevo'));
// Un clic la abre aquí; con Ctrl, Shift o el botón del medio sigue siendo un enlace a otra pestaña
$('#dlgTerAbrir').addEventListener('click', (e) => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  const p = ter.datos && ter.datos.proyectos.find((x) => x.clave === e.currentTarget.dataset.clave);
  if (!p) return;
  e.preventDefault();
  $('#dlgTerreno').close();
  abrir('terreno');
  if (!$('#vistaTerreno').hidden) terModo('oficina', p);
});
$('#terCuerpo').addEventListener('click', (e) => {
  const k = e.target.closest('.pn-kpi');
  if (k) {
    ter.filtro = k.dataset.filtro;
    terPintar();
    const b = document.querySelector('#terCuerpo .pn-kpi[aria-pressed="true"]');
    if (b) b.focus();
    return;
  }
  const f = e.target.closest('.pn-abre');
  if (f) terDetalle(f.dataset.clave);
});
