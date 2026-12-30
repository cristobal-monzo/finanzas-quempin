/* Portal QUEMPIN — Sin la carpeta del equipo: el resumen cifrado, solo para leer (mv*). 2026-11-18, fase C del plan
   del Portal (docs/plans/2026-11-18-mejoras-portal.md), maqueta M3: el mismo Inicio, con datos, en el teléfono.
   Script clásico, sin función que lo envuelva: lo de primer nivel es común a todos los js/ y se cargan en el orden de
   index.html. tests/portal/test_portal_archivos.py revisa que ningún nombre se repita ni tape uno del navegador.

   En el teléfono (y en Safari o Firefox) no hay showDirectoryPicker: el navegador no abre la carpeta de Intercambio.
   El procesador sube cada tanto a gh-pages un resumen de lo que el Portal lee de ella (Sistema Intercambio/
   resumen_movil.py): datos/indice.json (horas y huellas, sin cifrar) y datos/<parte>.json, cada uno cifrado con el
   candado de los tableros. Aquí se abre con la clave que el navegador ya recuerda (quempin_viz_clave, la de los
   tableros) y se arma una carpeta de mentira con la misma forma que la de verdad (mvCarpeta): rcCargar se la pasa a
   todas las vistas, que leen igual que en el computador. Escribir en ella falla (NotAllowedError); y antes de eso,
   cada cambio que una persona hace pasa por mvNoSe(), que lo frena con un aviso. */
'use strict';

const MV_DATOS = 'datos/';
const MV_VIEJO_MIN = 120;      // desde aquí la franja se pone ámbar: el procesador no corre o su computador está apagado
const MV_CLAVE = 'quempin_viz_clave';
const mv = { activo: false, indice: null, revisado: 0, falta: null, partes: new Map(), entrando: false, fuente: 'resumen' };

// ---- La carpeta de mentira --------------------------------------------------------------------------------------
const mvError = (nombre, msg) => new DOMException(msg, nombre);
const MV_NO_ESCRIBE = 'Solo lectura: el resumen del teléfono no se escribe';
function mvArchivo(nombre, e) {
  const h = {
    kind: 'file', name: nombre,
    getFile: async () => new File([JSON.stringify(e.d)], nombre, { type: 'application/json', lastModified: e.m || 0 }),
    createWritable: async () => { throw mvError('NotAllowedError', MV_NO_ESCRIBE); },
    queryPermission: async () => 'granted', requestPermission: async () => 'granted',
    isSameEntry: async (o) => o === h
  };
  return h;
}
// nodo: Map nombre → { dir: Map } o { archivo: { m, d } }
function mvCarpeta(nombre, nodo) {
  const hijo = (n, x) => (x.dir ? mvCarpeta(n, x.dir) : mvArchivo(n, x.archivo));
  const h = {
    kind: 'directory', name: nombre,
    async getDirectoryHandle(n, op) {
      const x = nodo.get(n);
      if (x && x.dir) return hijo(n, x);
      throw mvError(op && op.create ? 'NotAllowedError' : 'NotFoundError', op && op.create ? MV_NO_ESCRIBE : n);
    },
    async getFileHandle(n, op) {
      const x = nodo.get(n);
      if (x && x.archivo) return hijo(n, x);
      throw mvError(op && op.create ? 'NotAllowedError' : 'NotFoundError', op && op.create ? MV_NO_ESCRIBE : n);
    },
    async removeEntry() { throw mvError('NotAllowedError', MV_NO_ESCRIBE); },
    async *entries() { for (const [n, x] of nodo) yield [n, hijo(n, x)]; },
    async *keys() { for (const n of nodo.keys()) yield n; },
    async *values() { for (const [n, x] of nodo) yield hijo(n, x); },
    queryPermission: async () => 'granted', requestPermission: async () => 'granted',
    isSameEntry: async (o) => o === h
  };
  h[Symbol.asyncIterator] = h.entries;
  return h;
}
// {"publicado/x.json": {m, d}} → el árbol de carpetas
function mvArbol(archivos) {
  const raiz = new Map();
  Object.keys(archivos).forEach((ruta) => {
    const partes = ruta.split('/');
    let nodo = raiz;
    partes.slice(0, -1).forEach((p) => {
      if (!nodo.has(p)) nodo.set(p, { dir: new Map() });
      nodo = nodo.get(p).dir;
    });
    nodo.set(partes[partes.length - 1], { archivo: archivos[ruta] });
  });
  return raiz;
}

