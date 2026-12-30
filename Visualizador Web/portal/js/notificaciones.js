/* Portal QUEMPIN — Notificaciones (nt*, nt): la campana de la cabecera, los avisos al equipo y la franja de lo importante.
   Script clásico, sin función que lo envuelva: lo de primer nivel es común a todos los js/ y se cargan en el orden de
   index.html (después de recorrido.js, planificacion.js, meses.js y ejecucion.js, de los que lee lo que ya cargaron). */
'use strict';

// ---- Notificaciones (2026-12-28) ------------------------------------------------------------------------------
/* Pedido del usuario (2026-12-18): «un botón de notificaciones para cada usuario; habrá notificaciones específicas y
   generales: si es un aviso global, o si es un proyecto del cual el usuario está encargado». Decidió:
   - Las de sus proyectos (los que tiene a cargo, rcMia): los datos por revisar del Recorrido, lo que le asignan (quedar
     a cargo, un pendiente «Lo hace XX», un día o un mes de la Planificación), las fechas de los próximos 2 días (cierre,
     visita, término) y lo que otra persona cambió en ellos (Ejecución y Planificación, los últimos 7 días).
   - Los avisos al equipo: los dan CM (encargado del Portal), NB y ES (administradores); REG.avisan y los
     administradores de accesos. Los demás solo los leen.
   - Leídas por persona, en todos los computadores: publicado/notificaciones/<dispositivo>.json (esquema
     notificaciones-leidas), la unión de todos los navegadores. En el teléfono solo se ven.
   De las maquetas (Documentación/Planes y análisis/2026-12-18-notificaciones-portal-maquetas.html): la lista única de
   B (el equipo arriba, lo tuyo por día) con la franja y lo urgente en rojo de D.
   Los avisos van en publicado/avisos/<dispositivo>.json (esquema avisos-equipo): en cada id manda el cambio más
   reciente, también si es quitarlo. Ninguna notificación se guarda: se arman en el navegador con lo que ya leyó el
   Portal (rc.tarjetas, ej.datos, planif.semanas, pmes). Solo se guarda qué leyó cada uno. */
const NT_AVISOS = 'avisos';               // publicado/avisos/<dispositivo>.json
const NT_LEIDAS = 'notificaciones';       // publicado/notificaciones/<dispositivo>.json
const NT_DIAS_FECHA = 2;                  // una fecha avisa desde 2 días antes (pedido del usuario)
const NT_DIAS_CAMBIO = 7;                 // lo cambiado por otro, de los últimos 7 días
const NT_DIAS_LEIDAS = 14;                // lo leído se sigue viendo, en gris, hasta 14 días
const NT_DIAS_HASTA = 90;                 // un aviso se ve como mucho 90 días
const NT_DIAS_OLVIDAR = 120;              // las leídas que ya no pueden volver se borran del archivo después de 120 días
const NT_RELEER_SEG = 60;                 // cada cuánto se releen los avisos y las leídas
const NT_MAX = 60;                        // lo que se muestra en el panel
const NT_ID_AVISO = /^[a-z0-9]{6,40}$/;
const NT_INI = /^[A-Z]{2,3}$/;
const NT_DIA = /^\d{4}-\d{2}-\d{2}$/;
const LS_NT_VISTO = 'quempin_portal_notif_visto';   // id → cuándo se vio por primera vez (lo que no trae su hora)
const ntGrupo = () => ({ archivos: new Map(), mias: new Map(), ef: new Map() });
const nt = {
  avisos: ntGrupo(),        // id → aviso
  leidas: ntGrupo(),        // «CM|aviso:abc» → { usuario, id, t }
  lista: [],                // las notificaciones de quien trabaja, ya ordenadas
  leida: 0, leyo: false,    // cuándo se intentó leer la carpeta; si alguna vez se pudo
  leyendo: null, guardando: false, porGuardar: new Set(), error: null,
  editando: null            // el aviso que se está escribiendo (null = uno nuevo)
};
// Quién puede dar avisos al equipo: los del registro y los administradores de accesos
const ntAvisan = () => [...new Set((Array.isArray(REG.avisan) ? REG.avisan : []).concat(accAdministradores()))];
const ntPuedeAvisar = (ini) => !!ini && ntAvisan().includes(ini);

