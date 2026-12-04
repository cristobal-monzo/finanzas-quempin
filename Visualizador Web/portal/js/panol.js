'use strict';
// ---- Pañol (2026-12-04): espejo de solo lectura del Pañol QUEMPIN -------------------------------------------------
// El Pañol vive en Cloudflare (repo «Pañol QUEMPIN»): los maestros sacan y devuelven herramientas desde su celular con
// un PIN, sin cuenta M365. El procesador copia su estado a publicado/panol.json (Sistema Intercambio/panol.py) y esta
// vista lo muestra: lo que está fuera por proyecto, lo atrasado, el inventario y los últimos movimientos. No escribe
// nada: se registra en el Pañol («Abrir el Pañol»). Detalle: docs/panol.md.
const PN_DIA = 86400000;
const pn = { datos: null, generado: '', leido: 0, leyendo: null, filtro: 'fuera', tipo: 'todo', buscar: '' };

function pnAlMostrar() {
  if (!rc.leyendo && (!rc.dir || !rc.leido || Date.now() - rc.leido > RC_RELEER_SEG * 1000)) rcCargar();   // al terminar llama a pnAlRecorrido
  else if (rc.dir) pnCargar();
  pnPintar();
}
function pnAlRecorrido() {
  if (!$('#vistaPanol').hidden && rc.dir) pnCargar();
}
function pnCargar() {
  if (pn.leyendo) return pn.leyendo;
  const dir = rc.dir;
  if (!dir) return Promise.resolve();
  pn.leyendo = (async () => {
    const sobre = await rcJson(await rcSub(dir, 'publicado'), 'panol.json');
    pn.datos = sobre && sobre.datos && Array.isArray(sobre.datos.items) ? sobre.datos : null;
    pn.generado = sobre ? texto(sobre.generado) : '';
    pn.leido = Date.now();
  })().catch((e) => { console.error(e); }).then(() => { pn.leyendo = null; pnPintar(); });
  return pn.leyendo;
}

// Lo que se calcula con la fecha de hoy (el procesador no lo publica, para no reescribir el archivo cada día)
function pnFuera(d, ahora) {
  return (d.fuera || []).map((p) => {
    const salida = Date.parse(p.salida), vence = Date.parse(p.vence);
    return { ...p, dias: Number.isFinite(salida) ? Math.max(0, Math.floor((ahora - salida) / PN_DIA)) : 0,
      atrasado: Number.isFinite(vence) && ahora > vence };
  }).sort((a, b) => (b.atrasado - a.atrasado) || (Date.parse(a.vence) - Date.parse(b.vence)));
}
function pnResumen(d, ahora) {
  const fuera = pnFuera(d, ahora);
  const herr = (d.items || []).filter((i) => i.tipo === 'herramienta' && !i.baja);
  return { fuera, enTaller: Math.max(0, herr.length - fuera.length), atrasadas: fuera.filter((p) => p.atrasado).length,
    buzon: Number(d.buzonPendientes) || 0 };
}
const pnFecha = (iso) => { const t = Date.parse(iso); return Number.isFinite(t) ? new Date(t).toLocaleDateString('es-CL', { day: 'numeric', month: 'short' }) : ''; };
const pnNum = (x) => Number(x || 0).toLocaleString('es-CL', { maximumFractionDigits: 2 });
const pnHace = (d) => (d < 1 ? 'hoy' : d === 1 ? 'hace 1 día' : `hace ${d} días`);