// ---- La nube: el Portal en Cloudflare (migración en paralelo, etapa 2) -----------------------------------------
/* En la dirección de Cloudflare (Visualizador Web/nube/), el Worker trae este mismo Portal desde GitHub y además
   entrega lo que el PC sube de la carpeta de Intercambio (Sistema Intercambio/nube.py: lo mismo que el resumen del
   teléfono, archivo por archivo y sin cifrar, porque Access ya cerró la puerta). Se baja el índice (rutas y huellas)
   y solo los archivos que cambiaron desde la lectura anterior, en lotes. Con eso se arma la misma carpeta de mentira.
   En GitHub Pages esto no corre: nbActiva() mira la dirección (o quempin_portal_nube = '1', para las pruebas). */
const NB_LOTE = 40;
const nb = { archivos: new Map(), revisado: 0, cambio: null, n: 0 };      // ruta → { sha, m, d }; cambio y n: hasta dónde se leyó el índice
function nbActiva() {
  if (/\.workers\.dev$/i.test(location.hostname)) return true;
  try { return localStorage.getItem('quempin_portal_nube') === '1'; } catch (e) { return false; }
}
// Trae el índice y solo los archivos que cambiaron. true si pudo; false sin red o con la sesión de Access vencida
// (el pedido termina en otra página). Lo que este navegador acaba de escribir ya está en nb.archivos.
// Una sola lectura a la vez (las vistas que revisan solas llaman juntas), y una lectura que se cruzó con un guardado
// de este navegador (nb.gen) no se aplica: su índice es de antes y borraría de nb.archivos lo recién guardado.
nb.gen = 0;
nb.trayendo = null;
function nbTraer() {
  if (!nb.trayendo) nb.trayendo = nbTraerUna().finally(() => { nb.trayendo = null; });
  return nb.trayendo;
}
const NB_ESPERA_MS = 15000;     // una conexión colgada (cambio de red en el teléfono) no detiene todo: se corta y se reintenta
async function nbTraerUna() {
  const gen = nb.gen;
  try {
    const desde = nb.cambio && nb.archivos.size ? '?desde=' + encodeURIComponent(nb.cambio) + (nb.n ? '&n=' + nb.n : '') : '';
    const r = await fetch('/api/datos/indice' + desde, { cache: 'no-store', credentials: 'same-origin', signal: AbortSignal.timeout(NB_ESPERA_MS) });
    if (!r.ok) return false;
    const indice = await r.json();
    // Nada cambió desde la última vez: el Worker lo dice leyendo una sola fila (D1 gratis cuenta filas leídas)
    if (indice && indice.igual) { if (nb.gen === gen) nb.leido = Date.now(); return true; }
    const hay = indice && indice.archivos && typeof indice.archivos === 'object' ? indice.archivos : null;
    // Parcial: solo lo que cambió desde nb.n, y lo que se quitó. Completo: lo que no viene ya no está.
    const parcial = !!(indice && indice.parcial);
    if (!hay || (!parcial && !Object.keys(hay).length)) return false;
    const faltan = Object.keys(hay).filter((ruta) => (nb.archivos.get(ruta) || {}).sha !== hay[ruta].sha);
    for (let i = 0; i < faltan.length; i += NB_LOTE) {
      const l = await fetch('/api/datos/archivos', {
        method: 'POST', cache: 'no-store', credentials: 'same-origin', signal: AbortSignal.timeout(NB_ESPERA_MS),
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rutas: faltan.slice(i, i + NB_LOTE) })
      });
      if (!l.ok) return false;
      const lote = await l.json();
      if (nb.gen !== gen) { nb.leido = 0; return true; }      // se guardó algo mientras tanto: la próxima vez se relee
      for (const [ruta, e] of Object.entries(lote)) nb.archivos.set(ruta, e);
    }
    if (nb.gen !== gen) { nb.leido = 0; return true; }
    if (parcial) for (const ruta of indice.quitados || []) nb.archivos.delete(ruta);
    else for (const ruta of [...nb.archivos.keys()]) if (!hay[ruta]) nb.archivos.delete(ruta);
    nb.revisado = Date.parse(indice.revisado) || 0;
    nb.cambio = indice.cambio || null;
    nb.n = indice.n || 0;
    nb.leido = Date.now();
    return true;
  } catch (e) {
    console.warn('Nube:', e);
    return false;
  }
}
// Solo lectura (si no se puede guardar en la nube): la carpeta de mentira del teléfono
async function nbAbrir() {
  if (!await nbTraer()) return null;
  const archivos = {};
  nb.archivos.forEach((e, ruta) => { archivos[ruta] = { m: e.m, d: e.d }; });
  return mvCarpeta('Intercambio', mvArbol(archivos));
}

