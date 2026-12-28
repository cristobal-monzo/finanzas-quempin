'use strict';
/* Portal QUEMPIN — lo que el Portal anota de su propio uso, anónimo (sin usuario).
   - 2026-11-09: cuántas veces se abre cada herramienta por día (antes en js/planificacion.js).
   - 2026-12-18, analítica de uso (opción B del usuario: contador propio, sin servicios externos que verían las cifras
     ya abiertas): clics por elemento, clics de rabia (3 en menos de 0,8 s en el mismo lugar), clics sin respuesta
     (nada cambia en la página en 0,7 s), diálogos abiertos y terminados, segundos activos por herramienta y tiempo de
     carga de cada herramienta. También dentro de las herramientas en marco (mismo sitio).
   Todo se suma en este navegador y va en publicado/uso-portal/<dispositivo>.json (esquema uso-portal). El procesador
   lo suma una vez por hora en publicado/uso-portal-resumen.json (Sistema Intercambio/uso_portal.py), que lee la vista
   «Uso del Portal» (js/usoportal.js). Detalle: docs/uso-portal.md. */

// ---- Uso del Portal (2026-11-09): cuántas veces se abre cada herramienta, anónimo ---------------------------
/* Para decidir qué mejorar con datos: por día y herramienta, en este navegador (sin usuario). Se cuenta en
   localStorage y se guarda en publicado/uso-portal/<dispositivo>.json como mucho cada 2 minutos; sin la carpeta
   conectada espera en este navegador. Lo suma Sistema Intercambio/uso_portal.py. Últimos 90 días. */
const LS_USO = 'quempin_portal_uso';
const USO_DIAS = 90;
const uso = { ultima: null, reloj: null, guardando: false };
const usoFecha = (t) => t.getFullYear() + '-' + dos(t.getMonth() + 1) + '-' + dos(t.getDate());
function usoLeer() {
  let d = null;
  try { d = JSON.parse(localStorage.getItem(LS_USO) || '{}'); } catch (e) { d = null; }
  return d && typeof d === 'object' && !Array.isArray(d) ? d : {};
}
// Una recarga (F5, o el Portal que se pone al día solo) vuelve a abrir la pestaña que estaba a la vista: eso no es
// abrirla (2026-12-28: Conexiones sumaba una apertura en cada recarga de quien la dejaba abierta).
const USO_RECARGA = (() => {
  try { const n = performance.getEntriesByType('navigation')[0]; return !!n && n.type === 'reload'; } catch (e) { return false; }
})();
function usoAnotar(herr) {
  if (!herr || herr === uso.ultima) return;     // volver a la misma pestaña sin pasar por otra no cuenta
  const primera = !uso.ultima;
  uso.ultima = herr;
  if (herr === 'inicio' || (primera && USO_RECARGA)) return;
  const d = usoLeer();
  const hoy = usoFecha(new Date());
  d[hoy] = d[hoy] || {};
  d[hoy][herr] = (d[hoy][herr] | 0) + 1;
  const limite = usoFecha(new Date(Date.now() - USO_DIAS * 864e5));
  Object.keys(d).forEach((f) => { if (f < limite) delete d[f]; });
  try { localStorage.setItem(LS_USO, JSON.stringify(d)); } catch (e) { /* sin almacenamiento: no se cuenta */ }
  if (!uso.reloj) uso.reloj = setTimeout(usoGuardar, 120000);
}
function usoSobre() {
  const d = usoLeer();
  const dias = [];
  Object.keys(d).sort().forEach((f) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(f) || !d[f] || typeof d[f] !== 'object') return;
    Object.keys(d[f]).sort().forEach((h) => {
      const n = d[f][h] | 0;
      if (n > 0 && h) dias.push({ fecha: f, herramienta: String(h).slice(0, 64), aperturas: n });
    });
  });
  return { esquema: 'quempin.intercambio/1', herramienta: 'portal', generado: new Date().toISOString(),
    datos: { dispositivo: plDispositivo(), dias, eventos: usoEventos() } };
}
async function usoGuardar() {
  uso.reloj = null;
  if (uso.guardando || !rc.dir || soloLectura()) return;       // sin la carpeta: queda en este navegador y se guarda la próxima vez
  uso.guardando = true;
  try {
    const sobre = usoSobre();
    await exigirEsquema(rc.dir, 'uso-portal', sobre);
    const carpeta = await (await rc.dir.getDirectoryHandle('publicado', { create: true })).getDirectoryHandle('uso-portal', { create: true });
    const w = await (await carpeta.getFileHandle(plDispositivo() + '.json', { create: true })).createWritable();
    await w.write(JSON.stringify(sobre, null, 1));
    await w.close();
  } catch (e) { console.warn('Uso del Portal: no se guardó', e); }
  uso.guardando = false;
}
// Al dejar la pestaña (otra ventana, cerrar) se guarda lo que esperaba, sin aguardar los 2 minutos.
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') usoVaciar();
  if (document.visibilityState === 'hidden' && uso.reloj) { clearTimeout(uso.reloj); usoGuardar(); }
});

