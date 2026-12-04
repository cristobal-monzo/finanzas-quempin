/* Portal QUEMPIN — Leer la carpeta de Intercambio desde SharePoint con Microsoft Graph (gx*). 2026-12-01, fase 1
   (pedido del usuario: «dale con la graph fase 1»): solo leer.
   Sin la carpeta conectada (el teléfono, otro computador), el Portal leía el resumen cifrado que el procesador sube a
   GitHub cada 30 minutos (js/resumen.js). Con esto, y si está encendido en «Configuración y conexiones», lee los mismos
   archivos directo de SharePoint con la cuenta Microsoft 365 de la persona: datos al día, y solo lo que su cuenta puede
   ver. Arma la misma carpeta de mentira de solo lectura (mvCarpeta): las vistas leen igual. Si algo falla (sin permiso,
   sin red), sigue con el resumen de siempre.
   Lee lo mismo que el resumen (Sistema Intercambio/resumen_movil.py, PARTES): un cambio allá, aquí también.
   Escribir (2026-12-04, pedido del usuario: subir las rendiciones desde el celular): gxSubir pone un archivo en la
   carpeta de Intercambio con la cuenta de la persona. Por eso el permiso es Files.ReadWrite.All (uno solo para leer y
   escribir: cuenta.js guarda un permiso a la vez). Hoy lo usa solo «Enviar rendición» (js/rendiciones.js). */
'use strict';

const GX = {
  // La carpeta «.HERRAMIENTAS FORMULACIÓN/Intercambio» de la biblioteca de Licitaciones-Enproceso (SharePoint)
  drive: 'b!7n6BO-PLyEaoaZ05I5CSF6_hie4BPYlGoCU0USOuR0AVuWARVcwLSrt9w9nXe4D_',
  carpeta: '01CGY7XW7WDKXXLGCVVFAJOTULSKN2NQG5',
  scope: 'https://graph.microsoft.com/Files.ReadWrite.All',
  api: 'https://graph.microsoft.com/v1.0/',
  encendido: 'quempin_portal_graph',          // localStorage: '1' = leer desde SharePoint
  publicados: ['requerimientos', 'proyectos', 'analisis-financiero', 'licitaciones', 'accesos', 'estado', 'documentos-proyecto',
    'centro-costos-carpetas', 'rendiciones', 'panol'],
  subcarpetas: ['ejecucion', 'gantt', 'formulador'],
  maxBuzon: 64 * 1024,
  semanasAtras: 8,
  semanasAdelante: 12,
  aLaVez: 6
};
const gx = { cache: new Map(), falta: null, error: '', leidos: 0, ms: 0, cuando: 0 };

const gxEncendido = () => { try { return localStorage.getItem(GX.encendido) === '1'; } catch (e) { return false; } };
const gxHayCuenta = () => typeof window.QuempinCuenta === 'object' && !!QuempinCuenta.actual();