// ---- Leer y guardar en la carpeta del equipo ---------------------------------------------------------------------
const ntInstante = (x, tope) => typeof x === 'string' && PL_INSTANTE.test(x) && x <= tope;
const ntTope = () => new Date(Date.now() + 365 * DIA).toISOString();     // un reloj muy adelantado no manda para siempre
function ntSobreValido(sobre, tipo) {
  const d = sobre && sobre.esquema === 'quempin.intercambio/1' && sobre.herramienta === 'portal' && sobre.tipo === tipo ? sobre.datos : null;
  return d && typeof d === 'object' ? d : null;
}
function ntLeerAvisos(sobre) {
  const d = ntSobreValido(sobre, 'avisos-equipo');
  if (!d || !Array.isArray(d.avisos)) return null;
  const de = texto(d.dispositivo).slice(0, 24);
  const tope = ntTope();
  const m = new Map();
  d.avisos.slice(0, 2000).forEach((x) => {
    if (!x || !NT_ID_AVISO.test(texto(x.id)) || !ntInstante(x.t, tope) || !NT_INI.test(texto(x.por)) || !NT_DIA.test(texto(x.hasta))) return;
    const txt = texto(x.texto).slice(0, 500);
    if (!txt) return;
    const para = Array.isArray(x.para) ? [...new Set(x.para.map(texto).filter((p) => NT_INI.test(p)))].slice(0, 20) : [];
    plPoner(m, x.id, { id: x.id, texto: txt, para, hasta: x.hasta, importante: x.importante === true, activo: x.activo !== false,
      creado: ntInstante(x.creado, tope) ? x.creado : x.t, t: x.t, por: x.por, de });
  });
  return m;
}
function ntLeerLeidas(sobre) {
  const d = ntSobreValido(sobre, 'notificaciones-leidas');
  if (!d || !Array.isArray(d.leidas)) return null;
  const de = texto(d.dispositivo).slice(0, 24);
  const tope = ntTope();
  const m = new Map();
  d.leidas.slice(0, 20000).forEach((x) => {
    const id = texto(x && x.id);
    if (!x || !NT_INI.test(texto(x.usuario)) || id.length < 3 || id.length > 200 || !ntInstante(x.t, tope)) return;
    plPoner(m, x.usuario + '|' + id, { usuario: x.usuario, id, t: x.t, de });
  });
  return m;
}
const NT_TIPOS = {
  [NT_AVISOS]: { grupo: () => nt.avisos, leer: ntLeerAvisos, tipo: 'avisos-equipo', campo: 'avisos' },
  [NT_LEIDAS]: { grupo: () => nt.leidas, leer: ntLeerLeidas, tipo: 'notificaciones-leidas', campo: 'leidas' }
};
async function ntCarpeta(dir, nombre, crear) {
  try { return await (await dir.getDirectoryHandle('publicado', { create: crear })).getDirectoryHandle(nombre, { create: crear }); }
  catch (e) { if (crear || !e || e.name !== 'NotFoundError') throw e; return null; }      // no existe: todavía nadie escribió nada
}
function ntUnir(g) {
  const ef = new Map();
  [...g.archivos.values()].map((a) => a.m).concat([g.mias]).forEach((m) => m.forEach((e, k) => plPoner(ef, k, e)));
  g.ef = ef;
}
// Lee los archivos que cambiaron desde la última vez. Devuelve si algo cambió.
async function ntLeerCarpeta(dir, nombre) {
  const c = NT_TIPOS[nombre], g = c.grupo();
  const carpeta = await ntCarpeta(dir, nombre, false);
  let cambio = false;
  const vistos = new Set();
  if (carpeta) {
    for await (const [n, h] of carpeta.entries()) {
      if (h.kind !== 'file' || !/\.json$/i.test(n)) continue;
      vistos.add(n);
      let f;
      try { f = await h.getFile(); } catch (e) { continue; }
      const previo = g.archivos.get(n);
      if (previo && previo.lm === f.lastModified && previo.size === f.size) continue;
      let r = null;
      try { r = c.leer(JSON.parse(rcSinBom(await f.text()))); } catch (e) { r = null; }   // a medio sincronizar
      if (!r) continue;
      g.archivos.set(n, { m: r, lm: f.lastModified, size: f.size });
      cambio = true;
      r.forEach((e) => { planif.reloj = Math.max(planif.reloj, Date.parse(e.t)); });
      if (n === plNombreArchivo()) r.forEach((e, k) => plPoner(g.mias, k, e));     // otra pestaña de este navegador
    }
  }
  g.archivos.forEach((x, n) => { if (!vistos.has(n)) { g.archivos.delete(n); cambio = true; } });
  ntUnir(g);
  return cambio;
}
async function ntEscribir(dir, nombre) {
  const c = NT_TIPOS[nombre], g = c.grupo();
  const carpeta = await ntCarpeta(dir, nombre, true);
  const archivo = plNombreArchivo();
  try {
    const f = await (await carpeta.getFileHandle(archivo)).getFile();
    const r = c.leer(JSON.parse(rcSinBom(await f.text())));
    if (r) r.forEach((e, k) => plPoner(g.mias, k, e));
  } catch (e) { /* todavía no existe */ }
  if (nombre === NT_LEIDAS) ntOlvidarViejas();
  const sinDe = (e) => { const x = Object.assign({}, e); delete x.de; return x; };   // el dispositivo ya va arriba
  const sobre = { esquema: 'quempin.intercambio/1', herramienta: 'portal', tipo: c.tipo, generado: new Date().toISOString(),
    autor: estado.usuario || '', datos: { dispositivo: plDispositivo(), [c.campo]: [...g.mias.values()].map(sinDe) } };
  await exigirEsquema(dir, c.tipo, sobre);
  const h = await carpeta.getFileHandle(archivo, { create: true });
  const w = await h.createWritable();
  await w.write(JSON.stringify(sobre, null, 1));
  await w.close();
  const f = await h.getFile();
  g.archivos.set(archivo, { m: c.leer(sobre), lm: f.lastModified, size: f.size });
  ntUnir(g);
}
/* Lo leído que ya no puede volver a aparecer (una fecha que pasó, un cambio de hace semanas, un aviso vencido) sale del
   archivo pasados 120 días. Lo del Recorrido, quedar a cargo y los pendientes se guardan siempre: siguen vigentes
   mientras el proyecto exista, y sin su marca volverían como nuevos. */
