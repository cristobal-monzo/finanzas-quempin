'use strict';
// ---- Pañol (2026-12-04): espejo de solo lectura del Pañol QUEMPIN -------------------------------------------------
// El Pañol vive en Cloudflare (repo «Pañol QUEMPIN»): los maestros sacan y devuelven herramientas desde su celular con
// un PIN, sin cuenta M365. El procesador copia su estado a publicado/panol.json (Sistema Intercambio/panol.py) y esta
// vista lo muestra: lo que está fuera por proyecto, lo atrasado, el inventario y los últimos movimientos. No escribe
// nada: se registra en el Pañol («Abrir el Pañol»). Detalle: docs/panol.md.
// Fotos (2026-12-04, pedido del usuario): el procesador las deja en publicado/panol-fotos/; cada fila lleva una
// miniatura y un clic abre el desglose del ítem (fotos en grande, ficha, dónde está y su historial).
const PN_DIA = 86400000;
const pn = { datos: null, generado: '', leido: 0, leyendo: null, filtro: 'fuera', tipo: 'todo', buscar: '', fotos: new Map() };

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
    // Lo que pasa, en una línea; cómo se resuelve, en su ⓘ (regla del usuario: sin párrafos que expliquen en pantalla)
    cuerpo.append(lineaInfo('pn-buzon', `${r.buzon} caso${r.buzon === 1 ? '' : 's'} del buzón del Pañol ${r.buzon === 1 ? 'espera' : 'esperan'} registro en el PC.`,
      'Se registran en el PC, con «procesa el buzón del pañol» en Claude Code.', 'Cómo se registra el buzón del Pañol'));
  }
  if (pn.filtro === 'inventario') pnInventario(cuerpo, d, r);
  else pnListaFuera(cuerpo, pn.filtro === 'atrasadas' ? r.fuera.filter((p) => p.atrasado) : r.fuera, pn.filtro === 'atrasadas');
  pnMovimientos(cuerpo, d);
}

// Una foto de publicado/panol-fotos/ como dirección para <img> (null si no está: el teléfono no las tiene)
function pnFoto(archivo) {
  if (!archivo || !rc.dir) return Promise.resolve(null);
  if (!pn.fotos.has(archivo)) {
    pn.fotos.set(archivo, (async () => {
      if (nbPorSharepoint()) return URL.createObjectURL(await gxBajarRuta('publicado/panol-fotos/' + archivo));
      const dir = await (await rcSub(rc.dir, 'publicado')).getDirectoryHandle('panol-fotos');
      const f = await (await dir.getFileHandle(archivo)).getFile();
      return URL.createObjectURL(f);
    })().catch(() => { pn.fotos.delete(archivo); return null; }));
  }
  return pn.fotos.get(archivo);
}
// La miniatura de una fila: la primera foto del ítem o, sin foto, su icono
function pnMini(item) {
  const m = crear('span', 'pn-mini');
  m.setAttribute('aria-hidden', 'true');
  m.append(icono('panol', 24));
  const archivo = item && (item.fotos || [])[0];
  if (archivo) pnFoto(archivo).then((url) => {
    if (!url) return;
    const img = crear('img');
    img.alt = ''; img.src = url;
    m.replaceChildren(img);
    m.classList.add('con-foto');
  });
  return m;
}
// Una fila que abre el desglose: miniatura, qué es, el detalle y su estado
function pnFila(codigo, nombre, item, detalle, estado, clase) {
  const li = crear('li');
  const b = crear('button', 'pn-fila pn-abre' + (clase ? ' ' + clase : ''));
  b.type = 'button'; b.dataset.codigo = codigo;
  b.setAttribute('aria-label', `${nombre} (${codigo}): ver el detalle`);
  const a = crear('span', 'pn-que');
  a.append(crear('strong', '', nombre), crear('span', 'pn-cod', codigo));
  b.append(pnMini(item), a, crear('span', 'pn-quien', detalle), estado);
  li.append(b);
  return li;
}
const pnItem = (codigo) => ((pn.datos && pn.datos.items) || []).find((i) => i.codigo === codigo) || null;
/* El proyecto de una salida (2026-12-09, pedido del usuario: nombre, TAG y quién la sacó). El Pañol solo guarda el N°;
   el nombre y el TAG salen de lo que el Portal ya leyó: el apodo del AF (nombre visible), si no el título de la
   Planilla o del cruce, y por último el que mandó el Pañol. El TAG, del cruce o de la ficha del AF con ese N°. */
