'use strict';
// ---- Uso del Portal (2026-12-18, opción B del usuario; solo administradores) ---------------------------------------
// Pedido del usuario: saber qué sirve y dónde se traba el equipo, para mejorar el Portal con datos. Eligió de 6 maquetas
// la B («Lo que hay que arreglar») como entrada y la C (diálogos abiertos y terminados) y la D (mapa de clics sobre la
// pantalla) como detalle. Lee publicado/uso-portal-resumen.json (Sistema Intercambio/uso_portal.py, una vez por hora);
// los problemas vienen ya escritos y ordenados, los mismos que lee la revisión semanal. Lo que se anota: js/uso.js.
// Detalle: docs/uso-portal.md.
const UP_DIALOGOS = 8;
const UP_MAPA_ESPERA_MS = 15000;
const UP_MAPA_REPINTAR_MS = 1500;
const UP_MAPA_JUNTOS = 3;           // más coincidencias que esto (filas de una lista): se marca la lista entera
const up = { datos: null, generado: '', leyendo: null, mapa: null };

function upAlMostrar() {
  if (!rc.leyendo && (!rc.dir || !rc.leido || Date.now() - rc.leido > RC_RELEER_SEG * 1000)) rcCargar();   // al terminar llama a upAlRecorrido
  else if (rc.dir) upCargar();
  upPintar();
}
function upAlRecorrido() {
  if (!$('#vistaUso').hidden && rc.dir) upCargar();
}
function upCargar() {
  if (up.leyendo) return up.leyendo;
  const dir = rc.dir;
  if (!dir) return Promise.resolve();
  up.leyendo = (async () => {
    const sobre = await rcJson(await rcSub(dir, 'publicado'), 'uso-portal-resumen.json');
    up.datos = sobre && sobre.datos && Array.isArray(sobre.datos.problemas) ? sobre.datos : null;
    up.generado = sobre ? texto(sobre.generado) : '';
  })().catch((e) => { console.error(e); }).then(() => { up.leyendo = null; upPintar(); });
  return up.leyendo;
}

const upNombre = (id) => (HERR.get(id) || {}).nombre || id || 'El Portal';
const upEntero = (n) => (Number(n) || 0).toLocaleString('es-CL');
// Las herramientas cuya pantalla se puede mirar con el mapa: vistas del Portal y herramientas en marco
const upConMapa = (id) => { const h = HERR.get(id); return !!h && (h.tipo === 'vista' || h.tipo === 'marco') && !accOculta(h); };