function ntOlvidarViejas() {
  const limite = new Date(Date.now() - NT_DIAS_OLVIDAR * DIA).toISOString();
  nt.leidas.mias.forEach((e, k) => { if (e.t < limite && /^(fecha|plan|mes|cambio|aviso):/.test(e.id)) nt.leidas.mias.delete(k); });
}
function ntCargar() {
  if (nt.leyendo) return nt.leyendo;
  const dir = rc.dir;
  if (!dir) { ntPintar(); return Promise.resolve(); }
  nt.leyendo = (async () => {
    await ntLeerCarpeta(dir, NT_AVISOS);
    await ntLeerCarpeta(dir, NT_LEIDAS);
    nt.error = null;
    nt.leyo = true;
  })().catch((e) => { console.error(e); nt.error = e; }).then(() => {
    nt.leyendo = null;
    nt.leida = Date.now();
    // El Recorrido cambió de carpeta mientras se leía (con SharePoint, la primera vuelta es la guardada y puede no tener
    // permiso, 2026-12-30): lo que vale, también para guardar, es la de ahora
    if (rc.dir && rc.dir !== dir) { ntCargar(); return; }
    if (nt.porGuardar.size && !nt.guardando && !nt.error) ntGuardar();
    ntPintar();
  });
  return nt.leyendo;
}
async function ntGuardar() {
  if (nt.guardando || !nt.porGuardar.size) return;
  if (!rcEscribe()) return;       // el teléfono o sin la carpeta: queda en esta visita
  nt.guardando = true;
  // Lo que se pide mientras se guarda (marcar leído y dar un aviso, uno tras otro) se guarda en la vuelta siguiente
  while (nt.porGuardar.size) {
    const cuales = [...nt.porGuardar];
    nt.porGuardar.clear();
    try {
      for (const n of cuales) await ntEscribir(rc.dir, n);
    } catch (e) {
      console.error(e);
      cuales.forEach((n) => nt.porGuardar.add(n));      // se intenta de nuevo en la próxima lectura
      avisar(e && /esquema/.test(e.message) ? e.message : 'No se guardaron las notificaciones: revisa que OneDrive esté funcionando.');
      break;
    }
  }
  nt.guardando = false;
}
// El Recorrido terminó de leer la carpeta (y con él, rc.dir): los avisos y las leídas
function ntAlRecorrido() { ntCargar(); }