function pnProyecto(p) {
  const n = rcNum(p.proyecto);
  if (!n) return { n: '', tag: '', nombre: '' };
  const d = rc.datos || {};
  const c = (d.cruce || []).find((x) => rcNum(x && x.req) === n) || null;
  const f = (d.af || []).find((x) => x && rcNum(x.req) === n && texto(x.tag)) || null;
  const r = (d.requerimientos || []).find((x) => x && rcNum(x.numero) === n) || null;
  const tag = texto(c && c.tag) || texto(f && f.tag);
  const nombre = apodoDe(n, tag) || texto(r && r.titulo) || texto(c && c.titulo) || texto(p.proyectoNombre);
  return { n: String(n), tag: tag.toUpperCase(), nombre };
}
const pnProyectoTexto = (p) => { const x = pnProyecto(p); return [`N° ${x.n || p.proyecto}`, x.tag, x.nombre].filter(Boolean).join(' · '); };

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
    const x = pnProyecto(grupos.get(k).find((p) => p.proyectoNombre) || grupos.get(k)[0]);
    const h = k ? ponerConFicha(crear('h3'), x.n || k, [x.tag, x.nombre].filter(Boolean).join(' · ')) : crear('h3', '', 'Uso en taller');
    h.append(crear('span', 'pn-cuenta', String(grupos.get(k).length)));
    g.append(h);
    const ul = crear('ul', 'pn-lista');
    for (const p of grupos.get(k)) {
      const c = crear('span', p.atrasado ? 'pn-estado pn-mal' : 'pn-estado', p.atrasado ? `Atrasada · venció el ${pnFecha(p.vence)}` : `Vuelve el ${pnFecha(p.vence)}`);
      ul.append(pnFila(p.codigo, p.nombre, pnItem(p.codigo), `La sacó ${p.persona || '—'} · ${pnHace(p.dias)}`, c, p.atrasado ? 'pn-atrasada' : ''));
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
    const det = [[i.marca, i.modelo].filter(Boolean).join(' '), i.serie ? 'S/N ' + i.serie : '', i.caracteristicas].filter(Boolean).join(' · ');
    const e = pnEstado(i, fueraDe.get(i.codigo));
    ul.append(pnFila(i.codigo, i.nombre, i, det || '—', crear('span', 'pn-estado' + (e.clase ? ' ' + e.clase : ''), e.corto)));
  }
}
// Dónde está un ítem: corto (la fila) y largo (el desglose)
function pnEstado(i, p) {
  if (i.baja) return { clase: 'pn-mal', corto: 'De baja', largo: 'Dado de baja: ya no se presta.' };
  if (i.tipo === 'material') {
    const st = `${pnNum(i.stock)} ${i.unidad || ''}`.trim();
    return { clase: Number(i.stock) > 0 ? 'pn-ok' : 'pn-mal', corto: 'Stock ' + st, largo: Number(i.stock) > 0 ? `Quedan ${st} en el pañol.` : 'Sin stock en el pañol.' };
  }
  if (p) {
    const x = pnProyecto(p);
    const donde = p.proyecto ? `en el ${pnProyectoTexto(p)}` : 'para uso en taller';
    return { clase: p.atrasado ? 'pn-mal' : '', corto: `Fuera · ${p.persona}${p.proyecto ? ' · N° ' + (x.n || p.proyecto) + (x.tag ? ' · ' + x.tag : '') : ''}`,
      largo: `La tiene ${p.persona}, ${donde}. Salió el ${pnFecha(p.salida)} (${pnHace(p.dias)}); ${p.atrasado ? 'venció el ' + pnFecha(p.vence) + ': atrasada.' : 'vuelve el ' + pnFecha(p.vence) + '.'}` };
  }
  return { clase: 'pn-ok', corto: 'En el pañol', largo: 'Está en el pañol.' };
}