// ---- Pintar ----
function upPintar() {
  const cuerpo = $('#upCuerpo');
  if (!cuerpo) return;
  $('#upAlDia').textContent = up.generado ? 'datos del ' + new Date(up.generado).toLocaleString('es-CL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  cuerpo.replaceChildren();
  if (!up.datos) {
    const v = crear('div', 'pn-vacio');
    v.append(crear('p', '', rc.dir || rc.leyendo ? (rc.leyendo || up.leyendo ? 'Leyendo el uso del Portal…'
      : 'Todavía no hay datos: el procesador los suma una vez por hora.')
      : 'Conecta la carpeta del equipo para ver el uso del Portal.'));
    cuerpo.append(v);
    return;
  }
  cuerpo.append(upProblemas(), upDialogos(), upVistas());
}

// B: lo que hay que arreglar
function upProblemas() {
  const s = crear('section', 'up-bloque');
  s.setAttribute('aria-labelledby', 'upTitProb');
  const h = crear('h2', '', 'Para arreglar');
  h.id = 'upTitProb';
  s.append(h);
  const lista = up.datos.problemas || [];
  if (!lista.length) {
    const v = crear('p', 'up-nada');
    v.append(icono('visto', 18), document.createTextNode(' Nada para arreglar con los datos de los últimos 28 días.'));
    s.append(v);
    return s;
  }
  const ul = crear('ul', 'up-problemas');
  lista.forEach((p, i) => {
    const li = crear('li', 'up-prob' + (p.peso >= 20 ? ' grave' : ''));
    li.dataset.tipo = p.tipo;
    li.append(crear('strong', 'up-prob-tit', p.titulo));
    if (p.detalle) li.append(crear('span', 'up-prob-det', p.detalle));
    const accion = upAccion(p);
    if (accion) li.append(accion);
    ul.append(li);
  });
  s.append(ul);
  return s;
}
function upAccion(p) {
  const b = crear('button', 'up-prob-acc');
  b.type = 'button';
  if ((p.tipo === 'rabia' || p.tipo === 'muerto') && upConMapa(p.herramienta)) {
    b.textContent = 'Ver en la pantalla →';
    b.addEventListener('click', () => upMapa(p.herramienta, p.elemento));
  } else if (p.tipo === 'dialogo') {
    b.textContent = 'Ver los diálogos →';
    b.addEventListener('click', () => {
      const fila = [...document.querySelectorAll('#upCuerpo .up-dlg')].find((x) => x.dataset.dialogo === p.elemento);
      if (!fila) return;
      fila.scrollIntoView({ block: 'center', behavior: 'smooth' });
      fila.classList.remove('destacar'); void fila.offsetWidth; fila.classList.add('destacar');
    });
  } else if (p.tipo === 'error') {
    b.textContent = 'Ver el error →';
    b.addEventListener('click', () => abrir('observaciones'));
  } else if (p.tipo === 'conexiones') {
    b.textContent = 'Abrir Conexiones →';
    b.addEventListener('click', () => abrir('conexiones'));
  } else return null;
  return b;
}

// C: los diálogos, de cada 10 que se abren, cuántos se terminan
function upDialogos() {
  const s = crear('section', 'up-bloque');
  s.setAttribute('aria-labelledby', 'upTitDlg');
  const cab = crear('div', 'up-bloque-cab');
  const h = crear('h2', '', '¿Se terminan las tareas?');
  h.id = 'upTitDlg';
  const ayuda = info('Cada diálogo: cuántas veces se abrió en 28 días y cuántas se terminó. Terminado = se cerró con un botón que no es Cancelar ni Cerrar, sin la tecla Escape. Un % bajo no siempre es un problema: a veces se abre solo para mirar.', 'Qué es terminar un diálogo');
  cab.append(h, ayuda);
  s.append(cab);
  const lista = (up.datos.dialogos || []).slice(0, UP_DIALOGOS);
  if (!lista.length) { s.append(crear('p', 'up-nada', 'Todavía no hay diálogos anotados.')); return s; }
  const ul = crear('ul', 'up-dialogos');
  lista.forEach((d) => {
    const pct = d.abiertos ? Math.round(100 * d.terminados / d.abiertos) : 0;
    const li = crear('li', 'up-dlg');
    li.dataset.dialogo = d.dialogo;
    const et = crear('div', 'up-dlg-et');
    const nom = crear('span', 'up-dlg-nom', d.nombre || d.dialogo);
    nom.append(crear('small', '', ' · ' + upNombre(d.herramienta)));
    et.append(nom, crear('span', 'up-dlg-n', pct + ' % · ' + upEntero(d.terminados) + ' de ' + upEntero(d.abiertos)));
    const barra = crear('div', 'up-barra');
    barra.setAttribute('role', 'img');
    barra.setAttribute('aria-label', pct + ' % terminados');
    const i = crear('i');
    i.style.width = pct + '%';
    if (pct <= 60 && d.abiertos >= 5) i.classList.add('bajo');
    barra.append(i);
    li.append(et, barra);
    ul.append(li);
  });
  s.append(ul);
  return s;
}

// Uso por vista, con el botón del mapa (D)
function upVistas() {
  const s = crear('section', 'up-bloque');
  s.setAttribute('aria-labelledby', 'upTitVis');
  const cab = crear('div', 'up-bloque-cab');
  const h = crear('h2', '', 'Uso por herramienta');
  h.id = 'upTitVis';
  const ayuda = info('Aperturas en los últimos 7 y 28 días, minutos activos (pestaña a la vista y con movimiento) y lo que tarda en abrir. «Mapa» abre la pantalla con los clics de 28 días encima.', 'Qué muestra el uso por herramienta');
  cab.append(h, ayuda);
  s.append(cab);
  const ul = crear('ul', 'up-vistas');
  const enc = crear('li', 'up-vis up-vis-enc');
  enc.setAttribute('aria-hidden', 'true');
  ['Herramienta', '7 días', '28 días', 'Min. activos', 'Abre en', ''].forEach((t) => enc.append(crear('span', '', t)));
  ul.append(enc);
  (up.datos.vistas || []).forEach((v) => {
    const li = crear('li', 'up-vis');
    li.append(crear('span', 'up-vis-nom', v.nombre && v.nombre !== v.herramienta ? v.nombre : upNombre(v.herramienta)),
      crear('span', 'up-vis-n', upEntero(v.aperturas7)), crear('span', 'up-vis-n', upEntero(v.aperturas28)),
      crear('span', 'up-vis-n', upEntero(Math.round((v.segundos28 || 0) / 60))),
      crear('span', 'up-vis-n', v.cargaMs == null ? '—' : (v.cargaMs / 1000).toLocaleString('es-CL', { maximumFractionDigits: 1 }) + ' s'));
    [['7 días', 1], ['28 días', 2], ['Min. activos', 3], ['Abre en', 4]].forEach(([t, k]) => li.children[k].dataset.et = t);
    const acc = crear('span', 'up-vis-acc');
    if (upConMapa(v.herramienta)) {
      const b = crear('button', 'acc-btn up-vis-mapa', 'Mapa');
      b.type = 'button';
      b.setAttribute('aria-label', 'Mapa de clics de ' + upNombre(v.herramienta));
      b.addEventListener('click', () => upMapa(v.herramienta, ''));
      acc.append(b);
    }
    li.append(acc);
    ul.append(li);
  });
  s.append(ul);
  if ((up.datos.sinUso || []).length) {
    s.append(crear('p', 'up-sin-uso', 'Sin uso en 28 días: ' + up.datos.sinUso.map(upNombre).join(', ') + '.'));
  }
  return s;
}

// ---- D: el mapa de clics sobre la pantalla real ----
/* Abre la herramienta y pone encima una capa que no se toca (pointer-events: none) con un halo en cada elemento
   anotado: más intenso con más clics; con una marca roja los clics de rabia y gris los clics sin respuesta. Se
   ubica cada elemento con la misma clave que lo anotó (usoElemento de js/uso.js), así sirve a cualquier ancho. Lo
   que no está a la vista (otra pestaña, una lista cerrada) no se marca: la barra dice cuántos se ven. */
function upMapa(herr, foco) {
  const h = HERR.get(herr);
  if (!h || !up.datos) return;
  upCerrarMapa();
  const elementos = (up.datos.elementos || []).filter((x) => x.herramienta === herr);
  up.mapa = { herr, familia: h.tipo === 'vista' ? h.id : familiaDe(h), foco: foco || '', elementos, desde: Date.now(), reloj: null, marcas: 0 };
  abrir(herr);
  const capa = crear('div', 'up-capa');
  capa.id = 'upCapa';
  const barra = crear('div', 'up-mapa-barra');
  barra.id = 'upMapaBarra';
  barra.setAttribute('role', 'status');
  const txt = crear('span', '', 'Mapa de clics · ' + h.nombre + ' · 28 días');
  txt.id = 'upMapaTxt';
  const cerrarB = crear('button', 'cx-boton', 'Cerrar el mapa');
  cerrarB.type = 'button';
  cerrarB.addEventListener('click', () => { upCerrarMapa(); abrir('uso-portal'); });
  barra.append(txt, cerrarB);
  document.body.append(capa, barra);
  const repintar = () => { if (up.mapa) requestAnimationFrame(upPintarMapa); };
  up.mapa.repintar = repintar;
  window.addEventListener('resize', repintar);
  document.addEventListener('scroll', repintar, true);
  up.mapa.reloj = setInterval(repintar, UP_MAPA_REPINTAR_MS);
  repintar();
}
function upCerrarMapa() {
  if (!up.mapa) return;
  clearInterval(up.mapa.reloj);
  window.removeEventListener('resize', up.mapa.repintar);
  document.removeEventListener('scroll', up.mapa.repintar, true);
  if (up.mapa.doc && up.mapa.doc !== document) { try { up.mapa.doc.removeEventListener('scroll', up.mapa.repintar, true); } catch (e) { /* ya no está */ } }
  up.mapa = null;
  ['#upCapa', '#upMapaBarra'].forEach((s) => { const el = $(s); if (el) el.remove(); });
}
// Al cambiar de herramienta: el mapa se va si se deja la pantalla que muestra; la vista se repinta al volver
function upAlActivar(familia) {
  if (up.mapa && familia !== up.mapa.familia) upCerrarMapa();
  if (familia === 'uso-portal') upAlMostrar();
}
// El documento de la pantalla del mapa y dónde empieza (el marco), o null si aún no se puede mirar
function upDocMapa() {
  const h = HERR.get(up.mapa.herr);
  if (h.tipo === 'vista') return { doc: document, x: 0, y: 0 };
  const p = pestanaDe(up.mapa.familia);
  if (!p || !p.marco || p.cargando) return null;
  try {
    const w = ventanaDe(p);
    if (!w || !w.document || w.document.URL === 'about:blank') return null;
    const r = p.marco.getBoundingClientRect();
    return { doc: w.document, x: r.left, y: r.top };
  } catch (e) { return null; }
}
function upBuscar(doc, clave) {
  const ancla = clave.split(USO_SEP)[0];
  const raiz = ancla ? doc.getElementById(ancla) : doc.body;
  if (!raiz) return { els: [], ancla: null };
  const vistos = new Set();
  const els = [];
  const cands = [raiz, ...raiz.querySelectorAll('*')].slice(0, 5000);
  for (const c of cands) {
    if (c.closest('#upCapa, #upMapaBarra')) continue;
    const e = usoElemento(c);
    if (!e || e.clave !== clave || vistos.has(e.el)) continue;
    vistos.add(e.el);
    const r = e.el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) els.push(e.el);
  }
  return { els, ancla: ancla ? raiz : null };
}
function upPintarMapa() {
  const m = up.mapa;
  const capa = $('#upCapa');
  if (!m || !capa) return;
  const donde = upDocMapa();
  if (!donde) {
    if (Date.now() - m.desde > UP_MAPA_ESPERA_MS) $('#upMapaTxt').textContent = 'La pantalla no terminó de abrir: no se puede mostrar el mapa.';
    return;
  }
  if (donde.doc !== document && m.doc !== donde.doc) {
    m.doc = donde.doc;
    try { donde.doc.addEventListener('scroll', m.repintar, true); } catch (e) { /* nada */ }
  }
  capa.replaceChildren();
  const max = Math.max(1, ...m.elementos.map((x) => x.clics));
  let vistos = 0;
  m.elementos.forEach((x) => {
    const { els, ancla } = upBuscar(donde.doc, x.elemento);
    const cajas = els.length > UP_MAPA_JUNTOS && ancla ? [ancla] : els;
    if (!cajas.length) return;
    vistos++;
    cajas.forEach((el, i) => {
      const r = el.getBoundingClientRect();
      if (r.bottom < 0 || r.right < 0 || r.top > innerHeight - donde.y || r.left > innerWidth - donde.x) return;
      const k = 0.25 + 0.75 * (x.clics / max);
      const lado = Math.max(r.width, r.height);
      const halo = crear('div', 'up-halo' + (x.elemento === m.foco ? ' foco' : ''));
      halo.style.cssText = `left:${donde.x + r.left + r.width / 2 - lado * 0.8}px;top:${donde.y + r.top + r.height / 2 - lado * 0.8}px;` +
        `width:${lado * 1.6}px;height:${lado * 1.6}px;opacity:${k.toFixed(2)}`;
      capa.append(halo);
      if (i) return;
      const partes = [];
      if (x.clics) partes.push(upEntero(x.clics));
      if (x.rabia) partes.push(upEntero(x.rabia) + ' rabia');
      if (x.muertos) partes.push(upEntero(x.muertos) + ' sin respuesta');
      const et = crear('span', 'up-marca' + (x.rabia ? ' rabia' : x.muertos ? ' muerto' : ''), partes.join(' · '));
      et.style.left = (donde.x + r.left) + 'px';
      et.style.top = Math.max(0, donde.y + r.top - 18) + 'px';
      capa.append(et);
    });
  });
  m.marcas = vistos;
  $('#upMapaTxt').textContent = 'Mapa de clics · ' + upNombre(m.herr) + ' · 28 días · ' +
    (m.elementos.length ? vistos + ' de ' + m.elementos.length + ' elementos a la vista' : 'sin clics anotados');
}