// ---- Las notificaciones de quien trabaja (solo calcula) ----------------------------------------------------------
const ntLeida = (id, ini) => nt.leidas.ef.has((ini || estado.usuario) + '|' + id);
// Una huella corta y fija de un texto (el id de un dato por revisar del Recorrido)
function ntHuella(s) {
  let h = 5381;
  for (const ch of String(s)) h = ((h * 33) ^ ch.codePointAt(0)) >>> 0;
  return h.toString(36);
}
const ntDiaTexto = (d) => (d === 0 ? 'hoy' : d === 1 ? 'mañana' : 'pasado mañana');
const ntHora = (f) => (f.getHours() || f.getMinutes() ? ' a las ' + f.getHours() + ':' + dos(f.getMinutes()) : '');
const ntDiaCorto = (iso) => {
  const f = plDesdeISO(iso);
  return f ? NT_DIAS_CORTOS[(f.getDay() + 6) % 7] + ' ' + rcCorta(f, new Date()) : iso;
};
const NT_DIAS_CORTOS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'];
function ntArmar() {
  const yo = estado.usuario;
  const hoy = new Date();
  const hoyISO = plISO(hoy);
  const lista = [];
  // Los avisos al equipo: solo los de quien puede darlos, vigentes y para todos o para esta persona
  nt.avisos.ef.forEach((a) => {
    if (!a.activo || a.hasta < hoyISO || !ntPuedeAvisar(a.por)) return;
    if (a.para.length && a.por !== yo && !a.para.includes(yo)) return;
    lista.push({ id: 'aviso:' + a.id, tipo: 'equipo', texto: a.texto, quien: a.por, importante: a.importante, t: a.creado, aviso: a });
  });
  if (!yo) return lista;      // sin usuario no hay «tus proyectos»
  const tarjetas = rc.tarjetas || [];
  const porClave = new Map();
  tarjetas.forEach((t) => [t.clave].concat(rcClavesCierre(t)).forEach((k) => { if (k && !porClave.has(k)) porClave.set(k, t); }));
  const mias = tarjetas.filter((t) => rcMia(t) && !t.antiguo && t.etapa !== 'cierre');
  const misClaves = new Set();
  mias.forEach((t) => [t.clave].concat(rcClavesCierre(t)).forEach((k) => misClaves.add(k)));
  const irProyecto = (t) => (t.etapa === 'ejecucion' ? RC_IR.ejecucion(t.clave) : t.accion && t.accion.ir) || null;
  // «Quedaste a cargo»: la primera vez que esta persona ve la campana, lo que ya tenía no es nuevo (ntBase)
  const base = [...nt.leidas.ef.values()].some((e) => e.usuario === yo && e.id.startsWith('cargo:'));
  mias.forEach((t) => {
    const k = t.clave;
    [['cierre', t.cierre, 'Cierra'], ['visita', t.visita, 'Visita a terreno'], ['termino', t.fin, 'Termina']].forEach(([tipo, f, nom]) => {
      if (!f) return;
      const d = rcDias(f, hoy);
      if (d < 0 || d > NT_DIAS_FECHA) return;
      if ((tipo === 'cierre' || tipo === 'visita') && !RC_ANTES_DE_OFERTAR.includes(t.etapa) && !t.porEnviar) return;
      if (tipo === 'termino' && t.etapa !== 'ejecucion') return;
      lista.push({ id: 'fecha:' + tipo + ':' + k + ':' + plISO(f), tipo: 'fecha', urgente: true, proyecto: t,
        texto: nom + ' ' + ntDiaTexto(d) + ntHora(f), ir: irProyecto(t) });
    });
    t.avisos.forEach((a) => lista.push({ id: 'rc:' + k + ':' + ntHuella(a), tipo: 'revisar', proyecto: t, texto: a, ir: irProyecto(t) }));
    // Solo con las leídas ya leídas de la carpeta: antes, o si no se pudo leer, todo parecería la primera vez
    if (nt.leyo && (base || rcEscribe())) lista.push({ id: 'cargo:' + k, tipo: 'cargo', proyecto: t, texto: 'Quedaste a cargo de este proyecto', ir: irProyecto(t), base: !base });
  });
  // Lo de otros en mis proyectos, por proyecto, persona y día: «ES hizo 3 cambios»
  const desde = new Date(Date.now() - NT_DIAS_CAMBIO * DIA).toISOString();
  const cambios = new Map();
  const cambio = (clave, por, t, donde) => {
    if (!misClaves.has(clave) || !por || por === yo || t < desde) return;
    const dia = plISO(new Date(t));
    const id = 'cambio:' + clave + ':' + por + ':' + dia;
    const c = cambios.get(id) || { id, tipo: 'cambio', proyecto: porClave.get(clave), clave, quien: por, n: 0, t, donde: new Set() };
    c.n += 1;
    if (t > c.t) c.t = t;
    c.donde.add(donde);
    cambios.set(id, c);
  };
  // Proyectos en ejecución: los pendientes que me piden y lo anotado por otro
  if (typeof ej !== 'undefined' && ej.datos) {
    ej.datos.ef.forEach((e) => {
      if (!e || e.borrado) return;
      if (e.tipo === 'pendiente' && e.responsable === yo && !e.listo && e.por !== yo) {
        const t = porClave.get(e.proyecto);
        lista.push({ id: 'pend:' + e.id, tipo: 'asignado', proyecto: t, quien: e.por, t: e.creado,
          texto: (e.por ? e.por + ' te pidió' : 'Te toca') + ': «' + e.texto + '»', ir: t ? RC_IR.ejecucion(t.clave) : { herr: 'ejecucion' } });
      }
      cambio(e.proyecto, e.por, e.t, 'ejecucion');
    });
  }
  // La Planificación: los días y los meses que otro me asignó, y lo que otro planificó en mis proyectos
  const nombreDe = (clave, s) => { const t = porClave.get(clave); return t ? null : (s && s.proyectos && s.proyectos[clave] ? s.proyectos[clave].titulo : ''); };
  if (typeof planif !== 'undefined') {
    planif.semanas.forEach((s) => s.ef.asig.forEach((e) => {
      if (e.activa && e.persona === yo && e.por && e.por !== yo && e.dia >= hoyISO) {
        lista.push({ id: 'plan:' + e.dia + '|' + e.proyecto, tipo: 'asignado', proyecto: porClave.get(e.proyecto), titulo: nombreDe(e.proyecto, s.ef),
          quien: e.por, t: e.t, texto: e.por + ' te planificó el ' + ntDiaCorto(e.dia), ir: { herr: 'planificacion' } });
      }
      cambio(e.proyecto, e.por, e.t, 'planificacion');
    }));
  }
  if (typeof pmes !== 'undefined') {
    pmes.ef.asig.forEach((e) => {
      if (e.activa && e.persona === yo && e.por && e.por !== yo && e.mes >= hoyISO.slice(0, 7)) {
        lista.push({ id: 'mes:' + e.mes + '|' + e.proyecto, tipo: 'asignado', proyecto: porClave.get(e.proyecto), titulo: nombreDe(e.proyecto, pmes.ef),
          quien: e.por, t: e.t, texto: e.por + ' te asignó para ' + pmNombre(e.mes), ir: { herr: 'planificacion' } });
      }
      cambio(e.proyecto, e.por, e.t, 'planificacion');
    });
  }
  cambios.forEach((c) => {
    const donde = [...c.donde].map((d) => (d === 'ejecucion' ? 'Proyectos en ejecución' : 'la Planificación'));
    c.texto = c.quien + ' hizo ' + pl(c.n, 'cambio', 'cambios') + ' en ' + unir(donde);
    c.ir = c.donde.has('ejecucion') && c.proyecto ? RC_IR.ejecucion(c.proyecto.clave) : { herr: c.donde.has('ejecucion') ? 'ejecucion' : 'planificacion' };
    lista.push(c);
  });
  return lista;
}
// Lo que no trae su hora (una fecha, un dato por revisar, quedar a cargo) cuenta desde que este navegador lo vio
function ntConHora(lista) {
  const visto = leer(LS_NT_VISTO, {});
  const v = visto && typeof visto === 'object' && !Array.isArray(visto) ? visto : {};
  const ahora = Date.now();
  const ids = new Set();
  let cambio = false;
  lista.forEach((n) => {
    ids.add(n.id);
    if (!n.t) {
      if (!(v[n.id] > 0)) { v[n.id] = ahora; cambio = true; }
      n.t = new Date(v[n.id]).toISOString();
    }
  });
  Object.keys(v).forEach((id) => { if (!ids.has(id) && ahora - v[id] > 30 * DIA) { delete v[id]; cambio = true; } });
  if (cambio) guardar(LS_NT_VISTO, v);
  return lista;
}
function ntOrdenar(lista) {
  const yo = estado.usuario;
  lista.forEach((n) => { n.leida = !!yo && ntLeida(n.id); });
  const limite = new Date(Date.now() - NT_DIAS_LEIDAS * DIA).toISOString();
  // «Quedaste a cargo» leído ya no dice nada nuevo: el proyecto sigue en el Recorrido
  return lista.filter((n) => !(n.leida && n.tipo === 'cargo') && (!n.leida || n.t >= limite || n.urgente)).sort((a, b) => (a.leida - b.leida) || (b.t > a.t ? 1 : b.t < a.t ? -1 : 0));
}