// ---- Analítica de uso (2026-12-18) ---------------------------------------------------------------------------
const LS_USO_EV = 'quempin_portal_uso_ev';
const USO_EV_MAX = 4000;                       // casillas guardadas (día × herramienta × tipo × elemento)
const USO_SEP = '\u241f';                      // «ancla␟etiqueta»
const USO_SEP_CLAVE = '\u241e';                // separa herramienta, tipo y elemento en localStorage
const USO_RABIA = { clics: 3, ms: 800, px: 24 };
const USO_MUERTO_MS = 700;
const USO_TICK_SEG = 15;
const USO_INACTIVO_SEG = 60;
const USO_FILAS = 6;                           // en una lista con más filas, una fila es «una fila de la lista»
const USO_INTERACTIVO = 'button, a[href], [role="button"], [role="tab"], [role="menuitem"], [role="option"], [role="link"], ' +
  'summary, label, select, input, textarea, [onclick], [data-herr], [tabindex]:not([tabindex="-1"])';
const USO_SIN_MUERTO = 'input, textarea, select, label, a[href], video, canvas, [contenteditable=""], [contenteditable="true"]';
const USO_CANCELAR = /^(cancelar|cerrar|volver|no\b|salir|descartar|ahora no|×|✕|x$)/i;
const USO_SIN_DIALOGO = new Set(['menuCtx', 'dlgInfo']);
const USO_VACIAR_MS = 1000;
const usoEv = { mov: Date.now(), rafaga: [], abiertos: new Map(), vigilados: new WeakSet(), cola: [], vaciar: null };

function usoLeerEv() {
  let d = null;
  try { d = JSON.parse(localStorage.getItem(LS_USO_EV) || '{}'); } catch (e) { d = null; }
  return d && typeof d === 'object' && !Array.isArray(d) ? d : {};
}
// Lo anotado espera en memoria y se escribe un segundo después, fuera del clic: así la analítica no retrasa lo que
// la página hace al hacer clic o al cerrar un diálogo (en el CI lento, un cierre se notaba).
function usoSumar(herr, tipo, elemento, n) {
  n = Math.round(n);
  if (!herr || !(n > 0)) return;
  usoEv.cola.push([String(herr).slice(0, 64), tipo, String(elemento || '').slice(0, 160), n]);
  if (!usoEv.vaciar) usoEv.vaciar = setTimeout(usoVaciar, USO_VACIAR_MS);
}
function usoVaciar() {
  clearTimeout(usoEv.vaciar);
  usoEv.vaciar = null;
  if (!usoEv.cola.length) return;
  const d = usoLeerEv();
  const hoy = usoFecha(new Date());
  d[hoy] = d[hoy] || {};
  usoEv.cola.splice(0).forEach((c) => {
    const k = c.slice(0, 3).join(USO_SEP_CLAVE);
    d[hoy][k] = (d[hoy][k] | 0) + c[3];
  });
  const limite = usoFecha(new Date(Date.now() - USO_DIAS * 864e5));
  const fechas = Object.keys(d).sort();
  fechas.forEach((f) => { if (f < limite) delete d[f]; });
  // Con demasiadas casillas se pierden primero las de los días más viejos
  let total = fechas.reduce((s, f) => s + (d[f] ? Object.keys(d[f]).length : 0), 0);
  for (const f of fechas) { if (total <= USO_EV_MAX || f === hoy || !d[f]) break; total -= Object.keys(d[f]).length; delete d[f]; }
  try { localStorage.setItem(LS_USO_EV, JSON.stringify(d)); } catch (e) { /* sin almacenamiento: no se cuenta */ }
  if (!uso.reloj) uso.reloj = setTimeout(usoGuardar, 120000);
}
function usoEventos() {
  usoVaciar();
  const d = usoLeerEv();
  const lista = [];
  Object.keys(d).sort().forEach((f) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(f) || !d[f] || typeof d[f] !== 'object') return;
    Object.keys(d[f]).sort().forEach((k) => {
      const [herramienta, tipo, elemento] = k.split(USO_SEP_CLAVE);
      const n = d[f][k] | 0;
      if (!herramienta || !tipo || n < 1) return;
      const e = { fecha: f, herramienta, tipo, n };
      if (elemento) e.elemento = elemento;
      lista.push(e);
    });
  });
  return lista;
}
// La herramienta a la vista en el Portal
function usoHerrActiva() {
  const p = typeof pestanaDe === 'function' && estado.activa ? pestanaDe(estado.activa) : null;
  return (p && p.herr) || estado.activa || 'inicio';
}