async function gxPedir(ruta, reintento) {
  let t = await QuempinCuenta.token(GX.scope);
  if (!t) { const e = new Error('sin permiso'); e.falta = 'permiso'; throw e; }
  const r = await fetch(GX.api + ruta, { headers: { Authorization: 'Bearer ' + t } });
  if (r.status === 401 && !reintento) { await QuempinCuenta.token(GX.scope, true); return gxPedir(ruta, true); }
  if (r.status === 429 && !reintento) {
    await new Promise((ok) => setTimeout(ok, Math.min(10, Number(r.headers.get('Retry-After')) || 2) * 1000));
    return gxPedir(ruta, true);
  }
  if (!r.ok) { const e = new Error('Graph respondió ' + r.status); e.falta = r.status === 403 ? 'permiso' : 'red'; throw e; }
  return r.json();
}
// Los hijos de una carpeta (todas las páginas), con la dirección de descarga de cada archivo
async function gxHijos(id) {
  const sel = '$select=id,name,size,file,folder,lastModifiedDateTime,eTag,@microsoft.graph.downloadUrl&$top=999';
  let ruta = 'drives/' + GX.drive + '/items/' + id + '/children?' + sel;
  const salida = [];
  while (ruta) {
    const j = await gxPedir(ruta);
    (j.value || []).forEach((x) => salida.push(x));
    ruta = j['@odata.nextLink'] ? j['@odata.nextLink'].replace(GX.api, '') : '';
  }
  return salida;
}
const gxCarpetaDe = (hijos, nombre) => hijos.find((x) => x.folder && x.name === nombre) || null;
const gxJson = (x) => x.file && /\.json$/i.test(x.name);
// Un archivo: de la memoria si no cambió (eTag), si no se baja. La dirección de descarga ya lleva el permiso.
async function gxBajar(x) {
  const ya = gx.cache.get(x.id);
  if (ya && ya.eTag === x.eTag) return ya.d;
  const r = await fetch(x['@microsoft.graph.downloadUrl']);
  if (!r.ok) throw new Error('No se bajó ' + x.name + ' (' + r.status + ')');
  const d = JSON.parse(String(await r.text()).replace(/^﻿/, ''));
  gx.cache.set(x.id, { eTag: x.eTag, d });
  gx.leidos += 1;
  return d;
}
// Una semana de la Planificación entra si está entre 8 semanas atrás y 12 adelante (como _semana_vale)
function gxSemanaVale(nombre, hoy) {
  const m = /^(\d{4})-W(\d{2})$/.exec(nombre);
  if (!m) return true;                         // lista/, cierres/: siempre
  const ene4 = new Date(Date.UTC(+m[1], 0, 4));
  const lunes = new Date(ene4.getTime() - ((ene4.getUTCDay() + 6) % 7) * 864e5 + (+m[2] - 1) * 7 * 864e5);
  const dias = (lunes - hoy) / 864e5;
  return dias >= -GX.semanasAtras * 7 && dias <= GX.semanasAdelante * 7;
}
/* {"publicado/x.json": {m, d}} con lo que el Portal lee, o error con .falta ('permiso', 'red'). */
async function gxArchivos() {
  const hoy = new Date();
  const pendientes = [];          // [ruta, item]
  const raiz = await gxHijos(GX.carpeta);
  const pub = gxCarpetaDe(raiz, 'publicado');
  const buzon = gxCarpetaDe(raiz, 'buzon');
  const pubHijos = pub ? await gxHijos(pub.id) : [];
  pubHijos.filter((x) => gxJson(x) && GX.publicados.includes(x.name.replace(/\.json$/i, '')))
    .forEach((x) => pendientes.push(['publicado/' + x.name, x]));
  const listas = [];
  GX.subcarpetas.forEach((n) => {
    const c = gxCarpetaDe(pubHijos, n);
    if (c) listas.push(gxHijos(c.id).then((h) => h.filter(gxJson).forEach((x) => pendientes.push(['publicado/' + n + '/' + x.name, x]))));
  });
  const plan = gxCarpetaDe(pubHijos, 'planificacion');
  if (plan) {
    listas.push(gxHijos(plan.id).then((semanas) => Promise.all(semanas.filter((s) => s.folder && gxSemanaVale(s.name, hoy))
      .map((s) => gxHijos(s.id).then((h) => h.filter(gxJson).forEach((x) => pendientes.push(['publicado/planificacion/' + s.name + '/' + x.name, x])))))));
  }
  if (buzon) listas.push(gxHijos(buzon.id).then((h) => h.filter((x) => gxJson(x) && (x.size || 0) <= GX.maxBuzon).forEach((x) => pendientes.push(['buzon/' + x.name, x]))));
  await Promise.all(listas);
  const archivos = {};
  let i = 0;
  async function obrero() {
    while (i < pendientes.length) {
      const [ruta, x] = pendientes[i++];
      try { archivos[ruta] = { m: Date.parse(x.lastModifiedDateTime) || 0, d: await gxBajar(x) }; }
      catch (e) { console.warn('SharePoint: se salta', ruta, e); }      // uno a medio subir: como en la carpeta
    }
  }
  await Promise.all(Array.from({ length: GX.aLaVez }, obrero));
  return archivos;
}
/* La carpeta de mentira desde SharePoint, o null (gx.falta: 'apagado', 'cuenta', 'permiso' o 'red'). */
async function gxAbrir() {
  gx.falta = null;
  if (!gxEncendido()) { gx.falta = 'apagado'; return null; }
  if (!gxHayCuenta()) { gx.falta = 'cuenta'; return null; }
  const t0 = performance.now();
  gx.leidos = 0;
  try {
    const archivos = await gxArchivos();
    gx.ms = Math.round(performance.now() - t0);
    gx.cuando = Date.now();
    gx.error = '';
    gxPintar();
    return mvCarpeta('Intercambio', mvArbol(archivos));
  } catch (e) {
    gx.falta = e.falta || 'red';
    gx.error = String(e && e.message || e);
    if (gx.falta !== 'permiso') console.warn('SharePoint:', e);
    gxPintar();
    return null;
  }
}
// ---- Escribir y bajar por ruta (2026-12-04: «Enviar rendición» desde el celular) ----------------------------------
// 'buzon/adjuntos/x/a b.jpg' → 'buzon/adjuntos/x/a%20b.jpg' (cada tramo por separado)
const gxRuta = (ruta) => String(ruta).split('/').map(encodeURIComponent).join('/');
/* Pone un archivo en la carpeta de Intercambio (ruta relativa a ella; Graph crea las carpetas que falten). Nunca
   reemplaza: si ya existe, falla (409). Error con .falta: 'permiso' (sin permiso o la cuenta no puede escribir) o 'red'. */
