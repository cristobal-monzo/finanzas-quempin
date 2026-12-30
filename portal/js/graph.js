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
   escribir: cuenta.js guarda un permiso a la vez). Hoy lo usa solo «Enviar rendición» (js/rendiciones.js).
   Fase 2 (2026-12-04, pedido del usuario: que los cambios lleguen en segundos y no lo que tarde OneDrive): con «Guardar en
   SharePoint» encendido (quempin_portal_graph = '2', lo ve solo un administrador), rcCargar usa gxCarpetaRW en vez de la
   carpeta de OneDrive: una carpeta con la misma forma (getDirectoryHandle, getFileHandle, entries, createWritable,
   removeEntry) que lee y guarda en SharePoint con Graph. Todo el Portal (Planificación, Ejecución, Requerimientos...)
   la usa sin cambiar su código. Las listas de una carpeta se guardan GX.vidaLista ms; un archivo se baja solo si
   cambió su eTag. */
'use strict';

const GX = {
  // La carpeta «.HERRAMIENTAS FORMULACIÓN/Intercambio» de la biblioteca de Licitaciones-Enproceso (SharePoint)
  drive: 'b!7n6BO-PLyEaoaZ05I5CSF6_hie4BPYlGoCU0USOuR0AVuWARVcwLSrt9w9nXe4D_',
  carpeta: '01CGY7XW7WDKXXLGCVVFAJOTULSKN2NQG5',
  scope: 'https://graph.microsoft.com/Files.ReadWrite.All',
  api: 'https://graph.microsoft.com/v1.0/',
  encendido: 'quempin_portal_graph',          // localStorage: '1' = leer desde SharePoint
  publicados: ['requerimientos', 'proyectos', 'analisis-financiero', 'licitaciones', 'accesos', 'estado', 'documentos-proyecto',
    'centro-costos-carpetas', 'rendiciones', 'panol', 'terreno'],
  subcarpetas: ['ejecucion', 'gantt', 'formulador', 'avisos', 'notificaciones'],
  maxBuzon: 64 * 1024,
  semanasAtras: 8,
  semanasAdelante: 12,
  aLaVez: 10,                       // descargas a la vez (SharePoint responde por HTTP/2)
  vidaLista: 2000,                  // ms que se reusa la lista de una carpeta (la Planificación mira cada 3 s)
  vidaDelta: 3000,                  // ms que vale una consulta delta: una por revisión (antes se repetía si la revisión duraba más de 2 s)
  vidaConfianza: 10 * 60000,        // con delta, ms que una lista sin cambios se reusa sin volver a pedirla
  vidaLectura: 10000,               // ms que un archivo sacado de entries() se lee sin volver a listar su carpeta
  maxPrecarga: 512 * 1024,          // .json hasta este tamaño se bajan apenas se lista su carpeta
  maxPut: 4 * 1024 * 1024,          // más grande: sesión de subida por partes
  parte: 10 * 327680                // tamaño de cada parte (múltiplo de 320 KiB, como pide Graph)
};
const gx = { cache: new Map(), falta: null, error: '', leidos: 0, ms: 0, cuando: 0, deGuardado: false, rapidoHecho: false,
  pedidos: 0, bajados: 0, visible: 0, carga: null, ultima: null };   // lo que se mide (Conexiones, 2026-12-09)

const gxModoGuardado = () => { try { return localStorage.getItem(GX.encendido) || '0'; } catch (e) { return '0'; } };
const gxEncendido = () => gxModoGuardado() === '1' || gxModoGuardado() === '2';
const gxGuarda = () => gxModoGuardado() === '2';      // fase 2: leer y guardar en SharePoint, también con la carpeta
const gxHayCuenta = () => typeof window.QuempinCuenta === 'object' && !!QuempinCuenta.actual();