/* Etapa 3: leer y guardar en la nube. Una carpeta con la forma de la del navegador (como gxCarpetaRW de graph.js),
   armada desde nb.archivos: lo que se lee viene del índice (revisado como máximo cada NB_VIDA ms) y lo que se guarda
   va a /api/archivo, que lo deja en la cola hasta que el PC lo pone en la carpeta del equipo (Sistema Intercambio/
   nube.py) y lo muestra al tiro. Solo se guardan las rutas de Visualizador Web/nube/src/rutas.js (lo demás: 403). */
const NB_VIDA = 10000;
nb.leido = 0;
nb.carpetas = new Set();      // carpetas creadas aquí que todavía no tienen archivos
const nbError = (nombre, msg) => new DOMException(msg, nombre);
async function nbFresco() { if (Date.now() - nb.leido > NB_VIDA) await nbTraer(); }
function nbContenido(prefijo) {
  const dirs = new Set(), archivos = new Set();
  const mirar = (ruta, esArchivo) => {
    if (!ruta.startsWith(prefijo)) return;
    const resto = ruta.slice(prefijo.length);
    const i = resto.indexOf('/');
    if (i < 0) { if (resto) (esArchivo ? archivos : dirs).add(resto); } else dirs.add(resto.slice(0, i));
  };
  nb.archivos.forEach((e, ruta) => mirar(ruta, true));
  nb.carpetas.forEach((c) => mirar(c, false));
  return { dirs, archivos };
}
async function nbGuardar(ruta, blob) {
  const json = /\.json$/i.test(ruta);
  let datos = null;
  let cuerpo = blob;
  if (json) {
    cuerpo = await blob.text();
    try { datos = JSON.parse(rcSinBom(cuerpo)); } catch (e) { throw nbError('InvalidModificationError', 'No es un JSON válido: ' + ruta); }
  }
  const r = await fetch('/api/archivo?ruta=' + encodeURIComponent(ruta), {
    method: 'PUT', cache: 'no-store', credentials: 'same-origin',
    headers: { 'Content-Type': json ? 'application/json' : (blob.type || 'application/octet-stream') }, body: cuerpo
  });
  if (!r.ok) throw nbError('NotAllowedError', 'La nube no guardó ' + ruta + ' (' + r.status + ')');
  const { sha } = await r.json();
  nb.gen++;
  if (json) nb.archivos.set(ruta, { sha, m: Date.now(), d: datos });
}
function nbArchivoRW(ruta, nombre) {
  const h = {
    kind: 'file', name: nombre, nbRuta: ruta,
    async getFile() {
      await nbFresco();
      const e = nb.archivos.get(ruta);
      if (!e) throw nbError('NotFoundError', nombre);
      return new File([JSON.stringify(e.d)], nombre, { type: 'application/json', lastModified: e.m || 0 });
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
        async close() { await nbGuardar(ruta, new Blob(partes)); }
      };
    },
    queryPermission: async () => 'granted', requestPermission: async () => 'granted',
    isSameEntry: async (o) => !!o && o.nbRuta === ruta
  };
  return h;
}
function nbCarpetaRW(prefijo, nombre) {
  const h = {
    kind: 'directory', name: nombre, nbPrefijo: prefijo,
    async getDirectoryHandle(n, op) {
      await nbFresco();
      const c = nbContenido(prefijo);
      if (c.archivos.has(n)) throw nbError('TypeMismatchError', n);
      if (!c.dirs.has(n)) {
        if (!(op && op.create)) throw nbError('NotFoundError', n);
        nb.carpetas.add(prefijo + n + '/');
      }
      return nbCarpetaRW(prefijo + n + '/', n);
    },
    async getFileHandle(n, op) {
      await nbFresco();
      const c = nbContenido(prefijo);
      if (c.dirs.has(n)) throw nbError('TypeMismatchError', n);
      if (!c.archivos.has(n) && !(op && op.create)) throw nbError('NotFoundError', n);
      return nbArchivoRW(prefijo + n, n);
    },
    async removeEntry(n) {
      const ruta = prefijo + n;
      const r = await fetch('/api/archivo?ruta=' + encodeURIComponent(ruta), { method: 'DELETE', cache: 'no-store', credentials: 'same-origin' });
      if (!r.ok) throw nbError('NotAllowedError', 'La nube no borró ' + ruta + ' (' + r.status + ')');
      nb.gen++;
      nb.archivos.delete(ruta);
      [...nb.archivos.keys()].forEach((k) => { if (k.startsWith(ruta + '/')) nb.archivos.delete(k); });
      [...nb.carpetas].forEach((k) => { if (k.startsWith(ruta + '/')) nb.carpetas.delete(k); });
    },
    async *entries() {
      await nbFresco();
      const c = nbContenido(prefijo);
      for (const d of c.dirs) yield [d, nbCarpetaRW(prefijo + d + '/', d)];
      for (const a of c.archivos) yield [a, nbArchivoRW(prefijo + a, a)];
    },
    async *keys() { for await (const [n] of h.entries()) yield n; },
    async *values() { for await (const [, x] of h.entries()) yield x; },
    queryPermission: async () => 'granted', requestPermission: async () => 'granted',
    isSameEntry: async (o) => !!o && o.nbPrefijo === prefijo
  };
  h[Symbol.asyncIterator] = h.entries;
  return h;
}
// ¿Esta carpeta es la de la nube? (lo que lee imágenes o pide permiso de carpeta se porta distinto ahí)
const nbEsNube = (dir) => !!dir && typeof dir.nbPrefijo === 'string';
// Lo que la nube no guarda (fotos, copias y PDF): con la cuenta Microsoft 365 se baja de la carpeta en SharePoint
// (gxBajarRuta, graph.js). Lo usan el Pañol, Revisar documentos y Rendiciones.
const nbPorSharepoint = () => nbEsNube(rc.dir) && typeof gxHayCuenta === 'function' && gxHayCuenta();
// La carpeta de la nube para guardar desde otra vista: la del Recorrido si ya está abierta, si no una nueva; null si
// no está en la nube, no responde o el Portal está usando otra carpeta en la que puede guardar (SharePoint, la del
// computador): ahí se sigue guardando, para no leer de un lado y guardar en otro.
async function nbCarpetaParaGuardar() {
  if (!nbActiva()) return null;
  if (nbEsNube(rc.dir)) return rc.dir;
  if (rc.dir && rcEscribe()) return null;
  return nbAbrirRW();
}
// La carpeta de la nube para leer y guardar, o null (sin red, sesión vencida): entonces se sigue como antes.
async function nbAbrirRW() {
  if (!await nbTraer()) return null;
  return nbCarpetaRW('', 'Intercambio');
}