// ---- Marcar leídas -------------------------------------------------------------------------------------------------
function ntMarcar(ids) {
  const yo = estado.usuario;
  if (!yo || !rcEscribe()) return false;
  let hay = false;
  ids.forEach((id) => {
    const k = yo + '|' + id;
    if (nt.leidas.ef.has(k)) return;
    const e = { usuario: yo, id, t: plAhora(), de: plDispositivo() };
    nt.leidas.mias.set(k, e);
    nt.leidas.ef.set(k, e);
    hay = true;
  });
  if (hay) { nt.porGuardar.add(NT_LEIDAS); ntGuardar(); }
  return hay;
}
// La primera vez de cada persona: lo que ya tenía a cargo no avisa (si no, llegarían todos sus proyectos de una vez)
function ntBase(lista) {
  const ids = lista.filter((n) => n.base).map((n) => n.id);
  if (ids.length) ntMarcar(ids);
}

// ---- Pintar: la campana, el panel y la franja --------------------------------------------------------------------
function ntPintar() {
  const btn = $('#btnNotif');
  if (!btn) return;
  let lista = ntConHora(ntArmar());
  ntBase(lista);
  lista = ntOrdenar(lista);
  nt.lista = lista;
  const sinLeer = estado.usuario ? lista.filter((n) => !n.leida).length : lista.length;
  const b = $('#ntCuenta');
  b.hidden = !sinLeer;
  b.textContent = sinLeer > 99 ? '99+' : String(sinLeer);
  btn.classList.toggle('hay', sinLeer > 0);
  btn.classList.toggle('urgente', lista.some((n) => n.urgente && !n.leida));
  const et = sinLeer ? 'Notificaciones: ' + pl(sinLeer, 'sin leer', 'sin leer') : 'Notificaciones';
  btn.setAttribute('aria-label', et);
  btn.title = et;
  ntPintarFranja();
  if (!$('#ntPanel').hidden) ntPintarPanel();
}
function ntPintarFranja() {
  const f = $('#ntFranja');
  const imp = nt.lista.filter((n) => n.tipo === 'equipo' && n.importante && !n.leida);
  f.hidden = !imp.length;
  if (!imp.length) return;
  const n = imp[0];
  $('#ntFranjaQuien').textContent = n.quien + ':';
  $('#ntFranjaTexto').textContent = n.texto;
  $('#ntFranjaMas').hidden = imp.length < 2;
  $('#ntFranjaMas').textContent = '+' + (imp.length - 1);
  f.dataset.id = n.id;
  // Sin poder marcarla (el teléfono, sin usuario), se cierra solo en esta visita
  $('#ntFranjaOk').textContent = estado.usuario && rcEscribe() ? 'Entendido' : 'Cerrar';
}
function ntProyectoEn(el, n) {
  const t = n.proyecto;
  if (t) el.append(conFicha(t.req, t.titulo || t.tag || t.clave, 'nt-proy', t.req ? null : t.tag || null));
  else if (n.titulo) el.append(crear('span', 'nt-proy', n.titulo));
}
const NT_ICONO = { equipo: 'campana', fecha: 'reloj', revisar: 'alerta', cargo: 'persona', asignado: 'calendario', cambio: 'lapiz' };
const NT_TIPO_TXT = { fecha: 'Fecha próxima', revisar: 'Dato por revisar', cargo: 'A tu cargo', asignado: 'Asignado a ti', cambio: 'Cambio de otra persona' };
function ntCuando(t) {
  const f = new Date(t);
  if (isNaN(f)) return '';
  const min = Math.round((Date.now() - f) / 60000);
  if (min < 1) return 'recién';
  if (min < 60) return 'hace ' + pl(min, 'minuto', 'minutos');
  return plCuando(t);
}
function ntItem(n) {
  const li = crear('li', 'nt-item' + (n.leida ? ' leida' : '') + (n.urgente ? ' urgente' : '') + (n.tipo === 'equipo' ? ' equipo' : ''));
  const b = crear('button', 'nt-ir');
  b.type = 'button';
  const ic = crear('span', 'nt-ico t-' + n.tipo);
  ic.append(icono(NT_ICONO[n.tipo] || 'info', 16));
  const tx = crear('span', 'nt-tx');
  const linea = crear('span', 'nt-linea');
  if (n.tipo === 'equipo') linea.append(crear('b', 'nt-quien', n.quien + (n.aviso.para.length ? ' · para ' + unir(n.aviso.para) : ' · para el equipo')), document.createTextNode(' '));
  ntProyectoEn(linea, n);
  if (linea.childNodes.length) tx.append(linea);
  tx.append(crear('span', 'nt-texto', n.texto));
  tx.append(crear('span', 'nt-meta', [n.urgente ? 'Urgente' : NT_TIPO_TXT[n.tipo], ntCuando(n.t)].filter(Boolean).join(' · ')));
  b.append(ic, tx);
  if (!n.leida && estado.usuario) b.append(crear('span', 'nt-punto'));
  b.addEventListener('click', () => ntIr(n));
  li.append(b);
  // Quien puede dar avisos los cambia o los quita
  if (n.tipo === 'equipo' && ntPuedeAvisar(estado.usuario) && rcEscribe()) {
    const acc = crear('span', 'nt-acc');
    const ed = crear('button', 'nt-mini', 'Cambiar');
    ed.type = 'button';
    ed.addEventListener('click', () => ntAbrirAviso(n.aviso));
    const q = crear('button', 'nt-mini', 'Quitar');
    q.type = 'button';
    q.addEventListener('click', () => ntQuitarAviso(n.aviso));
    acc.append(ed, q);
    li.append(acc);
  }
  return li;
}
function ntPintarPanel() {
  const cuerpo = $('#ntLista');
  cuerpo.textContent = '';
  const yo = estado.usuario;
  const lista = nt.lista;
  const sinLeer = lista.filter((n) => !n.leida);
  $('#ntTodo').hidden = !yo || !rcEscribe() || !sinLeer.length;
  $('#ntNuevo').hidden = !ntPuedeAvisar(yo) || !rcEscribe();
  $('#ntSinUsuario').hidden = !!yo;
  const grupos = [
    ['Urgente', lista.filter((n) => n.urgente)],
    ['Equipo', lista.filter((n) => n.tipo === 'equipo')],
    ['Hoy', lista.filter((n) => !n.urgente && n.tipo !== 'equipo' && rcDias(new Date(n.t), new Date()) === 0)],
    ['Antes', lista.filter((n) => !n.urgente && n.tipo !== 'equipo' && rcDias(new Date(n.t), new Date()) !== 0)]
  ];
  let quedan = NT_MAX;
  grupos.forEach(([titulo, xs]) => {
    if (!xs.length || quedan <= 0) return;
    const ul = crear('ul', 'nt-grupo');
    ul.setAttribute('aria-label', titulo);
    xs.slice(0, quedan).forEach((n) => ul.append(ntItem(n)));
    quedan -= xs.length;
    cuerpo.append(crear('p', 'pop-grupo', titulo), ul);
  });
  if (!lista.length) {
    cuerpo.append(crear('p', 'pop-vacio', !rc.leido ? 'Leyendo la carpeta del equipo…'
      : yo ? 'No tienes notificaciones. Aquí llegan los avisos al equipo y lo de tus proyectos.' : 'No hay avisos al equipo.'));
  }
}
function ntAbrir() {
  const p = $('#ntPanel');
  cerrarUsuario(false);
  anCerrar(false);
  p.hidden = false;
  $('#btnNotif').setAttribute('aria-expanded', 'true');
  ntPintar();
  ntPintarPanel();
  ntRecien = true;
  setTimeout(() => { ntRecien = false; }, 0);
  const primero = p.querySelector('.nt-ir, button:not([hidden])');
  if (primero) primero.focus();
}
let ntRecien = false;
function ntCerrar(devolverFoco) {
  const p = $('#ntPanel');
  if (!p || p.hidden) return;
  p.hidden = true;
  $('#btnNotif').setAttribute('aria-expanded', 'false');
  if (devolverFoco) $('#btnNotif').focus();
}
function ntIr(n) {
  ntMarcar([n.id]);
  ntCerrar(false);
  ntPintar();
  if (n.ir) rcIr(n.ir);
}
function ntTodoLeido() {
  ntMarcar(nt.lista.filter((n) => !n.leida).map((n) => n.id));
  ntPintar();
}
function ntFranjaOk() {
  const id = $('#ntFranja').dataset.id;
  if (!id) return;
  if (!ntMarcar([id])) {      // sin poder guardarla: solo en esta visita
    const n = nt.lista.find((x) => x.id === id);
    if (n) n.leida = true;
    ntPintarFranja();
    return;
  }
  ntPintar();
}