async function gxPedir(ruta, reintento) {
  let t = await QuempinCuenta.token(GX.scope);
  if (!t) { const e = new Error('sin permiso'); e.falta = 'permiso'; throw e; }
  gx.pedidos += 1;
  const r = await fetch(GX.api + ruta, { headers: { Authorization: 'Bearer ' + t } });
  if (r.status === 401 && !reintento) { await QuempinCuenta.token(GX.scope, true); return gxPedir(ruta, true); }
  if (r.status === 429 && !reintento) {
    await new Promise((ok) => setTimeout(ok, Math.min(10, Number(r.headers.get('Retry-After')) || 2) * 1000));
    return gxPedir(ruta, true);
  }
  if (!r.ok) { const e = new Error('Graph respondió ' + r.status); e.falta = r.status === 403 ? 'permiso' : 'red'; throw e; }
  return r.json();
}
// De qué es cada pedido (lista, delta, baja, guarda), para el detalle de Conexiones (2026-12-09: la primera medida real
// dio 18 pedidos por revisión y no se sabía de qué). gxNombres: id de carpeta → nombre, sacado de las listas.
const gxTraza = [];
const gxNombres = new Map([[GX.carpeta, 'Intercambio']]);
function gxAnotarPedido(tipo, que) {
  gxTraza.push({ t: performance.now(), tipo, que: que || '' });
  if (gxTraza.length > 500) gxTraza.splice(0, gxTraza.length - 500);
}
// Los hijos de una carpeta (todas las páginas), con la dirección de descarga de cada archivo
async function gxHijos(id) {
  const sel = '$select=id,name,size,file,folder,lastModifiedDateTime,eTag,@microsoft.graph.downloadUrl&$top=999';
  let ruta = 'drives/' + GX.drive + '/items/' + id + '/children?' + sel;
  const salida = [];
  while (ruta) {
    gxAnotarPedido('lista', gxNombres.get(id) || id);
    const j = await gxPedir(ruta);
    (j.value || []).forEach((x) => { salida.push(x); if (x.folder) gxNombres.set(x.id, x.name); });
    ruta = j['@odata.nextLink'] ? j['@odata.nextLink'].replace(GX.api, '') : '';
  }
  return salida;
}
const gxCarpetaDe = (hijos, nombre) => hijos.find((x) => x.folder && x.name === nombre) || null;
const gxJson = (x) => x.file && /\.json$/i.test(x.name);
// Un archivo: de la memoria si no cambió (eTag), si no se baja. La dirección de descarga ya lleva el permiso.
/* La dirección de descarga de la lista (rápida, ya lleva el permiso) responde 404 un rato después de que el archivo
   cambia (2026-12-04, prueba real con dos ventanas): entonces se pide por su id, que siempre da la versión de ahora. */