// Qué se tocó: el elemento con que se interactúa y una clave «ancla␟etiqueta». La etiqueta va sin cifras (montos y
// N° no salen del navegador, y «Guardar 3» y «Guardar 4» son lo mismo); una fila de una lista larga es «una fila».
function usoTexto(s) { return String(s || '').replace(/\s+/g, ' ').replace(/\d/g, '#').trim().slice(0, 40); }
// Un campo se nombra por su etiqueta, nunca por su contenido (un menú desplegable juntaba el texto de todas sus opciones)
function usoNombreCampo(el) {
  const et = el.labels && el.labels[0] ? el.labels[0].textContent : '';
  return el.getAttribute('aria-label') || el.getAttribute('title') || et || el.getAttribute('placeholder') ||
    el.getAttribute('name') || (el.tagName === 'SELECT' ? 'menú' : el.type || el.tagName.toLowerCase());
}
// Una fila con datos de una lista que no es tr ni li (los ítems de un menú del Formulador): hermanos iguales (misma
// etiqueta y clase), textos distintos entre ellos y con cifras. Así «P# Mtto Preventiva…» es «una fila de la lista»,
// pero «Eliminar» o «Marcar P# para dividir» (igual en todas las filas) conservan su nombre.
function usoFilaDeDatos(el, txt) {
  if (!txt.includes('#')) return false;
  for (let x = el, i = 0; x && x.parentElement && i < 2; x = x.parentElement, i++) {
    const hermanos = [...x.parentElement.children].filter((c) => c.tagName === x.tagName && c.className === x.className);
    if (hermanos.length >= 4 && new Set(hermanos.slice(0, 12).map((c) => usoTexto(c.textContent))).size > 1) return true;
  }
  return false;
}
function usoElemento(t) {
  if (!t || t.nodeType !== 1) t = t && t.parentElement;
  if (!t || !t.closest) return null;
  const el = t.closest(USO_INTERACTIVO) || t;
  const anc = el.id ? el : (el.parentElement && el.parentElement.closest('[id]'));
  const ancla = anc ? anc.id : '';
  const fila = el.id ? null : el.closest('tr, li');
  let txt = '';
  if (fila && fila.parentElement && fila.parentElement.children.length > USO_FILAS) txt = 'una fila de la lista';
  else if (el.matches('input, select, textarea')) txt = usoTexto(usoNombreCampo(el));
  else {
    const propio = el.getAttribute('aria-label') || el.getAttribute('title');
    txt = usoTexto(propio || el.textContent || el.tagName.toLowerCase());
    if (!propio && !el.id && usoFilaDeDatos(el, txt)) txt = 'una fila de la lista';
  }
  if (!txt) txt = el.tagName.toLowerCase();
  return { el, ancla, txt, clave: (ancla + USO_SEP + txt).slice(0, 160), interactivo: el.matches(USO_INTERACTIVO) };
}
// Un elemento sin acción que igual parece botón: un texto corto suelto (una ficha, una etiqueta) o una imagen
function usoPareceBoton(el) {
  if (el.matches('img, svg')) return true;
  const txt = (el.textContent || '').trim();
  return el.children.length <= 1 && txt.length > 0 && txt.length <= 40;
}

function usoAlClic(ev, doc, herrDe) {
  if (!ev.isTrusted) return;
  usoEv.mov = Date.now();
  const e = usoElemento(ev.target);
  if (!e) return;
  const herr = herrDe();
  if (e.interactivo) usoSumar(herr, 'clic', e.clave, 1);
  const dlg = ev.target.closest ? ev.target.closest('dialog') : null;
  if (dlg && usoEv.abiertos.has(dlg)) usoEv.abiertos.get(dlg).boton = e.txt;
  // Rabia: varios clics seguidos en el mismo lugar cuentan una vez por ráfaga
  const ahora = performance.now();
  const r = usoEv.rafaga.filter((c) => ahora - c.t < USO_RABIA.ms && Math.hypot(c.x - ev.screenX, c.y - ev.screenY) < USO_RABIA.px);
  r.push({ t: ahora, x: ev.screenX, y: ev.screenY, contado: false });
  usoEv.rafaga = r;
  if (r.length >= USO_RABIA.clics && !r.some((c) => c.contado)) {
    r.forEach((c) => { c.contado = true; });
    usoSumar(herr, 'rabia', e.clave, 1);
  }
  // Sin respuesta: nada cambia en la página
  if (ev.target.closest(USO_SIN_MUERTO) || (!e.interactivo && !usoPareceBoton(e.el))) return;
  const sel = doc.getSelection ? doc.getSelection() : null;
  if (sel && !sel.isCollapsed) return;
  let cambio = false;
  // Un atributo puesto con el mismo valor (hidden que ya estaba) no es un cambio: el Portal lo hace en cada clic
  const mo = new MutationObserver((cs) => {
    if (cs.some((c) => c.type !== 'attributes' || c.oldValue !== c.target.getAttribute(c.attributeName))) { cambio = true; mo.disconnect(); }
  });
  try { mo.observe(doc.documentElement, { subtree: true, childList: true, attributes: true, attributeOldValue: true, characterData: true }); } catch (x) { return; }
  const url = doc.location ? doc.location.href : '';
  setTimeout(() => {
    mo.disconnect();
    let otra = false;
    try { otra = !doc.defaultView || doc.location.href !== url; } catch (x) { otra = true; }
    if (!cambio && !otra) usoSumar(herr, 'muerto', e.clave, 1);
  }, USO_MUERTO_MS);
}