// ---- Escribir un aviso al equipo (CM, NB y ES) -------------------------------------------------------------------
function ntAbrirAviso(a) {
  if (mvNoSe()) return;
  if (!ntPuedeAvisar(estado.usuario)) { avisar('Solo CM, NB y ES dan avisos al equipo.'); return; }
  nt.editando = a || null;
  const hoy = new Date();
  const hasta = a ? a.hasta : plISO(new Date(hoy.getTime() + 7 * DIA));
  $('#dlgNtAvisoTit').textContent = a ? 'Cambiar el aviso' : 'Aviso al equipo';
  $('#ntTexto').value = a ? a.texto : '';
  $('#ntHasta').value = hasta;
  $('#ntHasta').min = plISO(hoy);
  $('#ntHasta').max = plISO(new Date(hoy.getTime() + NT_DIAS_HASTA * DIA));
  $('#ntImportante').checked = !!(a && a.importante);
  const para = a ? a.para : [];
  $('#ntParaTodos').checked = !para.length;
  $('#ntParaAlgunos').checked = !!para.length;
  const lista = $('#ntPersonas');
  lista.textContent = '';
  USUARIOS.forEach((ini) => {
    const l = crear('label', 'nt-per');
    const c = crear('input');
    c.type = 'checkbox';
    c.value = ini;
    c.checked = para.includes(ini);
    l.append(c, document.createTextNode(' ' + ini));
    l.title = (REG.nombres && REG.nombres[ini]) || ini;
    lista.append(l);
  });
  ntPintarPara();
  $('#ntAvisoError').hidden = true;
  ntCerrar(false);
  $('#dlgNtAviso').showModal();
  $('#ntTexto').focus();
}
function ntPintarPara() { $('#ntPersonas').hidden = !$('#ntParaAlgunos').checked; }
function ntEnviarAviso(e) {
  if (e.submitter && e.submitter.id !== 'ntEnviar') return;     // Cancelar y la ✕ cierran el diálogo sin guardar
  e.preventDefault();
  if (mvNoSe()) return;
  const yo = estado.usuario;
  const err = (m) => { const p = $('#ntAvisoError'); p.textContent = m; p.hidden = false; };
  if (!ntPuedeAvisar(yo)) { err('Solo CM, NB y ES dan avisos al equipo.'); return; }
  const txt = texto($('#ntTexto').value).replace(/\s+/g, ' ').slice(0, 500);
  if (!txt) { err('Escribe el mensaje.'); $('#ntTexto').focus(); return; }
  const hasta = $('#ntHasta').value;
  if (!NT_DIA.test(hasta) || hasta < plISO(new Date())) { err('Elige hasta cuándo se ve: hoy o un día después.'); $('#ntHasta').focus(); return; }
  const para = $('#ntParaAlgunos').checked ? [...$('#ntPersonas').querySelectorAll('input:checked')].map((c) => c.value) : [];
  if ($('#ntParaAlgunos').checked && !para.length) { err('Elige al menos una persona, o «Todo el equipo».'); return; }
  const previo = nt.editando;
  const t = plAhora();
  const a = { id: previo ? previo.id : ejNuevoId('a'), texto: txt, para, hasta: hasta > plISO(new Date(Date.now() + NT_DIAS_HASTA * DIA)) ? plISO(new Date(Date.now() + NT_DIAS_HASTA * DIA)) : hasta,
    importante: $('#ntImportante').checked, activo: true, creado: previo ? previo.creado : t, t, por: previo ? previo.por : yo, de: plDispositivo() };
  // Un aviso cambiado vuelve a ser nuevo para todos: es otro id de notificación solo si cambió el texto
  if (previo && previo.texto !== txt) a.id = ejNuevoId('a');
  if (previo && a.id !== previo.id) ntGuardarAviso(Object.assign({}, previo, { activo: false, t, de: plDispositivo() }));
  ntMarcar(['aviso:' + a.id]);      // quien lo da ya lo leyó (antes de pintar: no le sale en su franja)
  ntGuardarAviso(a);
  $('#dlgNtAviso').close();
  avisar(previo ? 'Aviso cambiado.' : 'Aviso enviado' + (para.length ? ' a ' + unir(para) : ' al equipo') + '.');
}
function ntGuardarAviso(a) {
  nt.avisos.mias.set(a.id, a);
  ntUnir(nt.avisos);
  nt.porGuardar.add(NT_AVISOS);
  ntGuardar();
  ntPintar();
}
function ntQuitarAviso(a) {
  if (mvNoSe() || !ntPuedeAvisar(estado.usuario)) return;
  if (!confirm('¿Quitar este aviso? Deja de verse para todo el equipo.')) return;
  ntGuardarAviso(Object.assign({}, a, { activo: false, t: plAhora(), de: plDispositivo() }));
  avisar('Aviso quitado.');
}

// ---- Al día: los avisos y las leídas de los demás, cada minuto con la página a la vista -----------------------------
function ntVigilar() {
  if (document.visibilityState !== 'visible' || !rc.dir || nt.leyendo || nt.guardando) return;
  if (Date.now() - nt.leida > NT_RELEER_SEG * 1000) ntCargar();
}