// ---- El desglose de un ítem: fotos en grande, la ficha completa, dónde está y su historial ----
function pnDetalle(codigo) {
  const d = pn.datos;
  const i = pnItem(codigo);
  if (!d || !i) return;
  const dlg = $('#dlgPanol'), cuerpo = $('#dlgPnCuerpo');
  $('#dlgPnTit').textContent = i.nombre;
  const url = (/^https:\/\//.test(d.url || '') ? d.url : 'https://panol-quempin.panol-quempin.workers.dev/');
  $('#dlgPnAbrir').href = url + '#' + encodeURIComponent(i.codigo);
  cuerpo.replaceChildren();
  cuerpo.append(crear('p', 'pn-det-sub', [i.codigo, i.tipo === 'material' ? 'Material' : 'Herramienta', i.creado ? 'en el inventario desde el ' + pnFecha(i.creado) : ''].filter(Boolean).join(' · ')));
  // Fotos: una grande y, si hay más, sus miniaturas para cambiarla
  const fotos = i.fotos || [];
  const gal = crear('div', 'pn-galeria');
  const grande = crear('div', 'pn-grande');
  gal.append(grande);
  if (!fotos.length) grande.append(crear('p', 'pn-sin-foto', 'Sin foto en el Pañol.'));
  else {
    const mostrar = (n) => {
      pnFoto(fotos[n]).then((src) => {
        if (!src) { grande.replaceChildren(crear('p', 'pn-sin-foto', rc.dir && !mv.activo ? 'La foto todavía no llega a la carpeta.' : 'Las fotos se ven en el computador, con la carpeta del equipo conectada.')); return; }
        const img = crear('img');
        img.src = src; img.alt = `Foto ${n + 1} de ${fotos.length}: ${i.nombre}`;
        grande.replaceChildren(img);
      });
      tiras.querySelectorAll('button').forEach((b, k) => b.setAttribute('aria-pressed', String(k === n)));
    };
    const tiras = crear('div', 'pn-tiras');
    if (fotos.length > 1) {
      fotos.forEach((f, n) => {
        const b = crear('button', 'pn-tira');
        b.type = 'button'; b.setAttribute('aria-label', `Ver la foto ${n + 1}`);
        pnFoto(f).then((src) => { if (src) { const img = crear('img'); img.alt = ''; img.src = src; b.replaceChildren(img); } else b.textContent = String(n + 1); });
        b.addEventListener('click', () => mostrar(n));
        tiras.append(b);
      });
      gal.append(tiras);
    }
    mostrar(0);
  }
  // En el computador, la foto a la izquierda y lo demás a la derecha (portal.css); en el teléfono, uno bajo otro
  const arriba = crear('div', 'pn-det-arriba'), info = crear('div', 'pn-det-info');
  arriba.append(gal, info);
  cuerpo.append(arriba);
  // Dónde está
  const p = pnFuera(d, Date.now()).find((x) => x.codigo === i.codigo);
  const e = pnEstado(i, p);
  info.append(crear('p', 'pn-det-estado' + (e.clase ? ' ' + e.clase : ''), e.largo));
  // La ficha: solo lo que tiene datos
  const ficha = [['Marca', i.marca], ['Modelo', i.modelo], ['N° de serie', i.serie], ['Características', i.caracteristicas],
    ['Unidad', i.tipo === 'material' ? i.unidad : ''], ['Stock', i.tipo === 'material' ? `${pnNum(i.stock)} ${i.unidad || ''}`.trim() : '']].filter(([, v]) => texto(v));
  const sec = crear('section', 'pn-det-sec');
  sec.append(crear('h3', '', 'Ficha'));
  if (ficha.length) {
    const dl = crear('dl', 'pn-ficha');
    for (const [k, v] of ficha) dl.append(crear('dt', '', k), crear('dd', '', texto(v)));
    sec.append(dl);
  } else sec.append(crear('p', 'pn-nada', 'La ficha no tiene más datos. Se completan en el Pañol.'));
  info.append(sec);
  info.append(pnQr(i));
  // Su historial (los últimos 90 días que publica el Pañol)
  const movs = (d.movimientos || []).filter((m) => m.codigo === i.codigo);
  const h = crear('section', 'pn-det-sec');
  h.append(crear('h3', '', 'Movimientos'));
  if (!movs.length) h.append(crear('p', 'pn-nada', 'Sin movimientos en los últimos 90 días.'));
  else {
    const ul = crear('ul', 'pn-hist');
    for (const m of movs.slice(0, 30)) {
      const extra = [m.persona, m.proyecto ? 'N° ' + m.proyecto : '', m.tipo === 'ingreso' || (m.tipo === 'salida' && i.tipo === 'material') ? `${pnNum(m.cantidad)} ${i.unidad || ''}`.trim() : '', m.nota].filter(Boolean).join(' · ');
      const li = crear('li');
      li.append(crear('span', 'pn-fecha-h', pnFecha(m.fecha)), crear('strong', '', PN_TIPOS[m.tipo] || m.tipo), crear('span', 'pn-quien', extra));
      ul.append(li);
    }
    h.append(ul);
  }
  cuerpo.append(h);
  if (!dlg.open) dlg.showModal();
  cuerpo.scrollTop = 0;
}

// El QR del ítem (2026-12-09, pedido del usuario): el mismo que la etiqueta pegada en la caja. El Pañol lo arma así en
// sus etiquetas (Pañol QUEMPIN/public/app.js, qrSvg): solo el código, alfanumérico, corrección H. Mismo dato y misma
// corrección = la misma matriz de módulos; aquí se dibuja con createElementNS, en blanco con 4 módulos
// de margen para que un celular lo lea también en modo oscuro.
const PN_QR_MARGEN = 4;
function pnQrSvg(codigo, margen = PN_QR_MARGEN) {
  if (!window.qrcode || !/^[HM]-\d{4,5}$/.test(codigo || '')) return null;
  const q = window.qrcode(0, 'H');
  q.addData(codigo, 'Alphanumeric');
  q.make();
  const n = q.getModuleCount(), lado = n + 2 * margen, ns = 'http://www.w3.org/2000/svg';
  let d = '';
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x)) d += `M${x + margen} ${y + margen}h1v1h-1z`;
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${lado} ${lado}`);
  svg.setAttribute('shape-rendering', 'crispEdges');
  const fondo = document.createElementNS(ns, 'rect');
  fondo.setAttribute('width', lado); fondo.setAttribute('height', lado); fondo.setAttribute('fill', '#fff');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', d); path.setAttribute('fill', '#000');
  svg.append(fondo, path);
  return svg;
}
function pnQr(i) {
  const sec = crear('section', 'pn-det-sec pn-qr-sec');
  sec.append(crear('h3', '', 'Etiqueta QR'));
  const svg = pnQrSvg(i.codigo);
  if (!svg) { sec.append(crear('p', 'pn-nada', 'No se pudo dibujar el QR. Se imprime en el Pañol, pestaña Etiquetas.')); return sec; }
  svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', 'QR de ' + i.codigo);
  const fig = crear('figure', 'pn-qr');
  fig.append(svg, crear('figcaption', '', i.codigo));
  sec.append(fig);
  // Imprimir (2026-12-09, pedido del usuario): los tres tamaños de las etiquetas del Pañol, una etiqueta por vez
  const fila = crear('div', 'pn-qr-imp');
  const lab = crear('label', 'pn-qr-tam');
  const sel = crear('select');
  sel.id = 'pnQrTamano';
  for (const [k, t] of Object.entries(PN_TAMANOS)) { const o = crear('option', '', t.texto); o.value = k; sel.append(o); }
  let guardado = '';
  try { guardado = localStorage.getItem(LS.pnTamano) || ''; } catch (e) { /* sin almacenamiento */ }
  sel.value = PN_TAMANOS[guardado] ? guardado : 'mediana';
  sel.addEventListener('change', () => { try { localStorage.setItem(LS.pnTamano, sel.value); } catch (e) { /* solo esta visita */ } });
  lab.append(crear('span', '', 'Tamaño'), sel);
  const b = crear('button', 'cx-enlace pn-qr-imprimir', 'Imprimir');
  b.type = 'button';
  b.addEventListener('click', () => pnImprimirQr(i, sel.value));
  fila.append(lab, b);
  sec.append(fila);
  return sec;
}

// Los mismos tamaños que la pestaña Etiquetas del Pañol (Pañol QUEMPIN/public/app.js, TAMANOS y estilo.css). El QR en
// papel va sin margen propio, como allá: el papel blanco alrededor hace de margen.
const PN_TAMANOS = {
  chica: { texto: 'Chica · 2,5 cm · hasta ~40 cm' },
  mediana: { texto: 'Mediana · 8 cm · hasta ~1,2 m' },
  grande: { texto: 'Grande · 18 cm · hasta ~3 m' }
};
function pnImprimirQr(i, tam) {
  const hoja = $('#pnHoja');
  const svg = pnQrSvg(i.codigo, 0);
  if (!hoja || !svg || !PN_TAMANOS[tam]) return;
  const etq = crear('div', 'pn-etq');
  const txt = crear('div');
  txt.append(crear('b', '', i.codigo), crear('span', '', i.nombre || ''));
  const mm = [i.marca, i.modelo].filter(texto).join(' ');
  if (mm) txt.append(crear('small', '', mm));
  txt.append(crear('small', '', 'QUEMPIN · Pañol'));
  etq.append(svg, txt);
  hoja.className = 'pn-hoja ' + tam;
  hoja.replaceChildren(etq);
  const titulo = document.title;
  document.title = 'Etiqueta ' + i.codigo;
  document.body.classList.add('pn-imprimiendo');
  const fin = () => {
    document.body.classList.remove('pn-imprimiendo');
    document.title = titulo;
    hoja.replaceChildren();
    window.removeEventListener('afterprint', fin);
  };
  window.addEventListener('afterprint', fin);
  window.print();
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
  const f = e.target.closest('.pn-abre');
  if (f) { pnDetalle(f.dataset.codigo); return; }
  const t = e.target.closest('.pn-tipo');
  if (t) { pn.tipo = t.dataset.tipo; pnPintar(); const q = $('#pnBuscar'); if (q) q.focus(); }
});