// ---- Bajar y abrir el resumen -----------------------------------------------------------------------------------
function mvClave() {
  let b64 = null;
  try { b64 = localStorage.getItem(MV_CLAVE); } catch (e) { /* sin almacenamiento */ }
  if (!b64) return null;
  try { return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)); } catch (e) { return null; }
}
const mvPuedeAbrir = () => !!(window.crypto && crypto.subtle && typeof DecompressionStream === 'function' && window.QuempinCandado);
async function mvBajar(ruta, cache) {
  const r = await fetch(MV_DATOS + ruta, { cache });
  if (!r.ok) { const e = new Error('No está ' + ruta + ' (' + r.status + ')'); e.falta = r.status === 404 ? 'sin-resumen' : 'red'; throw e; }
  return r.json();
}
// Una parte ya abierta no se vuelve a descifrar mientras no cambie su huella
async function mvParte(nombre, huella, clave) {
  const ya = mv.partes.get(nombre);
  if (ya && ya.huella === huella) return ya.archivos;
  const sobre = await mvBajar(nombre + '.json?v=' + encodeURIComponent(huella), 'default');
  let plano;
  try { plano = await QuempinCandado.descifrarBytes(clave, sobre); } catch (e) { const x = new Error('La clave no abre el resumen'); x.falta = 'clave'; throw x; }
  const archivos = (JSON.parse(new TextDecoder('utf-8').decode(plano)) || {}).archivos || {};
  mv.partes.set(nombre, { huella, archivos });
  return archivos;
}
/* La carpeta de mentira, o null con mv.falta: 'sin-resumen' (no hay o no se pudo bajar), 'clave' (el navegador no
   recuerda la contraseña o ya no abre) o 'navegador' (no puede descifrar). */