function pnPintar() {
  const cuerpo = $('#pnCuerpo');
  if (!cuerpo) return;
  const d = pn.datos;
  const url = (d && /^https:\/\//.test(d.url || '')) ? d.url : 'https://panol-quempin.panol-quempin.workers.dev/';
  $('#pnAbrir').href = url;
  $('#pnAlDia').textContent = pn.generado ? 'datos del ' + new Date(pn.generado).toLocaleString('es-CL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  cuerpo.replaceChildren();
  if (!d) {
    const v = crear('div', 'pn-vacio');
    v.append(crear('p', '', rc.dir || rc.leyendo ? (rc.leyendo || pn.leyendo ? 'Leyendo el Pañol…' : 'Todavía no hay datos del Pañol: llegan con la vuelta del procesador (cada 5 minutos).')
      : 'Conecta la carpeta del equipo para ver el Pañol, o ábrelo directamente.'));
    cuerpo.append(v);
    return;
  }
  const r = pnResumen(d, Date.now());
  // Cifras que filtran la lista de abajo
  const kpis = crear('div', 'pn-kpis');
  const kpi = (id, n, nombre, nivel) => {
    const b = crear('button', 'rc-kpi pn-kpi');
    b.type = 'button'; b.dataset.filtro = id;
    if (nivel) b.dataset.nivel = nivel;
    b.setAttribute('aria-pressed', String(pn.filtro === id));
    b.append(crear('span', 'rc-kpi-n', String(n)), crear('span', 'pn-kpi-t', nombre));
    return b;
  };
  kpis.append(kpi('fuera', r.fuera.length, 'Fuera del pañol'), kpi('atrasadas', r.atrasadas, 'Atrasadas', r.atrasadas ? 'bad' : ''),
    kpi('inventario', (d.items || []).filter((i) => !i.baja).length, 'En el inventario'));
  cuerpo.append(kpis);
  if (r.buzon) {
    const b = crear('p', 'pn-buzon');
    b.textContent = `${r.buzon} caso${r.buzon === 1 ? '' : 's'} del buzón del Pañol esperan registro en el PC («procesa el buzón del pañol» en Claude Code).`;
    cuerpo.append(b);
  }
  if (pn.filtro === 'inventario') pnInventario(cuerpo, d, r);
  else pnListaFuera(cuerpo, pn.filtro === 'atrasadas' ? r.fuera.filter((p) => p.atrasado) : r.fuera, pn.filtro === 'atrasadas');
  pnMovimientos(cuerpo, d);
}

// Lo que está fuera, por proyecto (N° de la Planilla); «Uso en taller» al final
function pnListaFuera(cuerpo, lista, soloAtrasadas) {
  const sec = crear('section', 'pn-sec');
  sec.append(crear('h2', '', soloAtrasadas ? 'Atrasadas' : 'Fuera del pañol, por proyecto'));
  if (!lista.length) { sec.append(crear('p', 'pn-nada', soloAtrasadas ? 'Ninguna herramienta atrasada.' : 'Todas las herramientas están en el pañol.')); cuerpo.append(sec); return; }
  const grupos = new Map();
  for (const p of lista) {
    const k = p.proyecto || '';
    if (!grupos.has(k)) grupos.set(k, []);
    grupos.get(k).push(p);
  }
  const claves = [...grupos.keys()].sort((a, b) => (a === '') - (b === '') || Number(b) - Number(a));
  for (const k of claves) {
    const g = crear('div', 'pn-grupo');
    const nombre = grupos.get(k).find((p) => p.proyectoNombre);
    const h = crear('h3', '', k ? `N° ${k}${nombre ? ' · ' + nombre.proyectoNombre : ''}` : 'Uso en taller');
    h.append(crear('span', 'pn-cuenta', String(grupos.get(k).length)));
    g.append(h);
    const ul = crear('ul', 'pn-lista');
    for (const p of grupos.get(k)) {
      const li = crear('li', p.atrasado ? 'pn-fila pn-atrasada' : 'pn-fila');
      const a = crear('div', 'pn-que');
      a.append(crear('strong', '', p.nombre), crear('span', 'pn-cod', p.codigo));
      const b = crear('div', 'pn-quien', `${p.persona} · ${pnHace(p.dias)}`);
      const c = crear('span', p.atrasado ? 'pn-estado pn-mal' : 'pn-estado', p.atrasado ? `Atrasada · venció el ${pnFecha(p.vence)}` : `Vuelve el ${pnFecha(p.vence)}`);
      li.append(a, b, c);
      ul.append(li);
    }
    g.append(ul);
    sec.append(g);
  }
  cuerpo.append(sec);
}

function pnInventario(cuerpo, d, r) {
  const sec = crear('section', 'pn-sec');
  sec.append(crear('h2', '', 'Inventario'));
  const barra = crear('div', 'pn-barra');
  const q = crear('input', 'pn-buscar');
  q.type = 'search'; q.id = 'pnBuscar'; q.placeholder = 'Buscar por nombre, marca, modelo o código'; q.value = pn.buscar;
  q.setAttribute('aria-label', 'Buscar en el inventario');
  q.addEventListener('input', () => { pn.buscar = q.value; pnPintarInventario(ul, d, r); });
  const tipos = crear('div', 'pn-tipos');
  for (const [id, t] of [['todo', 'Todo'], ['herramienta', 'Herramientas'], ['material', 'Materiales']]) {
    const b = crear('button', 'pn-tipo', t);
    b.type = 'button'; b.dataset.tipo = id; b.setAttribute('aria-pressed', String(pn.tipo === id));
    tipos.append(b);
  }
  barra.append(q, tipos);
  const ul = crear('ul', 'pn-lista');
  sec.append(barra, ul);
  cuerpo.append(sec);
  pnPintarInventario(ul, d, r);
}
function pnPintarInventario(ul, d, r) {
  const fueraDe = new Map(r.fuera.map((p) => [p.codigo, p]));
  const q = norm(pn.buscar).trim();
  const lista = (d.items || []).filter((i) => (pn.tipo === 'todo' || i.tipo === pn.tipo)
    && (!q || norm(`${i.codigo} ${i.nombre} ${i.marca} ${i.modelo} ${i.serie} ${i.caracteristicas}`).includes(q)));
  ul.replaceChildren();
  if (!lista.length) { ul.append(crear('li', 'pn-nada', 'Sin resultados.')); return; }
  for (const i of lista) {
    const li = crear('li', 'pn-fila');
    const a = crear('div', 'pn-que');
    a.append(crear('strong', '', i.nombre), crear('span', 'pn-cod', i.codigo));
    const det = [[i.marca, i.modelo].filter(Boolean).join(' '), i.serie ? 'S/N ' + i.serie : '', i.caracteristicas].filter(Boolean).join(' · ');
    const b = crear('div', 'pn-quien', det || '—');
    const p = fueraDe.get(i.codigo);
    let est;
    if (i.baja) est = crear('span', 'pn-estado pn-mal', 'De baja');
    else if (i.tipo === 'material') est = crear('span', Number(i.stock) > 0 ? 'pn-estado pn-ok' : 'pn-estado pn-mal', `Stock ${pnNum(i.stock)} ${i.unidad || ''}`.trim());
    else if (p) est = crear('span', p.atrasado ? 'pn-estado pn-mal' : 'pn-estado', `Fuera · ${p.persona}${p.proyecto ? ' · N° ' + p.proyecto : ''}`);
    else est = crear('span', 'pn-estado pn-ok', 'En el pañol');
    li.append(a, b, est);
    ul.append(li);
  }
}

const PN_TIPOS = { salida: 'Salida', devolucion: 'Devolución', extension: 'Plazo extendido', alta: 'Alta', ingreso: 'Entrada de material', edicion: 'Ficha editada' };
function pnMovimientos(cuerpo, d) {
  const movs = (d.movimientos || []).slice(0, 40);
  if (!movs.length) return;
  const det = crear('details', 'pn-sec pn-movs');
  det.append(crear('summary', '', 'Últimos movimientos'));
  const ul = crear('ul', 'pn-lista');
  for (const m of movs) {
    const li = crear('li', 'pn-fila');
    const a = crear('div', 'pn-que');
    a.append(crear('strong', '', `${PN_TIPOS[m.tipo] || m.tipo} · ${m.nombre || m.codigo}`), crear('span', 'pn-cod', m.codigo));
    const extra = [m.persona, m.proyecto ? 'N° ' + m.proyecto : '', m.tipo === 'ingreso' || (m.tipo === 'salida' && m.codigo.startsWith('M-')) ? pnNum(m.cantidad) : '', m.nota].filter(Boolean).join(' · ');
    li.append(a, crear('div', 'pn-quien', extra), crear('span', 'pn-estado pn-fecha', pnFecha(m.fecha)));
    ul.append(li);
  }
  det.append(ul);
  cuerpo.append(det);
}

$('#pnCuerpo').addEventListener('click', (e) => {
  const k = e.target.closest('.pn-kpi');
  if (k) { pn.filtro = k.dataset.filtro; pnPintar(); return; }
  const t = e.target.closest('.pn-tipo');
  if (t) { pn.tipo = t.dataset.tipo; pnPintar(); const q = $('#pnBuscar'); if (q) q.focus(); }
});