async function gxDescargar(x) {
  let r = null;
  const url = x['@microsoft.graph.downloadUrl'];
  if (url) { gx.pedidos += 1; gxAnotarPedido('baja', x.name); try { r = await fetch(url); } catch (e) { r = null; } }
  if (r && r.ok) return r;
  return gxLlamar('GET', 'drives/' + GX.drive + '/items/' + x.id + '/content');
}
async function gxBajar(x) {
  const ya = gx.cache.get(x.id);
  if (ya && ya.eTag === x.eTag) return ya.d;
  const r = await gxDescargar(x);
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

// ---- Fase 2: la carpeta de Intercambio en SharePoint, para leer y guardar (gxCarpetaRW) -----------------------------
const gxListas = new Map();        // id de carpeta → { t, hijos }
const gxBlobs = new Map();         // id de archivo → { eTag, blob }
const gxError = (nombre, msg) => new DOMException(msg, nombre);
// Una llamada a Graph con método y cuerpo; reintenta una vez con 401 (permiso vencido) y 429/503 (que espere)
async function gxLlamar(metodo, ruta, cuerpo, tipo, reintento) {
  const t = await QuempinCuenta.token(GX.scope);
  if (!t) { const e = new Error('sin permiso'); e.falta = 'permiso'; throw e; }
  const h = { Authorization: 'Bearer ' + t };
  if (tipo) h['Content-Type'] = tipo;
  let r;
  gx.pedidos += 1;
  gxAnotarPedido(metodo === 'GET' ? 'baja' : 'guarda', decodeURIComponent((ruta.match(/:\/([^:]+):\//) || [])[1] || ''));
  try { r = await fetch(ruta.startsWith('https:') ? ruta : GX.api + ruta, { method: metodo, headers: h, body: cuerpo }); }
  catch (x) { const e = new Error('sin conexión con SharePoint'); e.falta = 'red'; throw e; }
  if (r.status === 401 && !reintento) { await QuempinCuenta.token(GX.scope, true); return gxLlamar(metodo, ruta, cuerpo, tipo, true); }
  if ((r.status === 429 || r.status === 503) && !reintento) {
    await new Promise((ok) => setTimeout(ok, Math.min(10, Number(r.headers.get('Retry-After')) || 2) * 1000));
    return gxLlamar(metodo, ruta, cuerpo, tipo, true);
  }
  return r;
}
/* Lo bajado queda guardado en este navegador (IndexedDB «qpn-graph», 2026-12-09, pedido del usuario: «verifica si hay
   formas de hacerlo más rápido»): cada archivo con su eTag y la última lista de cada carpeta. Al abrir el Portal otro
   día solo se baja lo que cambió, y la primera vuelta (gx.deGuardado) pinta al tiro con lo guardado mientras la
   segunda trae lo de ahora. Se borra al cerrar sesión (gxOlvidar). */
let gxDbP = null;
function gxDb() {
  if (!gxDbP) {
    gxDbP = new Promise((listo) => {
      let r;
      try { r = indexedDB.open('qpn-graph', 1); } catch (e) { listo(null); return; }
      r.onupgradeneeded = () => { r.result.createObjectStore('archivos'); r.result.createObjectStore('listas'); };
      r.onsuccess = () => listo(r.result);
      r.onerror = () => listo(null);
      r.onblocked = () => listo(null);
    });
  }
  return gxDbP;
}
async function gxDbLeer(almacen, clave) {
  const db = await gxDb();
  if (!db) return null;
  return new Promise((listo) => {
    try {
      const q = db.transaction(almacen).objectStore(almacen).get(clave);
      q.onsuccess = () => listo(q.result || null);
      q.onerror = () => listo(null);
    } catch (e) { listo(null); }
  });
}
async function gxDbPoner(almacen, clave, valor) {
  const db = await gxDb();
  if (!db) return;
  try { db.transaction(almacen, 'readwrite').objectStore(almacen).put(valor, clave); } catch (e) { /* sin espacio: sigue sin guardar */ }
}
async function gxOlvidar() {
  gxListas.clear(); gxBlobs.clear();
  Object.assign(gxDelta, { link: '', base: 0, revisado: 0, ok: false, pausa: 0 });
  gxDelta.sucias.clear();
  const db = await gxDb();
  if (db) db.close();
  gxDbP = null;
  await new Promise((listo) => { try { const r = indexedDB.deleteDatabase('qpn-graph'); r.onsuccess = r.onerror = r.onblocked = () => listo(); } catch (e) { listo(); } });
}
// Dos que piden la misma lista a la vez comparten la consulta (antes, la de publicado/ se pedía 7 veces al cargar)
const gxListando = new Map();
async function gxListar(id, fresco) {
  const ya = gxListas.get(id);
  if (!fresco && ya && Date.now() - ya.t < GX.vidaLista && !gxDelta.sucias.has(id)) return ya.hijos;
  if (gx.deGuardado && !fresco) {
    const g = ya || await gxDbLeer('listas', id);
    if (g) return g.hijos;
  }
  if (!fresco && !gxListando.has(id)) {
    const g = ya || await gxDbLeer('listas', id);
    if (g && await gxSinCambios(id, g)) { gxListas.set(id, g); return g.hijos; }
  }
  if (gxListando.has(id)) return gxListando.get(id);
  const t = Date.now();              // antes de pedirla: lo que cambie mientras tanto lo trae el próximo delta
  gxDelta.sucias.delete(id);
  const p = gxHijos(id).then((hijos) => {
    gxListas.set(id, { t, hijos });
    gxDbPoner('listas', id, { t, hijos });
    return hijos;
  });
  gxListando.set(id, p);
  try { return await p; } finally { gxListando.delete(id); }
}
/* Qué cambió (consulta delta de Graph, 2026-12-09, pedido del usuario: «dale con toda tu propuesta»). Antes cada carpeta
   se volvía a listar cada GX.vidaLista ms: la Planificación mira cada 3 s y eran ~10 pedidos por vuelta y por persona.
   Ahora un solo pedido dice qué cambió en la biblioteca desde el anterior, y la lista de una carpeta sin cambios se reusa
   (hasta GX.vidaConfianza, por si acaso). En SharePoint delta solo se pide desde la raíz de la biblioteca: trae también
   lo de otras carpetas, que no se usa. Una lista sirve si se pidió después de empezar la cadena de deltas (base) y
   ningún delta marcó su carpeta. La cadena se guarda en IndexedDB con lo marcado, para el Portal que se vuelve a abrir.
   Si delta falla (sin permiso, vencido, SharePoint no lo da), se lista como antes y se reintenta en un minuto. */
const gxDelta = { link: '', base: 0, revisado: 0, ok: false, pausa: 0, sucias: new Set(), p: null };
const gxSucia = (id) => { gxListas.delete(id); gxDelta.sucias.add(id); };
async function gxDeltaPaginas(ruta) {
  const items = [];
  for (;;) {
    gxAnotarPedido('delta');
    const j = await gxPedir(ruta);
    (j.value || []).forEach((x) => items.push(x));
    if (j['@odata.nextLink']) { ruta = j['@odata.nextLink'].replace(GX.api, ''); continue; }
    if (!j['@odata.deltaLink']) throw new Error('delta sin deltaLink');
    return { items, link: j['@odata.deltaLink'].replace(GX.api, '') };
  }
}
/* Marca la carpeta de cada cosa que cambió, solo si su lista guardada ya no sirve. 2026-12-09, primera medida real: 18
   pedidos por revisión. Delta trae también todas las carpetas de más arriba de cada cambio (su eTag cambia con lo de
   adentro), y un archivo de presencia hacía volver a listar presencia, publicado y la del equipo. Una carpeta que sigue
   con el mismo nombre en la lista de su madre no la cambia; un archivo con el mismo eTag que ya está en la lista
   (lo que guardó este navegador) tampoco. Lo borrado puede venir sin su carpeta: se busca en las listas guardadas. */
async function gxDeltaMarcar(items) {
  for (const x of items) {
    const padre = x.parentReference && x.parentReference.id;
    if (x.deleted && x.folder) gxDelta.sucias.add(x.id);
    if (!padre) {
      for (const [id, l] of gxListas) if (l.hijos.some((h) => h.id === x.id)) gxDelta.sucias.add(id);
      continue;
    }
    if (gxDelta.sucias.has(padre)) continue;
    // Una lista en camino se espera y se compara con ella: si ya trae lo mismo, salió después del cambio
    const enCamino = gxListando.has(padre) ? await gxListando.get(padre).catch(() => null) : null;
    const l = enCamino ? { hijos: enCamino } : (gxListas.get(padre) || await gxDbLeer('listas', padre));
    if (!l) continue;                                                       // una carpeta que este Portal no guarda
    const ya = l.hijos.find((h) => h.id === x.id);
    const igual = ya && !x.deleted && x.name && ya.name === x.name &&
      (x.folder ? !!ya.folder : !!x.eTag && ya.eTag === x.eTag);
    if (!igual) gxDelta.sucias.add(padre);
  }
}
// true si delta está al día (revisado hace menos de GX.vidaDelta); false si no se puede usar
async function gxDeltaRevisar() {
  if (gxDelta.p) return gxDelta.p;
  if (gxDelta.ok && Date.now() - gxDelta.revisado < GX.vidaDelta) return true;
  if (Date.now() < gxDelta.pausa) return false;
  gxDelta.p = (async () => {
    const t0 = Date.now();
    try {
      if (!gxDelta.link) {
        const g = await gxDbLeer('listas', '_delta');
        if (g && g.link && t0 - g.revisado < GX.vidaConfianza) {
          Object.assign(gxDelta, { link: g.link, base: g.base });
          (g.sucias || []).forEach((id) => gxDelta.sucias.add(id));
        }
      }
      if (!gxDelta.link) {
        const r = await gxDeltaPaginas('drives/' + GX.drive + '/root/delta?token=latest');
        Object.assign(gxDelta, { link: r.link, base: t0 });
      } else {
        const r = await gxDeltaPaginas(gxDelta.link);
        await gxDeltaMarcar(r.items);
        gxDelta.link = r.link;
      }
      Object.assign(gxDelta, { ok: true, revisado: t0 });
      gxDbPoner('listas', '_delta', { link: gxDelta.link, base: gxDelta.base, revisado: t0, sucias: [...gxDelta.sucias] });
      return true;
    } catch (e) {
      Object.assign(gxDelta, { link: '', ok: false, pausa: Date.now() + 60000 });
      return false;
    } finally { gxDelta.p = null; }
  })();
  return gxDelta.p;
}
// ¿La lista l de la carpeta id sigue igual que en SharePoint?
async function gxSinCambios(id, l) {
  if (!l || !l.t || Date.now() - l.t > GX.vidaConfianza) return false;
  if (!(await gxDeltaRevisar())) return false;
  return l.t >= gxDelta.base && !gxDelta.sucias.has(id);
}
// Si hay una lectura guardada de la carpeta del equipo: la primera vuelta de rcCargar la usa para pintar al tiro
async function gxHayGuardado() { return !!(await gxDbLeer('listas', GX.carpeta)); }
async function gxCrearCarpeta(padre, nombre) {
  const r = await gxLlamar('POST', 'drives/' + GX.drive + '/items/' + padre + '/children',
    JSON.stringify({ name: nombre, folder: {}, '@microsoft.graph.conflictBehavior': 'fail' }), 'application/json');
  gxSucia(padre);
  if (r.status === 409) {               // otro la creó recién
    const x = (await gxListar(padre, true)).find((i) => i.name === nombre && i.folder);
    if (x) return x;
  }
  if (!r.ok) throw gxError('NotAllowedError', 'SharePoint no creó la carpeta ' + nombre + ' (' + r.status + ')');
  return r.json();
}
// Guarda un archivo (lo reemplaza si existe). Más de 4 MB: sesión de subida por partes.
async function gxPoner(padre, nombre, blob) {
  const ruta = 'drives/' + GX.drive + '/items/' + padre + ':/' + encodeURIComponent(nombre) + ':/';
  let r;
  if (blob.size <= GX.maxPut) {
    r = await gxLlamar('PUT', ruta + 'content', blob, blob.type || 'application/octet-stream');
  } else {
    const s = await gxLlamar('POST', ruta + 'createUploadSession', JSON.stringify({ item: { '@microsoft.graph.conflictBehavior': 'replace' } }), 'application/json');
    if (!s.ok) throw gxError('NotAllowedError', 'SharePoint no abrió la subida de ' + nombre + ' (' + s.status + ')');
    const url = (await s.json()).uploadUrl;
    for (let i = 0; i < blob.size; i += GX.parte) {
      const trozo = blob.slice(i, Math.min(blob.size, i + GX.parte));
      r = await fetch(url, { method: 'PUT', headers: { 'Content-Range': 'bytes ' + i + '-' + (i + trozo.size - 1) + '/' + blob.size }, body: trozo });
      if (!r.ok && r.status !== 202) break;
    }
  }
  gxSucia(padre);
  if (!r || !r.ok) { const e = gxError('NotAllowedError', 'SharePoint no guardó ' + nombre + (r ? ' (' + r.status + ')' : '')); throw e; }
}
// El contenido de un archivo (Blob), de la memoria si no cambió su eTag. Dos pedidos del mismo archivo a la vez
// comparten la descarga.
const gxBajando = new Map();       // id + eTag → promesa del Blob
async function gxContenido(x) {
  const ya = gxBlobs.get(x.id);
  if (ya && ya.eTag === x.eTag) return ya.blob;
  const clave = x.id + '|' + x.eTag;
  if (gxBajando.has(clave)) return gxBajando.get(clave);
  const p = (async () => {
    const g = await gxDbLeer('archivos', x.id);
    if (g && g.eTag === x.eTag && g.blob) { gxBlobs.set(x.id, g); return g.blob; }
    const r = await gxDescargar(x);
    if (!r.ok) throw gxError('NotReadableError', 'No se bajó ' + x.name + ' (' + r.status + ')');
    const blob = await r.blob();
    gx.bajados += 1;
    gxBlobs.set(x.id, { eTag: x.eTag, blob });
    gxDbPoner('archivos', x.id, { eTag: x.eTag, blob });
    return blob;
  })();
  gxBajando.set(clave, p);
  try { return await p; } finally { gxBajando.delete(clave); }
}
/* 2026-12-04, prueba real: el Portal leía de a uno los ~120 .json de publicado/formulador y buzon (rcJsonDe), y
   «Leyendo la carpeta del equipo…» duraba mucho. Al listar una carpeta se empiezan a bajar sus .json chicos, de a
   GX.aLaVez; el que los lee después los encuentra listos o en camino. */
function gxPrecargar(hijos) {
  const cola = hijos.filter((x) => x.file && /\.json$/i.test(x.name) && (x.size || 0) <= GX.maxPrecarga &&
    !(gxBlobs.get(x.id) && gxBlobs.get(x.id).eTag === x.eTag));
  const obrero = async () => { for (let x = cola.shift(); x; x = cola.shift()) await gxContenido(x).catch(() => {}); };
  for (let i = 0; i < Math.min(GX.aLaVez, cola.length); i++) obrero();
}
// x0 (de un listado recién hecho, entries()): getFile lo usa sin volver a listar la carpeta mientras tenga menos de
// GX.vidaLectura ms; así leer 80 archivos seguidos no lista la carpeta cada 2 s.
function gxArchivoRW(padre, nombre, x0) {
  const desde = Date.now();
  const h = {
    kind: 'file', name: nombre, gxPadre: padre,
    async getFile() {
      // Lo de ahora: se busca en la lista de su carpeta (fresca hace menos de GX.vidaLista)
      const x = x0 && Date.now() - desde < GX.vidaLectura ? x0 : (await gxListar(padre)).find((i) => i.name === nombre && i.file);
      if (!x) throw gxError('NotFoundError', nombre);
      const blob = await gxContenido(x);
      return new File([blob], nombre, { type: blob.type || 'application/json', lastModified: Date.parse(x.lastModifiedDateTime) || 0 });
    },
    async createWritable() {
      const partes = [];
      return {
        async write(d) {
          if (d && typeof d === 'object' && !(d instanceof Blob) && !(d instanceof ArrayBuffer) && !ArrayBuffer.isView(d) && 'type' in d) {
            if (d.type !== 'write') return;            // seek / truncate: no se usan
            d = d.data;
          }
          partes.push(d);
        },
        async seek() {}, async truncate() {}, async abort() { partes.length = 0; },
        async close() { await gxPoner(padre, nombre, new Blob(partes)); }
      };
    },
    queryPermission: async () => 'granted', requestPermission: async () => 'granted',
    isSameEntry: async (o) => !!o && o.gxPadre === padre && o.name === nombre
  };
  return h;
}
/* Una carpeta de SharePoint con la forma de la del navegador (FileSystemDirectoryHandle). */
function gxCarpetaRW(id, nombre) {
  const hijo = (x) => (x.folder ? gxCarpetaRW(x.id, x.name) : gxArchivoRW(id, x.name, x));
  const h = {
    kind: 'directory', name: nombre, gxId: id,
    async getDirectoryHandle(n, op) {
      let x = (await gxListar(id)).find((i) => i.name === n);
      if (x && !x.folder) throw gxError('TypeMismatchError', n);
      if (!x) {
        if (!(op && op.create)) throw gxError('NotFoundError', n);
        x = await gxCrearCarpeta(id, n);
      }
      return gxCarpetaRW(x.id, n);
    },
    async getFileHandle(n, op) {
      const x = (await gxListar(id)).find((i) => i.name === n);
      if (x && x.folder) throw gxError('TypeMismatchError', n);
      if (!x && !(op && op.create)) throw gxError('NotFoundError', n);
      return gxArchivoRW(id, n);
    },
    async removeEntry(n) {
      const x = (await gxListar(id, true)).find((i) => i.name === n);
      if (!x) throw gxError('NotFoundError', n);
      const r = await gxLlamar('DELETE', 'drives/' + GX.drive + '/items/' + x.id);
      gxSucia(id);
      if (!r.ok && r.status !== 404) throw gxError('NotAllowedError', 'SharePoint no borró ' + n + ' (' + r.status + ')');
    },
    async *entries() { const l = await gxListar(id); gxPrecargar(l); for (const x of l) yield [x.name, hijo(x)]; },
    async *keys() { for (const x of await gxListar(id)) yield x.name; },
    async *values() { for (const x of await gxListar(id)) yield hijo(x); },
    queryPermission: async () => 'granted', requestPermission: async () => 'granted',
    isSameEntry: async (o) => !!o && o.gxId === id
  };
  h[Symbol.asyncIterator] = h.entries;
  return h;
}
/* La carpeta de Intercambio en SharePoint para leer y guardar, o null (gx.falta) si no se puede: sin cuenta, sin
   permiso o sin red. Se prueba listándola. */
async function gxAbrirRW() {
  gx.falta = null;
  if (!gxGuarda()) { gx.falta = 'apagado'; return null; }
  if (!gxHayCuenta()) { gx.falta = 'cuenta'; return null; }
  try {
    // delta en paralelo: la cadena empieza antes de las demás listas, así esas sirven la próxima vez
    await Promise.all([gxListar(GX.carpeta, true), gxDeltaRevisar()]);
    gx.cuando = Date.now();
    gx.error = '';
    gxPintar();
    return gxCarpetaRW(GX.carpeta, 'Intercambio');
  } catch (e) {
    gx.falta = e.falta || 'red';
    gx.error = String(e && e.message || e);
    gxPintar();
    return null;
  }
}

/* Cuánto tarda leer la carpeta del equipo y cuántos pedidos hace (2026-12-09, pedido del usuario: la fase 2 se publicó sin
   medir con la carpeta real y la lentitud la vio él). Lo anota rcCargar; se ve en Conexiones. visible = desde que se abrió
   la página hasta pintar con lo guardado; carga = la primera lectura completa; ultima = la revisión más reciente. */
function gxAnotar(m, rapido) {
  const ahora = performance.now();
  if (rapido) { gx.visible = Math.round(ahora); return; }
  const d = { ms: Math.round(ahora - m.t), pedidos: gx.pedidos - m.p, bajados: gx.bajados - m.b, cuando: Date.now() };
  const n = { lista: 0, delta: 0, baja: 0, guarda: 0 };
  const carpetas = [];
  gxTraza.filter((x) => x.t >= m.t).forEach((x) => {
    n[x.tipo] += 1;
    if (x.tipo === 'lista' && !carpetas.includes(x.que)) carpetas.push(x.que);
  });
  d.detalle = Object.assign(n, { carpetas });
  if (!gx.carga) gx.carga = Object.assign({ alDia: Math.round(ahora) }, d);
  gx.ultima = d;
  gxPintar();
}
// «(3 listas: publicado, presencia, Intercambio; 1 delta; 2 bajadas; 1 guardada)»
function gxTextoDetalle(n) {
  if (!n) return '';
  const p = [];
  if (n.lista) p.push(n.lista + (n.lista === 1 ? ' lista' : ' listas') + ': ' + n.carpetas.slice(0, 6).join(', ') + (n.carpetas.length > 6 ? '…' : ''));
  if (n.delta) p.push(n.delta + ' delta');
  if (n.baja) p.push(n.baja + (n.baja === 1 ? ' bajada' : ' bajadas'));
  if (n.guarda) p.push(n.guarda + (n.guarda === 1 ? ' guardada' : ' guardadas'));
  return p.length ? ' (' + p.join('; ') + ')' : '';
}
const gxSeg = (ms) => (ms / 1000).toFixed(1).replace('.', ',') + ' s';
function gxTextoMedida() {
  const partes = [];
  if (gx.carga) {
    partes.push('al abrir: ' + (gx.visible ? 'visible en ' + gxSeg(gx.visible) + ', ' : '') + 'al día en ' + gxSeg(gx.carga.alDia) +
      ' (' + gx.carga.pedidos + ' pedidos, ' + gx.carga.bajados + ' archivos bajados)');
  }
  if (gx.ultima && gx.ultima !== gx.carga) {
    partes.push('última revisión ' + new Date(gx.ultima.cuando).toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' }) +
      ': ' + gxSeg(gx.ultima.ms) + ', ' + gx.ultima.pedidos + ' pedidos' + gxTextoDetalle(gx.ultima.detalle));
  }
  partes.push('delta: ' + (gxDelta.ok ? 'sí' : 'no'));
  return partes.join(' · ');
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
  $('#gxGuardar').checked = gxGuarda();
  $('#gxGuardar').disabled = !si;
  let txt = 'Apagado: sin la carpeta, el Portal lee el resumen de cada 30 minutos.';
  if (si && gx.falta === 'permiso') txt = 'Falta dar el permiso de Microsoft para leer los archivos.';
  else if (si && gx.falta === 'red') txt = 'No se pudo leer SharePoint: ' + gx.error;
  else if (gxGuarda() && gx.cuando) txt = 'Leyendo y guardando en SharePoint · ' + gxTextoMedida() + '.';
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
$('#gxGuardar').addEventListener('change', (e) => {
  try { localStorage.setItem(GX.encendido, e.target.checked ? '2' : '1'); } catch (x) { /* solo esta visita */ }
  gx.falta = null;
  gxPintar();
  rcCargar(true);                      // cambia de dónde lee y guarda todo el Portal
});
$('#gxPermiso').addEventListener('click', gxDarPermiso);