async function gxSubir(ruta, datos, tipo, reintento) {
  const t = await QuempinCuenta.token(GX.scope);
  if (!t) { const e = new Error('sin permiso'); e.falta = 'permiso'; throw e; }
  let r;
  try {
    r = await fetch(GX.api + 'drives/' + GX.drive + '/items/' + GX.carpeta + ':/' + gxRuta(ruta) + ':/content?@microsoft.graph.conflictBehavior=fail', {
      method: 'PUT', headers: { Authorization: 'Bearer ' + t, 'Content-Type': tipo || 'application/octet-stream' }, body: datos
    });
  } catch (x) { const e = new Error('sin conexión con SharePoint'); e.falta = 'red'; throw e; }
  if (r.status === 401 && !reintento) { await QuempinCuenta.token(GX.scope, true); return gxSubir(ruta, datos, tipo, true); }
  if ((r.status === 429 || r.status === 503) && !reintento) {
    await new Promise((ok) => setTimeout(ok, Math.min(10, Number(r.headers.get('Retry-After')) || 2) * 1000));
    return gxSubir(ruta, datos, tipo, true);
  }
  if (!r.ok) { const e = new Error('SharePoint respondió ' + r.status); e.falta = r.status === 401 || r.status === 403 ? 'permiso' : 'red'; throw e; }
  return r.json();
}
// Un archivo de la carpeta de Intercambio por su ruta (el PDF de una rendición del registro), como Blob
async function gxBajarRuta(ruta) {
  const t = await QuempinCuenta.token(GX.scope);
  if (!t) { const e = new Error('sin permiso'); e.falta = 'permiso'; throw e; }
  const r = await fetch(GX.api + 'drives/' + GX.drive + '/items/' + GX.carpeta + ':/' + gxRuta(ruta) + ':/content', { headers: { Authorization: 'Bearer ' + t } });
  if (!r.ok) throw new Error('SharePoint respondió ' + r.status);
  return r.blob();
}

// Pasa por Microsoft para dar el permiso de leer y escribir archivos (la primera vez, o si venció)
function gxDarPermiso() {
  if (!gxHayCuenta()) return;
  QuempinCuenta.entrar({ vuelta: location.origin + RUTA_PORTAL, scopes: [GX.scope] });
}

// ---- «SharePoint (prueba)» en Configuración y conexiones: solo un administrador lo ve ---------------------------
function gxPintar() {
  const sec = $('#gxPanel');
  if (!sec) return;
  sec.hidden = !(accEsAdmin(estado.usuario) && !!acc.cuenta);
  if (sec.hidden) return;
  const si = gxEncendido();
  $('#gxEncender').checked = si;
  let txt = 'Apagado: sin la carpeta, el Portal lee el resumen de cada 30 minutos.';
  if (si && gx.falta === 'permiso') txt = 'Falta dar el permiso de Microsoft para leer los archivos.';
  else if (si && gx.falta === 'red') txt = 'No se pudo leer SharePoint: ' + gx.error;
  else if (si && gx.cuando) txt = 'Leído ' + new Date(gx.cuando).toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' }) + ' en ' + (gx.ms / 1000).toFixed(1) + ' s (' + gx.leidos + ' archivos nuevos).';
  else if (si) txt = 'Encendido: se usa cuando la carpeta no está conectada (el teléfono, otro computador).';
  $('#gxEstado').textContent = txt;
  $('#gxPermiso').hidden = !(si && gx.falta === 'permiso');
}
$('#gxEncender').addEventListener('change', (e) => {
  try { localStorage.setItem(GX.encendido, e.target.checked ? '1' : '0'); } catch (x) { /* solo esta visita */ }
  gx.falta = null;
  gxPintar();
  if (e.target.checked && gxHayCuenta()) {
    QuempinCuenta.token(GX.scope).then((t) => { if (!t) { gx.falta = 'permiso'; gxPintar(); } else if (!rc.dir || soloLectura()) rcCargar(true); });
  }
});
$('#gxPermiso').addEventListener('click', gxDarPermiso);