// Diálogos: abierto y terminado. Terminado = se cerró después de un botón que no es Cancelar/Cerrar, sin Escape.
function usoTituloDialogo(dlg) {
  const id = dlg.getAttribute('aria-labelledby');
  const t = id ? dlg.ownerDocument.getElementById(id) : dlg.querySelector('h1, h2, h3');
  return usoTexto((t && t.textContent) || dlg.getAttribute('aria-label') || dlg.id).slice(0, 60) || dlg.id;
}
function usoCambioDialogo(dlg, herrDe) {
  if (!dlg.id || USO_SIN_DIALOGO.has(dlg.id)) return;
  if (dlg.open && !usoEv.abiertos.has(dlg)) {
    const a = { herr: herrDe(), clave: dlg.id + USO_SEP + usoTituloDialogo(dlg), boton: '', escape: false };
    usoEv.abiertos.set(dlg, a);
    usoSumar(a.herr, 'abre', a.clave, 1);
  } else if (!dlg.open && usoEv.abiertos.has(dlg)) {
    const a = usoEv.abiertos.get(dlg);
    usoEv.abiertos.delete(dlg);
    if (!a.escape && a.boton && !USO_CANCELAR.test(a.boton)) usoSumar(a.herr, 'termina', a.clave, 1);
  }
}

// Escuchar un documento: el del Portal y el de cada herramienta en marco (alCargar de js/base.js)
function usoVigilar(doc, herrDe) {
  if (!doc || usoEv.vigilados.has(doc)) return;
  usoEv.vigilados.add(doc);
  doc.addEventListener('click', (ev) => { try { usoAlClic(ev, doc, herrDe); } catch (x) { /* la analítica nunca molesta */ } }, true);
  const activo = () => { usoEv.mov = Date.now(); };
  ['keydown', 'wheel', 'pointerdown'].forEach((t) => doc.addEventListener(t, activo, { capture: true, passive: true }));
  let ultimoMov = 0;
  doc.addEventListener('pointermove', () => { const t = Date.now(); if (t - ultimoMov > 5000) { ultimoMov = t; activo(); } }, { capture: true, passive: true });
  doc.addEventListener('cancel', (ev) => {
    const a = ev.target && usoEv.abiertos.get(ev.target);
    if (a) a.escape = true;
  }, true);
  try {
    new MutationObserver((cambios) => {
      cambios.forEach((c) => { if (c.target.tagName === 'DIALOG') { try { usoCambioDialogo(c.target, herrDe); } catch (x) { /* nada */ } } });   // solo anota: escribe usoVaciar
    }).observe(doc.documentElement, { subtree: true, attributes: true, attributeFilter: ['open'] });
  } catch (x) { /* un documento que ya no está */ }
}
function usoVigilarMarco(p) {
  let doc = null;
  try { const w = ventanaDe(p); doc = w && w.document; } catch (e) { return; }
  if (!doc || doc.URL === 'about:blank') return;
  usoVigilar(doc, () => p.herr);
}
// Cuánto tardó en abrir una herramienta en marco (de crearMarco a su «load»)
function usoCarga(p) {
  if (!p.usoT0) return;
  usoSumar(p.herr, 'carga', '', 1);
  usoSumar(p.herr, 'carga-ms', '', performance.now() - p.usoT0);
  p.usoT0 = 0;
}
usoVigilar(document, usoHerrActiva);
// Segundos activos: con la pestaña a la vista y algo de movimiento en el último minuto
setInterval(() => {
  if (document.visibilityState === 'visible' && Date.now() - usoEv.mov < USO_INACTIVO_SEG * 1000) usoSumar(usoHerrActiva(), 'segundos', '', USO_TICK_SEG);
}, USO_TICK_SEG * 1000);