async function mvCargar() {
  if (!mvPuedeAbrir()) { mv.falta = 'navegador'; return null; }
  try {
    mv.indice = await mvBajar('indice.json', 'no-cache');
    mv.revisado = Date.parse(mv.indice.revisado) || 0;
    const clave = mvClave();
    if (!clave) { mv.falta = 'clave'; return null; }
    const archivos = {};
    for (const [nombre, huella] of Object.entries(mv.indice.partes || {})) Object.assign(archivos, await mvParte(nombre, huella, clave));
    mv.falta = null;
    return mvCarpeta('Intercambio', mvArbol(archivos));
  } catch (e) {
    mv.falta = e.falta || 'sin-resumen';
    if (!e.falta) console.warn('Resumen del teléfono:', e);
    return null;
  }
}
/* Lo que rcCargar usa cuando no hay carpeta: el resumen, si este navegador puede abrirlo. Sin showDirectoryPicker se
   intenta siempre; en Chrome o Edge sin la carpeta conectada, solo si el navegador ya recuerda la contraseña (si no,
   se ve lo de siempre: «conecta la carpeta»). */
async function mvAbrir(por) {
  // En la nube (Cloudflare, detrás de Access): los datos que el PC sube cada 5 minutos, sin la contraseña
  if (nbActiva()) {
    const d = await nbAbrir();
    if (d) { mv.activo = true; mv.fuente = 'nube'; mv.falta = null; mv.revisado = nb.revisado; mvPintar(); return d; }
  }
  // Primero SharePoint con la cuenta (js/graph.js, 2026-12-01), si está encendido: datos al día, sin la contraseña
  if (gxEncendido()) {
    const d = await gxAbrir();
    if (d) { mv.activo = true; mv.fuente = 'sharepoint'; mv.falta = null; mv.revisado = Date.now(); mvPintar(); return d; }
  }
  mv.fuente = 'resumen';
  if (por !== 'navegador' && !mvClave()) { mv.activo = false; mvPintar(); return null; }
  const dir = await mvCargar();
  mv.activo = !!dir;
  mvPintar();
  return dir;
}
function mvSoltar() {
  if (!mv.activo && !mv.falta) return;
  mv.activo = false;
  mv.falta = null;
  mvPintar();
}
// También «solo ve» de los accesos (js/accesos.js): la herramienta a la vista se ve, pero esta persona no la cambia.
const soloLectura = () => mv.activo || accSoloVer();
// Cada cambio pasa por aquí: con el resumen, no se hace y se dice por qué. Devuelve true si se frenó.
function mvNoSe() {
  if (!mv.activo && accSoloVer()) {
    avisar('Solo lectura: con tu acceso esta herramienta se ve, pero no se cambia. Si necesitas cambiar algo, pídeselo a un administrador.');
    return true;
  }
  if (!mv.activo) return false;
  avisar('Solo lectura: aquí se ven los datos de la carpeta del equipo, pero no se cambian. Para cambiarlos, usa el Portal en un computador con la carpeta conectada.');
  return true;
}

/* Un diálogo con los datos de algo (un requerimiento, un gasto) se abre igual para mirarlo; en solo lectura sus campos
   quedan sin poder tocarse y portal.css esconde lo que guarda o borra (dialog.solo-ver). Se llama justo antes de abrirlo. */
function mvSoloVer(dlg) {
  const si = soloLectura();
  dlg.classList.toggle('solo-ver', si);
  dlg.querySelectorAll('input, select, textarea').forEach((e) => {
    if (si && !e.disabled) { e.disabled = true; e.dataset.mvApagado = '1'; }
    else if (!si && e.dataset.mvApagado) { e.disabled = false; delete e.dataset.mvApagado; }
    // El texto de ayuda de un campo vacío («Comuna de los trabajos») parecería un dato: se ve «—»
    if (!('placeholder' in e)) return;
    if (si && e.dataset.mvAyuda === undefined) { e.dataset.mvAyuda = e.placeholder || ''; e.placeholder = '—'; }
    else if (!si && e.dataset.mvAyuda !== undefined) { e.placeholder = e.dataset.mvAyuda; delete e.dataset.mvAyuda; }
  });
}

// ---- La franja «Solo lectura · datos de las HH:MM» ---------------------------------------------------------------
function mvHora() {
  const d = new Date(mv.revisado);
  const hh = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  const hoy = new Date();
  if (d.toDateString() === hoy.toDateString()) return 'de las ' + hh;
  return 'del ' + d.toLocaleDateString('es-CL', { weekday: 'short', day: 'numeric', month: 'short' }) + ', ' + hh;
}
function mvPintar() {
  const f = $('#mvFranja');
  const clave = mv.falta === 'clave' && !!mv.indice;
  f.hidden = !mv.activo && !clave;
  document.documentElement.classList.toggle('solo-lectura', soloLectura());
  if (f.hidden) return;
  const min = (Date.now() - mv.revisado) / 60000;
  const viejo = mv.activo && min > MV_VIEJO_MIN;
  f.classList.toggle('viejo', viejo);
  $('#mvTexto').textContent = mv.activo
    ? 'Solo lectura · ' + (mv.fuente === 'sharepoint' ? 'SharePoint, ' : mv.fuente === 'nube' ? 'nube, ' : '') + 'datos ' + mvHora() + (viejo ? ' (hace ' + (min < 48 * 60 ? Math.round(min / 60) + ' h' : Math.round(min / 1440) + ' días') + ')' : '')
    : 'Escribe la contraseña del equipo para ver los datos';
  $('#mvFranja').title = mv.activo
    ? (mv.fuente === 'nube'
      ? 'Portal en la nube (prueba): se ven los datos que el computador del procesador sube cada 5 minutos. '
      : 'En este navegador no se abre la carpeta del equipo: se ve un resumen que el computador del procesador sube cada media hora. ')
      + (viejo ? 'Tiene más de 2 horas: ese computador puede estar apagado o sin conexión.' : 'Aquí no se cambia nada.')
    : 'La misma contraseña de los tableros: se escribe una vez en este navegador.';
  $('#mvEntrar').hidden = !clave;
}
// La contraseña: se deriva la clave como en los tableros (misma sal), se prueba con la parte más chica y se recuerda
async function mvEntrar(ev) {
  ev.preventDefault();
  if (mv.entrando || !mv.indice) return;
  const campo = $('#mvContrasena');
  const boton = $('#mvEntrar button');
  mv.entrando = true;
  boton.disabled = true;
  try {
    const partes = Object.entries(mv.indice.partes || {});
    const [nombre] = partes.find(([n]) => n === 'estado') || partes[0];
    const sobre = await mvBajar(nombre + '.json?v=' + encodeURIComponent(mv.indice.partes[nombre]), 'default');
    const clave = await QuempinCandado.derivar(campo.value, sobre);
    await QuempinCandado.descifrarBytes(clave, sobre);
    try { localStorage.setItem(MV_CLAVE, btoa(String.fromCharCode(...clave))); } catch (e) { /* sin almacenamiento */ }
    campo.value = '';
    mv.falta = null;
    rcCargar();
  } catch (e) {
    avisar('Contraseña incorrecta. Intenta de nuevo.');
    campo.select();
  }
  mv.entrando = false;
  boton.disabled = false;
}
function mvPreparar() {
  $('#mvEntrar').addEventListener('submit', mvEntrar);
  // La hora envejece sola: «hace 3 h» sin esperar otra lectura
  setInterval(() => { if (mv.activo) mvPintar(); }, 60000);
}
