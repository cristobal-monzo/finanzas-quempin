/* Portal QUEMPIN — Planificación por meses (pm*, pmes): la vista «Meses» de la Planificación.
   Script clásico, sin función que lo envuelva: lo de primer nivel es común a todos los js/ y se cargan en el orden de
   index.html (después de planificacion.js, del que usa la ventanita, los colores, las personas y el guardado). */
'use strict';

// ---- Planificación por meses (2026-12-04) -----------------------------------------------------------------
/* Pedido del usuario: «que el planificador permita planificar por meses, por ejemplo poner que X proyectos se trabajarán
   durante ese mes». Eligió, entre maquetas, una fila por persona y una columna por mes (A4) con tres ideas juntas:
   tocar la casilla abre la misma ventanita de la semana (A4·1), un proyecto se resalta en todas las filas y abajo una
   fila resume cada mes (A4·2), y las casillas vacías dicen «Libre» y cada mes cuántas personas quedan libres (A4·5).
   Lo planificado va en publicado/planificacion/meses/<dispositivo>.json (esquema planificacion-meses): un archivo por
   navegador como las semanas, y en cada casilla (mes, persona y proyecto; o mes y persona en una ausencia) manda el
   cambio más reciente. El mes no llena la semana: en la ventanita de una persona en la semana, los proyectos de su mes
   van primero (pmDelMes). */
const PM_ID = 'meses';         // publicado/planificacion/meses/<dispositivo>.json
const PM_N = 4;                // los meses a la vista: el de inicio y 3 más
const PM_AVISO = 3;            // desde cuántos proyectos de una persona en un mes se avisa en naranjo (sin impedirlo)
const PM_MES = /^\d{4}-(0[1-9]|1[0-2])$/;
const PM_CLAVE = /^(req:(\d{1,6}|\d{3,4}t)|tag:[A-Z0-9]{2,10}|pro:[a-z0-9-]{1,40})$/;
const pmVacio = () => ({ asig: new Map(), aus: new Map(), proyectos: {}, personas: {} });
const pmes = {
  archivos: new Map(),      // lo leído de cada navegador
  mias: pmVacio(),          // lo de este navegador (lo que se escribe)
  ef: pmVacio(),            // la unión: lo vigente
  leida: 0,
  inicio: null,             // el primer mes a la vista («2026-12»); null = el de hoy
  movil: 0,                 // en el teléfono, el mes que muestra la tabla (0..PM_N-1)
  foco: null,               // el proyecto resaltado en todas las filas (se elige en la fila «Proyectos»)
  armado: null,             // el proyecto elegido en «Sin mes» para ir tocando casillas
  arrastre: null,           // lo que se está arrastrando: { clave, titulo, desde?: { per, mes } }
  recien: new Set(), relojRecien: null
};
const pmKAsig = (e) => e.mes + '|' + e.persona + '|' + e.proyecto;
const pmKAus = (e) => e.mes + '|' + e.persona;
const pmK = (tipo, e) => (tipo === 'asig' ? pmKAsig(e) : pmKAus(e));

// ---- Los meses --------------------------------------------------------------------------------------------------
const pmMesDe = (f) => f.getFullYear() + '-' + dos(f.getMonth() + 1);
const pmHoy = () => pmMesDe(new Date());
function pmSumar(mes, n) {
  const a = +mes.slice(0, 4), m = +mes.slice(5, 7);
  return pmMesDe(new Date(a, m - 1 + n, 1));
}
const pmNombre = (mes) => PL_MESES[+mes.slice(5, 7) - 1];                    // «diciembre»
const pmLargo = (mes) => mayuscula(pmNombre(mes)) + ' ' + mes.slice(0, 4);    // «Diciembre 2026»
const pmCorto = (mes) => mayuscula(pmNombre(mes).slice(0, 3));                // «Dic»
const pmMeses = () => Array.from({ length: PM_N }, (_, i) => pmSumar(pmes.inicio || pmHoy(), i));
// «en diciembre», «en diciembre y enero», «de diciembre a marzo» (tres o más seguidos)
function pmMesesTexto(meses) {
  const ms = [...new Set(meses)].sort();
  if (!ms.length) return '';
  const seguidos = ms.every((x, i) => !i || pmSumar(ms[i - 1], 1) === x);
  if (ms.length >= 3 && seguidos) return 'de ' + pmNombre(ms[0]) + ' a ' + pmNombre(ms[ms.length - 1]);
  return 'en ' + unir(ms.map(pmNombre));
}

// ---- Leer y guardar en la carpeta del equipo ----------------------------------------------------------------------
function pmLeerArchivo(sobre) {
  const d = sobre && sobre.esquema === 'quempin.intercambio/1' && sobre.herramienta === 'planificacion' ? sobre.datos : null;
  if (!d || typeof d !== 'object') return null;
  const de = texto(d.dispositivo).slice(0, 24);
  const tope = new Date(Date.now() + 365 * DIA).toISOString();
  const instante = (x) => typeof x === 'string' && PL_INSTANTE.test(x) && x <= tope;
  const por = (x) => (/^[A-Z]{2,3}$/.test(texto(x)) ? texto(x) : '');
  const lista = (v) => (Array.isArray(v) ? v.slice(0, 5000) : []);
  const obj = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : {});
  const r = pmVacio();
  lista(d.asignaciones).forEach((x) => {
    if (!x || !PM_MES.test(texto(x.mes)) || !plPerValida(x.persona) || !PM_CLAVE.test(texto(x.proyecto)) || typeof x.activa !== 'boolean' || !instante(x.t)) return;
    const e = { mes: x.mes, persona: x.persona, proyecto: x.proyecto, activa: x.activa, t: x.t, por: por(x.por), de };
    plPoner(r.asig, pmKAsig(e), e);
  });
  lista(d.ausencias).forEach((x) => {
    if (!x || !PM_MES.test(texto(x.mes)) || !plPerValida(x.persona) || !(x.motivo === '' || PL_AUSENCIAS.some((a) => a.id === x.motivo)) || !instante(x.t)) return;
    const e = { mes: x.mes, persona: x.persona, motivo: x.motivo, t: x.t, por: por(x.por), de };
    plPoner(r.aus, pmKAus(e), e);
  });
  Object.entries(obj(d.proyectos)).slice(0, 2000).forEach(([k, v]) => {
    if (PM_CLAVE.test(k) && v && plNombreLimpio(v.titulo)) r.proyectos[k] = { titulo: plNombreLimpio(v.titulo), lugar: plNombreLimpio(v.lugar) };
  });
  Object.entries(obj(d.personas)).slice(0, 500).forEach(([k, v]) => {
    if (PL_PER_MANO.test(k) && v && plNombreLimpio(v.nombre)) r.personas[k] = { nombre: plNombreLimpio(v.nombre) };
  });
  return r;
}
function pmRecalcular() {
  const ef = pmVacio();
  [...pmes.archivos.values()].concat([pmes.mias]).forEach((f) => {
    ['asig', 'aus'].forEach((k) => f[k].forEach((e, id) => plPoner(ef[k], id, e)));
    Object.assign(ef.proyectos, f.proyectos);
    Object.assign(ef.personas, f.personas);
  });
  pmes.ef = ef;
}
// Lo de este navegador que ya estaba en su archivo (otra pestaña pudo escribirlo): se suma antes de reemplazarlo
function pmAdoptar(r) {
  ['asig', 'aus'].forEach((k) => r[k].forEach((e, id) => plPoner(pmes.mias[k], id, e)));
  ['proyectos', 'personas'].forEach((k) => Object.keys(r[k]).forEach((id) => { if (!pmes.mias[k][id]) pmes.mias[k][id] = r[k][id]; }));
}
function pmSobre() {
  const m = pmes.mias;
  const sinDe = (e) => { const x = Object.assign({}, e); delete x.de; return x; };
  // El nombre de cada proyecto y de cada persona escrita a mano: un mes pasado se sigue leyendo cuando ya no están
  const proyectos = {};
  new Set([...m.asig.values()].map((e) => e.proyecto)).forEach((k) => { const v = m.proyectos[k] || pmes.ef.proyectos[k]; if (v) proyectos[k] = v; });
  const personas = {};
  [...m.asig.values(), ...m.aus.values()].forEach((e) => {
    if (PL_PER_MANO.test(e.persona) && !personas[e.persona]) personas[e.persona] = m.personas[e.persona] || pmes.ef.personas[e.persona] || { nombre: plNom(e.persona) };
  });
  return {
    esquema: 'quempin.intercambio/1', herramienta: 'planificacion', tipo: 'planificacion-meses',
    generado: new Date().toISOString(), autor: estado.usuario || '',
    datos: { dispositivo: plDispositivo(), asignaciones: [...m.asig.values()].map(sinDe), ausencias: [...m.aus.values()].map(sinDe), proyectos, personas }
  };
}
// Lee los archivos que cambiaron desde la última vez (la llama plCargar). Devuelve si algo cambió.
async function pmLeer(dir) {
  const carpeta = await plCarpeta(dir, PM_ID, false);
  let cambio = !pmes.leida;
  const vistos = new Set();
  if (carpeta) {
    for await (const [n, h] of carpeta.entries()) {
      if (h.kind !== 'file' || !/\.json$/i.test(n)) continue;
      vistos.add(n);
      let f;
      try { f = await h.getFile(); } catch (e) { continue; }
      const previo = pmes.archivos.get(n);
      if (previo && previo.lm === f.lastModified && previo.size === f.size) continue;
      let r = null;
      try { r = pmLeerArchivo(JSON.parse(rcSinBom(await f.text()))); } catch (e) { r = null; }   // a medio sincronizar
      if (!r) continue;
      r.lm = f.lastModified;
      r.size = f.size;
      pmes.archivos.set(n, r);
      cambio = true;
      ['asig', 'aus'].forEach((k) => r[k].forEach((e) => { planif.reloj = Math.max(planif.reloj, Date.parse(e.t)); }));
      if (n === plNombreArchivo()) pmAdoptar(r);
    }
  }
  pmes.archivos.forEach((x, n) => { if (!vistos.has(n)) { pmes.archivos.delete(n); cambio = true; } });
  pmes.leida = Date.now();
  if (cambio) pmRecalcular();
  return cambio;
}
async function pmEscribir(dir) {
  const carpeta = await plCarpeta(dir, PM_ID, true);
  const nombre = plNombreArchivo();
  try {
    const f = await (await carpeta.getFileHandle(nombre)).getFile();
    const r = pmLeerArchivo(JSON.parse(rcSinBom(await f.text())));
    if (r) pmAdoptar(r);
  } catch (e) { /* todavía no existe */ }
  const sobre = pmSobre();
  await exigirEsquema(dir, 'planificacion-meses', sobre);
  const h = await carpeta.getFileHandle(nombre, { create: true });
  const w = await h.createWritable();
  await w.write(JSON.stringify(sobre, null, 1));
  await w.close();
  const f = await h.getFile();
  const copia = pmLeerArchivo(sobre);
  copia.lm = f.lastModified;
  copia.size = f.size;
  pmes.archivos.set(nombre, copia);
  pmRecalcular();
}
// Lo que espera guardarse (plGuardarPendiente / plRecuperarPendiente)
const pmPendiente = () => pmSobre().datos;
function pmRecuperar(datos) {
  const r = pmLeerArchivo({ esquema: 'quempin.intercambio/1', herramienta: 'planificacion', datos });
  if (!r) return false;
  pmAdoptar(r);
  pmRecalcular();
  return true;
}
// El cambio más reciente de los meses, para la línea de arriba
function pmUltimo() {
  let u = null;
  ['asig', 'aus'].forEach((k) => pmes.ef[k].forEach((e) => { if (!u || e.t > u.t) u = e; }));
  return u;
}

// ---- Lo que dicen los meses ---------------------------------------------------------------------------------------
/* Los proyectos activos de hoy (los del Recorrido en ejecución y los agregados a mano esta semana) y lo asignado en los
   meses a la vista. Una asignación hecha con el TAG de un proyecto que después recibió su N° (o al revés) sigue siendo
   del mismo: canon da la clave de hoy, como en la semana. */
function pmModelo(meses) {
  const s = plSemana(plHoyId());
  const activos = plActivos(s);
  const porReq = new Map(), porTag = new Map();
  activos.forEach((p) => { if (p.req) porReq.set(p.req, p); if (p.tag) porTag.set(p.tag, p); });
  const canon = (k) => {
    const p = k.startsWith('req:') ? porReq.get(k.slice(4)) : k.startsWith('tag:') ? porTag.get(k.slice(4)) : null;
    return p ? p.clave : k;
  };
  const proyectos = new Map(activos.map((p) => [p.clave, p]));
  const enMeses = new Set(meses);
  const celdas = new Map();      // «mes|persona» → claves
  const porProy = new Map();     // «mes|clave» → personas
  const conAlgo = new Set();
  const sumar = (mapa, k, v) => { const l = mapa.get(k) || []; if (!l.includes(v)) l.push(v); mapa.set(k, l); };
  pmes.ef.asig.forEach((e) => {
    if (!e.activa || !enMeses.has(e.mes)) return;
    const c = canon(e.proyecto);
    if (!proyectos.has(c)) {      // ya no está activo, o se agregó a mano otra semana: con el nombre guardado
      const sn = pmes.ef.proyectos[e.proyecto] || pmes.ef.proyectos[c] || plManoUltimo('proyectos', c) || {};
      proyectos.set(c, { clave: c, req: c.startsWith('req:') ? c.slice(4) : null, tag: c.startsWith('tag:') ? c.slice(4) : null,
        titulo: sn.titulo || (c.startsWith('req:') ? 'N° ' + c.slice(4) : c.slice(4)), lugar: sn.lugar || '', activo: false });
    }
    sumar(celdas, e.mes + '|' + e.persona, c);
    sumar(porProy, e.mes + '|' + c, e.persona);
    conAlgo.add(e.persona);
  });
  const ausencias = new Map();
  pmes.ef.aus.forEach((e) => { if (e.motivo && enMeses.has(e.mes)) { ausencias.set(e.mes + '|' + e.persona, e); conAlgo.add(e.persona); } });
  // Las filas: el equipo y lo agregado a mano esta semana, sin los ocultos en «Personal», salvo que tengan algo
  const personas = plOrdenPersonas([...new Set(PERSONAL.concat(plManoActivas(s)).filter((p) => !planif.ocultas.has(p)).concat([...conAlgo]))]);
  const colores = plColores([...proyectos.keys()]);
  const titulo = (c) => (proyectos.get(c) || {}).titulo || c.slice(4);
  const usados = new Set([...porProy.keys()].map((k) => k.slice(8)));      // «2026-12|» son 8 caracteres
  return {
    meses, activos, proyectos, canon, celdas, porProy, ausencias, personas, titulo,
    color: (c) => colores.get(c) || 'var(--baseline)',
    ordenar: (cs) => cs.slice().sort((a, b) => plComparar(titulo(a), titulo(b))),
    de: (mes, per) => celdas.get(mes + '|' + per) || [],
    van: (mes, c) => plOrdenPersonas(porProy.get(mes + '|' + c) || []),
    // Los proyectos activos sin nadie en ninguno de los meses a la vista
    sinMes: activos.filter((p) => !usados.has(p.clave)),
    // Quienes no tienen proyecto ni ausencia ese mes
    libres: (mes) => personas.filter((p) => !ausencias.has(mes + '|' + p) && !(celdas.get(mes + '|' + p) || []).length)
  };
}
// Los proyectos del plan del mes de una persona (claves de hoy, con el canon de la semana): la semana los pone primero
function pmDelMes(per, mes, canon) {
  const r = new Set();
  pmes.ef.asig.forEach((e) => { if (e.activa && e.mes === mes && e.persona === per) r.add(canon ? canon(e.proyecto) : e.proyecto); });
  return r;
}

// ---- Cambiar -------------------------------------------------------------------------------------------------------
/* Una tanda de cambios: [{ tipo: 'asig', mes, persona, proyecto, activa } | { tipo: 'aus', mes, persona, motivo }]. Un
   aviso y un «Deshacer» (el de la planificación: Ctrl Z también). Devuelve si algo cambió. */
function pmCambiar(cambios, mensaje, m) {
  if (mvNoSe()) return false;
  const tanda = [];
  cambios.forEach((c) => {
    const e = c.tipo === 'asig' ? { mes: c.mes, persona: c.persona, proyecto: c.proyecto, activa: c.activa } : { mes: c.mes, persona: c.persona, motivo: c.motivo };
    const k = pmK(c.tipo, e);
    const previo = pmes.ef[c.tipo].get(k);
    if (c.tipo === 'asig' ? !!(previo && previo.activa) === c.activa : (previo ? previo.motivo : '') === c.motivo) return;
    tanda.push({ tipo: c.tipo, e: previo ? sinMarca(previo) : Object.assign({}, e, c.tipo === 'asig' ? { activa: false } : { motivo: '' }) });
    pmes.mias[c.tipo].set(k, Object.assign(e, { t: plAhora(), por: estado.usuario || '', de: plDispositivo() }));
    const p = c.tipo === 'asig' && m ? m.proyectos.get(m.canon(c.proyecto)) : null;
    if (p && !pmes.mias.proyectos[c.proyecto]) pmes.mias.proyectos[c.proyecto] = { titulo: p.titulo, lugar: p.lugar || '' };
    if (PL_PER_MANO.test(c.persona) && !pmes.mias.personas[c.persona]) pmes.mias.personas[c.persona] = { nombre: plNom(c.persona) };
  });
  if (!tanda.length) return false;
  pmRecalcular();
  planif.deshacer.push({ meses: tanda });
  if (planif.deshacer.length > 40) planif.deshacer.shift();
  plProgramarGuardado(PM_ID);
  pmMarcarRecien(tanda);
  plPintar();
  if (mensaje) avisar(mensaje, { texto: 'Deshacer', ir: plDeshacer });
  return true;
}
function pmMarcarRecien(tanda) {
  pmes.recien = new Set(tanda.map((x) => 'm|' + x.e.persona + '|' + x.e.mes));
  clearTimeout(pmes.relojRecien);
  pmes.relojRecien = setTimeout(() => { pmes.recien.clear(); }, 2000);
}
// Desde plDeshacer: lo de antes vuelve como un cambio nuevo
function pmDeshacer(u) {
  u.meses.slice().reverse().forEach(({ tipo, e }) => {
    pmes.mias[tipo].set(pmK(tipo, e), Object.assign({}, e, { t: plAhora(), por: estado.usuario || '', de: plDispositivo() }));
  });
  pmRecalcular();
  plProgramarGuardado(PM_ID);
  pmMarcarRecien(u.meses);
  plPintar();
  avisar('Se deshizo el último cambio de los meses.');
}
// Las asignaciones vigentes de una persona en un proyecto un mes, con cualquiera de sus claves (su N° o su TAG)
const pmVigentes = (m, per, mes, clave) => [...pmes.ef.asig.values()].filter((e) => e.activa && e.mes === mes && e.persona === per && m.canon(e.proyecto) === clave);
const pmQuitarDe = (m, per, mes, clave) => pmVigentes(m, per, mes, clave).map((e) => ({ tipo: 'asig', mes, persona: per, proyecto: e.proyecto, activa: false }));
// Asignar (si) o quitar a una persona en un proyecto, uno o varios meses, en una tanda. Se salta un mes con ausencia.
function pmAsignar(per, clave, meses, si) {
  const m = pmModelo(pmMeses());
  const cambios = [], hechos = [], ausente = [];
  meses.forEach((mes) => {
    const tiene = m.de(mes, per).includes(clave);
    if (si) {
      if (tiene) return;
      if (m.ausencias.has(mes + '|' + per)) { ausente.push(mes); return; }
      cambios.push({ tipo: 'asig', mes, persona: per, proyecto: clave, activa: true });
      hechos.push(mes);
    } else if (tiene) {
      cambios.push(...pmQuitarDe(m, per, mes, clave));
      hechos.push(mes);
    }
  });
  if (!cambios.length) {
    if (ausente.length) avisar(plNom(per) + ' está ausente ' + pmMesesTexto(ausente) + ': quita la ausencia para asignarle proyectos.');
    return false;
  }
  const salto = ausente.length ? ' Se saltó ' + pmMesesTexto(ausente).replace(/^en /, '') + ' (ausente).' : '';
  return pmCambiar(cambios, plNom(per) + (si ? ' trabaja en ' : ' ya no trabaja en ') + m.titulo(clave) + ' ' + pmMesesTexto(hechos) + '.' + salto, m);
}
// Una ausencia de todo el mes (motivo '' la quita). Con ausencia, la persona sale de sus proyectos de esos meses.
function pmAusentar(per, meses, motivo) {
  const m = pmModelo(pmMeses());
  const cambios = meses.map((mes) => ({ tipo: 'aus', mes, persona: per, motivo }));
  let deja = [];
  if (motivo) meses.forEach((mes) => m.de(mes, per).forEach((c) => { deja.push(c); cambios.push(...pmQuitarDe(m, per, mes, c)); }));
  deja = [...new Set(deja)];
  const nom = (plAusencia(motivo || 'otro').nombre || '').toLowerCase();
  return pmCambiar(cambios, motivo ? plNom(per) + ': ' + nom + ' ' + pmMesesTexto(meses) + (deja.length ? '; sale de ' + unir(deja.map(m.titulo)) : '') + '.'
    : plNom(per) + ' ya no está ausente ' + pmMesesTexto(meses) + '.', m);
}
// La ✕ de un proyecto en una casilla (la toma plQuitarToque) y Supr en una casilla (plQuitarCasilla)
function pmQuitarToque(x) { pmAsignar(x.dataset.per, x.dataset.clave, [x.dataset.mes], false); }
function pmQuitarCasilla(c) {
  if (!rcEscribe()) return false;
  const [, per, mes] = c.dataset.ancla.split('|');
  const m = pmModelo(pmMeses());
  const claves = m.de(mes, per);
  if (!claves.length) return false;
  const hecho = pmCambiar(claves.flatMap((k) => pmQuitarDe(m, per, mes, k)), plNom(per) + ' ya no trabaja en ' + unir(claves.map(m.titulo)) + ' ' + pmMesesTexto([mes]) + '.', m);
  const otra = document.querySelector('#plMeses .pl-celda[data-ancla="' + CSS.escape(c.dataset.ancla) + '"]');
  if (otra) otra.focus();
  return hecho;
}
function pmIr(paso) {
  pmes.inicio = paso === 0 ? null : pmSumar(pmes.inicio || pmHoy(), paso);
  if (pmes.inicio === pmHoy()) pmes.inicio = null;
  plCerrarPop(false);
  plPintar();
}

// ---- Arrastrar y tocar casillas -----------------------------------------------------------------------------------
function pmArrastrable(el, x) {
  if (soloLectura()) return el;
  el.draggable = true;
  el.classList.add('pl-arrastrable');
  el.addEventListener('dragstart', (e) => {
    e.stopPropagation();
    pmes.arrastre = Object.assign({}, x, { m: pmModelo(pmMeses()) });     // el modelo, una vez: dragover llega muy seguido
    plCerrarPop(false);
    e.dataTransfer.effectAllowed = x.desde ? 'copyMove' : 'copy';
    e.dataTransfer.setData('text/plain', x.titulo);
    $('#vistaPlan').classList.add('pl-arrastrando');
    requestAnimationFrame(() => el.classList.add('pl-origen'));
  });
  el.addEventListener('dragend', pmArrFin);
  return el;
}
function pmDestino(t) {
  const b = t && t.closest ? t.closest('#plMeses .pl-celda[data-ancla^="m|"]') : null;
  if (!b) return null;
  const [, per, mes] = b.dataset.ancla.split('|');
  return { el: b, per, mes };
}
// Por qué no se puede soltar ahí ('' si se puede; 'mismo' si es de donde salió)
function pmPorQueNo(m, x, d) {
  if (x.desde && x.desde.per === d.per && x.desde.mes === d.mes) return 'mismo';
  if (m.ausencias.has(d.mes + '|' + d.per)) return 'Ausente';
  if (m.de(d.mes, d.per).includes(x.clave)) return 'Ya está';
  return '';
}
function pmArrSobre(e) {
  const x = pmes.arrastre;
  if (!x) return;
  const d = pmDestino(e.target);
  if (!d) { plArrMarcar(null); return; }
  const no = pmPorQueNo(x.m, x, d);
  if (no) { plArrMarcar(no === 'mismo' ? null : d.el, no); return; }
  e.preventDefault();
  e.dataTransfer.dropEffect = x.desde && !(e.ctrlKey || e.metaKey) ? 'move' : 'copy';
  plArrMarcar(d.el, '');
}
function pmArrSoltar(e) {
  const x = pmes.arrastre;
  if (!x) return;
  e.preventDefault();
  const d = pmDestino(e.target);
  const copiar = e.ctrlKey || e.metaKey;
  pmArrFin();
  if (d) pmSoltar(x, d, copiar);
}
function pmArrFin() {
  pmes.arrastre = null;
  plArrMarcar(null);
  $('#vistaPlan').classList.remove('pl-arrastrando');
  document.querySelectorAll('#plMeses .pl-origen').forEach((el) => el.classList.remove('pl-origen'));
  if (planif.repintar) { planif.repintar = false; plPintar(); }
}
// Lo de «Sin mes» (o copiado con Ctrl) se asigna; lo que sale de una casilla se mueve, en una sola tanda
function pmSoltar(x, d, copiar) {
  const m = pmModelo(pmMeses());
  const no = pmPorQueNo(m, x, d);
  if (no) { if (no !== 'mismo') avisar(no === 'Ausente' ? plNom(d.per) + ' está ausente ' + pmMesesTexto([d.mes]) + '.' : plNom(d.per) + ' ya trabaja en ' + m.titulo(x.clave) + ' ' + pmMesesTexto([d.mes]) + '.'); return false; }
  if (!x.desde || copiar) return pmAsignar(d.per, x.clave, [d.mes], true);
  const o = x.desde;
  const cambios = pmQuitarDe(m, o.per, o.mes, x.clave).concat([{ tipo: 'asig', mes: d.mes, persona: d.per, proyecto: x.clave, activa: true }]);
  const msg = o.per === d.per ? plNom(d.per) + ' trabaja en ' + m.titulo(x.clave) + ' ' + pmMesesTexto([d.mes]) + ' en vez de ' + pmNombre(o.mes) + '.'
    : plNom(d.per) + ' trabaja en ' + m.titulo(x.clave) + ' ' + pmMesesTexto([d.mes]) + ' en vez de ' + plNom(o.per) + (o.mes === d.mes ? '' : ' (' + pmNombre(o.mes) + ')') + '.';
  return pmCambiar(cambios, msg, m);
}
// Resaltar un proyecto en todas las filas: el elegido (pmes.foco) o, mientras el mouse está encima, ese
function pmResaltar(clave) {
  const cont = $('#plMeses');
  cont.classList.toggle('pm-con-foco', !!clave);
  cont.querySelectorAll('[data-clave]').forEach((el) => el.classList.toggle('pm-brilla', !!clave && el.dataset.clave === clave));
}

// ---- Pintar -----------------------------------------------------------------------------------------------------------
// La barra de arriba es la de la semana: en «Meses» dice los meses y esconde lo que es solo de la semana
function pmBarra(meses) {
  const en = !!meses;
  $('#tituloPlan').textContent = en ? 'Planificación por meses' : 'Planificación semanal';
  $('#plHoy').textContent = en ? 'Este mes' : 'Esta semana';
  $('#plAntes').setAttribute('aria-label', en ? 'Mes anterior' : 'Semana anterior');
  $('#plAntes').title = en ? 'Mes anterior' : 'Semana anterior';
  $('#plDespues').setAttribute('aria-label', en ? 'Mes siguiente' : 'Semana siguiente');
  $('#plDespues').title = en ? 'Mes siguiente' : 'Semana siguiente';
  $('#plAgregar').hidden = en;
  $('#plMas').parentElement.hidden = en;
  if (!en) return;
  const ini = meses[0], fin = meses[meses.length - 1];
  const actual = ini === pmHoy();
  $('#plSemanaN').textContent = mayuscula(pmNombre(ini)) + ' a ' + pmNombre(fin);
  $('#plSemanaRango').textContent = (actual ? 'Desde este mes · ' : '') + pmCorto(ini).toLowerCase() + ' ' + ini.slice(0, 4) + ' a ' + pmCorto(fin).toLowerCase() + ' ' + fin.slice(0, 4);
  $('#plHoy').disabled = actual;
  document.querySelectorAll('#plVistas .pl-vista').forEach((b) => b.setAttribute('aria-pressed', b.dataset.vista === 'meses' ? 'true' : 'false'));
}
// La vista «Meses» entera (desde plPintar)
function pmPintarVista() {
  const meses = pmMeses();
  pmBarra(meses);
  plPintarBotonPersonas(plSemanaVista());
  plPintarPisado();
  presPintar();
  ['#plResumen', '#plAlarma', '#plSemanaVacia'].forEach((id) => { $(id).hidden = true; });
  const leida = pmes.leida > 0 || !rc.dir;
  const est = $('#plEstadoSemana');
  est.hidden = leida && !planif.error;
  est.textContent = planif.error ? 'No se pudo leer lo planificado en la carpeta del equipo: ' + (planif.error.message || planif.error) + '. Vuelve a intentarlo con ↻.'
    : 'Leyendo los meses…';
  PL_VISTAS.forEach((v) => { $('#pl' + v.id.charAt(0).toUpperCase() + v.id.slice(1)).hidden = !leida || v.id !== 'meses'; });
  $('#plDiasMovil').hidden = !leida;
  if (!leida) { plCerrarPop(false); return; }
  pmPintarMovil(meses);
  pmPintar(meses);
  if (planif.pop) plPintarPop(false);
}
// En el teléfono la tabla muestra un mes a la vez: los botones de arriba (los de los días en la semana)
function pmPintarMovil(meses) {
  const cont = $('#plDiasMovil');
  cont.textContent = '';
  if (pmes.movil >= meses.length) pmes.movil = 0;
  meses.forEach((mes, i) => {
    const b = crear('button', 'pl-dia-tab' + (mes === pmHoy() ? ' hoy' : ''));
    b.type = 'button';
    b.setAttribute('aria-pressed', i === pmes.movil ? 'true' : 'false');
    b.setAttribute('aria-label', pmLargo(mes));
    b.append(crear('span', null, mes.slice(0, 4)), crear('b', null, pmCorto(mes)));
    b.addEventListener('click', () => { pmes.movil = i; plPintar(); });
    cont.append(b);
  });
}
function pmChip(m, c, per, mes) {
  const p = m.proyectos.get(c) || {};
  const s = crear('span', 'pl-chip pm-chip' + (p.activo === false ? ' inactivo' : ''));
  s.dataset.clave = c;
  s.style.setProperty('--pc', m.color(c));
  s.append(conFicha(plReqDe(c), m.titulo(c), 't'));
  const otros = m.van(mes, c).filter((q) => q !== per);
  s.title = m.titulo(c) + (p.lugar ? ' · ' + p.lugar : '') + (p.activo === false ? ' (ya no está en ejecución)' : '') + (otros.length ? ' · con ' + plNoms(otros) : '');
  pmArrastrable(s, { clave: c, titulo: m.titulo(c), desde: { per, mes } });
  if (rcEscribe()) {
    const x = crear('span', 'pl-quitar');
    Object.assign(x.dataset, { per, mes, clave: c });
    x.title = 'Quitar: ' + plNom(per) + ' ya no trabaja en ' + m.titulo(c) + ' ' + pmMesesTexto([mes]);
    x.setAttribute('aria-hidden', 'true');
    x.append(icono('cerrar', 12));
    s.append(x);
  }
  return s;
}
function pmPintar(meses) {
  const cont = $('#plMeses');
  const m = pmModelo(meses);
  if (pmes.foco && !m.proyectos.has(pmes.foco)) pmes.foco = null;
  if (pmes.armado && !m.proyectos.has(pmes.armado)) pmes.armado = null;
  cont.textContent = '';
  const hoy = pmHoy();
  const t = crear('table', 'pl-tabla pm-tabla');
  t.dataset.foco = String(pmes.movil);
  // Cabecera: el mes y cuántos quedan libres (A4·5)
  const thead = crear('thead'), trh = crear('tr');
  const th0 = crear('th', 'pl-th-nom', 'Personal');
  th0.scope = 'col';
  trh.append(th0);
  meses.forEach((mes, i) => {
    const th = crear('th', mes === hoy ? 'hoy' : mes < hoy ? 'pasado' : null);
    th.scope = 'col';
    th.dataset.dia = String(i);
    const libres = m.libres(mes);
    const c = crear('span', 'pl-th-txt pm-th');
    c.append(crear('b', null, pmCorto(mes)), crear('span', null, mes.slice(0, 4)));
    if (mes === hoy) c.append(crear('span', 'pl-hoy-pill', 'Hoy'));
    const l = crear('span', 'pm-libres' + (libres.length ? ' si' : ''), libres.length ? pl(libres.length, 'libre', 'libres') : 'Sin libres');
    l.title = libres.length ? 'Sin proyecto ni ausencia en ' + pmNombre(mes) + ': ' + plNoms(libres) : 'Todos tienen proyecto o ausencia en ' + pmNombre(mes);
    th.title = pmLargo(mes);
    th.append(c, l);
    trh.append(th);
  });
  thead.append(trh);
  t.append(thead);
  // Una fila por persona (A4·1: tocar la casilla abre la ventanita)
  const tb = crear('tbody');
  m.personas.forEach((per) => {
    const tr = crear('tr');
    tr.dataset.persona = per;
    if (per === estado.usuario) tr.classList.add('tuya');
    const suyos = new Set();
    const celdas = meses.map((mes, i) => {
      const td = crear('td', mes === hoy ? 'hoy' : mes < hoy ? 'pasado' : null);
      td.dataset.dia = String(i);
      const ancla = 'm|' + per + '|' + mes;
      const b = crear('button', 'pl-celda pm-celda' + (pmes.recien.has(ancla) ? ' recien' : ''));
      b.type = 'button';
      b.dataset.ancla = ancla;
      const lista = m.ordenar(m.de(mes, per));
      const a = m.ausencias.get(mes + '|' + per);
      lista.forEach((c) => { suyos.add(c); b.append(pmChip(m, c, per, mes)); });
      if (a) { b.classList.add('ausente'); b.append(crear('span', 'pl-aus', plAusencia(a.motivo).nombre)); }
      else if (!lista.length) { b.classList.add('libre'); b.append(crear('span', 'pm-libre', 'Libre')); }
      if (lista.length >= PM_AVISO) { b.classList.add('mucho'); b.append(crear('span', 'pm-mucho', pl(lista.length, 'proyecto', 'proyectos') + ' este mes')); }
      if (!a) plAgregar(b, null);
      b.setAttribute('aria-label', plNom(per) + ', ' + pmLargo(mes) + ': ' + (a ? plAusencia(a.motivo).nombre.toLowerCase()
        : lista.length ? lista.map(m.titulo).join('; ') : 'libre') + '. Cambiar');
      if (lista.length && rcEscribe()) b.setAttribute('aria-keyshortcuts', 'Delete');
      b.addEventListener('click', () => {
        if (pmes.armado) { if (!a) pmAsignar(per, pmes.armado, [mes], !lista.includes(pmes.armado)); else avisar(plNom(per) + ' está ausente ' + pmMesesTexto([mes]) + '.'); return; }
        plAbrir({ tipo: 'mes', per, mes, meses: [mes], ancla, q: '' });
      });
      td.append(b);
      return td;
    });
    const th = crear('th');
    th.scope = 'row';
    const q = crear('div', 'pl-quien');
    const tx = crear('span', 'pl-quien-txt');
    const aus = meses.filter((mes) => m.ausencias.has(mes + '|' + per)).length;
    tx.append(crear('b', null, per === estado.usuario ? per + ' · tú' : plNom(per)),
      crear('span', null, suyos.size ? pl(suyos.size, 'proyecto', 'proyectos') + ' en ' + pl(meses.length, 'mes', 'meses') : aus === meses.length ? 'Ausente' : 'Sin proyectos'));
    q.append(crear('span', 'pl-avatar' + (PL_PER_MANO.test(per) ? ' mano' : ''), plIniciales(per)), tx);
    th.append(q);
    tr.append(th, ...celdas);
    tb.append(tr);
  });
  t.append(tb);
  // Abajo, cada mes en una línea de proyectos con cuántas personas van (A4·2); tocar uno lo resalta en todas las filas
  const tf = crear('tfoot'), trf = crear('tr');
  const thf = crear('th', null, 'Proyectos');
  thf.scope = 'row';
  trf.append(thf);
  meses.forEach((mes, i) => {
    const td = crear('td', mes === hoy ? 'hoy' : null);
    td.dataset.dia = String(i);
    const w = crear('div', 'pm-res');
    const claves = m.ordenar([...m.porProy.keys()].filter((k) => k.startsWith(mes + '|')).map((k) => k.slice(8)));
    claves.forEach((c) => {
      const van = m.van(mes, c);
      const b = crear('button', 'pm-res-p');
      b.type = 'button';
      b.dataset.clave = c;
      b.style.setProperty('--pc', m.color(c));
      b.setAttribute('aria-pressed', pmes.foco === c ? 'true' : 'false');
      b.append(crear('span', 'pl-dot'), conFicha(plReqDe(c), m.titulo(c), 't'), crear('span', 'n', String(van.length)));
      b.title = m.titulo(c) + ' en ' + pmNombre(mes) + ': ' + plNoms(van) + (pmes.foco === c ? '. Tocar otra vez deja de resaltarlo' : '. Tocar lo resalta en todas las filas');
      b.addEventListener('click', () => { pmes.foco = pmes.foco === c ? null : c; plPintar(); });
      w.append(b);
    });
    if (!claves.length) w.append(crear('span', 'pm-res-vacio', 'Nada planificado'));
    td.append(w);
    trf.append(td);
  });
  tf.append(trf);
  t.append(tf);
  const marco = crear('div', 'pm-cuerpo');
  marco.append(t);
  // El proyecto resaltado, en una línea: en qué meses y con quiénes
  if (pmes.foco) {
    const f = crear('div', 'pm-foco');
    f.setAttribute('role', 'status');
    f.style.setProperty('--pc', m.color(pmes.foco));
    const partes = meses.filter((mes) => m.van(mes, pmes.foco).length).map((mes) => pmNombre(mes) + ' (' + plNoms(m.van(mes, pmes.foco)) + ')');
    f.append(crear('span', 'pl-dot'), ponerConFicha(crear('b'), plReqDe(pmes.foco), m.titulo(pmes.foco)), crear('span', null, partes.length ? partes.join(' · ') : 'sin nadie en estos meses'));
    const x = crear('button', 'cx-enlace', 'Dejar de resaltar');
    x.type = 'button';
    x.addEventListener('click', () => { pmes.foco = null; plPintar(); });
    f.append(x);
    marco.prepend(f);
  }
  cont.append(marco, pmPanelSinMes(m));
  pmResaltar(pmes.foco);
}
// «Sin mes»: los proyectos activos sin nadie en estos meses, para arrastrar a una casilla o tocar y después las casillas
function pmPanelSinMes(m) {
  const sec = crear('section', 'pm-sinmes');
  sec.setAttribute('aria-label', 'Proyectos activos sin nadie en estos meses');
  const cab = crear('div', 'pm-sinmes-cab');
  cab.append(crear('h2', null, 'Sin mes'), crear('span', 'pm-sinmes-n', String(m.sinMes.length)));
  cab.append(info('Los proyectos activos sin nadie en los meses a la vista. Arrastra uno a la casilla de una persona en un mes, o tócalo y después toca las casillas. También puedes tocar una casilla y marcarlo en la ventanita. Arrastrar un proyecto desde una casilla lo mueve (con Ctrl, lo copia).', 'Cómo se asigna un proyecto a un mes'));
  sec.append(cab);
  if (pmes.armado) {
    const bar = crear('div', 'pl-arr-colocando');
    bar.setAttribute('role', 'status');
    const p = crear('p');
    p.append('Toca las casillas donde va ', ponerConFicha(crear('b'), plReqDe(pmes.armado), m.titulo(pmes.armado)), '. Otra vez en la misma, lo quita.');
    const listo = crear('button', 'cx-boton pl-arr-listo', 'Listo');
    listo.type = 'button';
    listo.addEventListener('click', () => { pmes.armado = null; plPintar(); });
    bar.append(p, listo);
    sec.append(bar);
  }
  const lista = crear('div', 'pm-sinmes-lista');
  // Sin poder escribir (el teléfono, solo lectura) es solo su nombre: un botón que no hace nada no aparece (regla del usuario)
  const puede = rcEscribe();
  m.sinMes.forEach((p) => {
    const b = crear(puede ? 'button' : 'span', 'pm-res-p pm-sm');
    b.dataset.clave = p.clave;
    b.style.setProperty('--pc', m.color(p.clave));
    b.append(crear('span', 'pl-dot'), conFicha(plReqDe(p.clave), p.titulo, 't'));
    b.title = p.titulo + (p.lugar ? ' · ' + p.lugar : '');
    if (puede) {
      const sel = pmes.armado === p.clave;
      b.type = 'button';
      b.setAttribute('aria-pressed', sel ? 'true' : 'false');
      b.title += sel ? '. Tocar otra vez deja de ponerlo' : '. Arrástralo a una casilla, o tócalo y después toca las casillas';
      pmArrastrable(b, { clave: p.clave, titulo: p.titulo });
      b.addEventListener('click', () => { pmes.armado = sel ? null : p.clave; plPintar(); });
    }
    lista.append(b);
  });
  if (!m.sinMes.length) lista.append(crear('p', 'pm-res-vacio', m.activos.length ? 'Todos los proyectos activos tienen a alguien en estos meses.' : 'No hay proyectos en ejecución en el Recorrido.'));
  sec.append(lista);
  return sec;
}

// ---- La ventanita de una casilla de mes (A4·1: la misma de la semana, con «Qué meses») -------------------------------
function pmPintarPop(primera) {
  const pop = $('#plPop');
  const x = planif.pop;
  const meses = pmMeses();
  if (!meses.includes(x.mes)) { plCerrarPop(false); return; }
  x.meses = x.meses.filter((mm) => meses.includes(mm));
  if (!x.meses.length) x.meses = [x.mes];
  const m = pmModelo(meses);
  const cuerpo = $('#plPopCuerpo');
  const act = document.activeElement;
  const enfocado = act && pop.contains(act) ? act.dataset.op : null;
  const scroll = cuerpo.scrollTop;
  cuerpo.textContent = '';
  $('#plPopSiguiente').hidden = true;
  pmPopMeses(m, meses, x);
  const uno = x.meses.length === 1 ? x.meses[0] : null;
  const ausDe = (mes) => m.ausencias.get(mes + '|' + x.per);
  const aus = uno && ausDe(uno);
  const n = uno ? m.de(uno, x.per).length : 0;
  $('#plPopTit').textContent = plNom(x.per) + ' · ' + (uno ? pmLargo(uno) : pl(x.meses.length, 'mes', 'meses'));
  $('#plPopSub').textContent = uno ? (aus ? plAusencia(aus.motivo).nombre : pl(n, 'proyecto', 'proyectos') + ' este mes') : 'Lo que marques vale ' + pmMesesTexto(x.meses);
  const libres = x.meses.filter((mes) => !ausDe(mes));
  if (aus) cuerpo.append(crear('p', 'pl-pop-nota tinte', plNom(x.per) + ' está ausente este mes (' + plAusencia(aus.motivo).nombre.toLowerCase() + '). Quita la ausencia para asignarle proyectos.'));
  else if (uno && n >= PM_AVISO) cuerpo.append(crear('p', 'pl-pop-nota tinte', plNom(x.per) + ' ya tiene ' + n + ' proyectos este mes. Se puede agregar otro, pero revisa si le alcanza el tiempo.'));
  else if (!uno && libres.length < x.meses.length) cuerpo.append(crear('p', 'pl-pop-nota tinte', 'Al agregar se salta ' + pmMesesTexto(x.meses.filter(ausDe)).replace(/^en /, '') + ' (ausente).'));
  // Los proyectos activos y lo que ya tiene esos meses
  const ops = m.activos.slice();
  m.ordenar([...new Set(x.meses.flatMap((mes) => m.de(mes, x.per)))]).forEach((c) => { if (!ops.some((p) => p.clave === c)) ops.push(m.proyectos.get(c)); });
  const ul = crear('ul', 'pl-ops');
  ul.setAttribute('aria-label', 'Proyectos de ' + plNom(x.per) + ' ' + pmMesesTexto(x.meses));
  const filtrar = ops.length > 7 ? plBuscador(x, cuerpo, ul, 'Buscar proyecto') : null;
  const sinMes = new Set(m.sinMes.map((p) => p.clave));
  ops.forEach((p) => {
    const con = x.meses.filter((mes) => m.de(mes, x.per).includes(p.clave));
    const faltan = libres.filter((mes) => !con.includes(mes));
    const cb = plCasilla('c|' + p.clave, con.length > 0 && !faltan.length, !con.length && !libres.length, (v) => pmAsignar(x.per, p.clave, x.meses, v));
    cb.indeterminate = con.length > 0 && faltan.length > 0;
    const dot = crear('span', 'pl-dot');
    dot.style.setProperty('--pc', m.color(p.clave));
    const otros = uno ? m.van(uno, p.clave).filter((q) => q !== x.per) : [];
    const sub = plSub([p.lugar, otros.length ? 'con ' + plNoms(otros) : '', con.length && con.length < x.meses.length ? 'va ' + con.map(pmCorto).join(', ').toLowerCase() : ''],
      sinMes.has(p.clave) ? 'Sin nadie en estos meses' : '');
    plOpcion(ul, norm([p.titulo, p.lugar, p.tag, p.req].join(' ')), cb, dot, p.titulo, sub);
  });
  if (ops.length) cuerpo.append(ul);
  else cuerpo.append(crear('p', 'pl-pop-nota', 'No hay proyectos en ejecución en el Recorrido.'));
  if (filtrar) filtrar();
  // Una ausencia de todo el mes
  const sec = crear('div', 'pl-pop-sec');
  sec.append(crear('h4', null, 'Ausencia todo el mes'));
  const fila = crear('div', 'pl-aus-ops');
  const conAus = x.meses.filter(ausDe);
  const conProy = x.meses.some((mes) => m.de(mes, x.per).length);
  PL_AUSENCIAS.forEach((a) => {
    const b = crear('button', 'pl-aus-op', a.nombre);
    b.type = 'button';
    b.dataset.op = 'a|' + a.id;
    const es = conAus.length === x.meses.length && x.meses.every((mes) => ausDe(mes).motivo === a.id);
    b.setAttribute('aria-pressed', es ? 'true' : 'false');
    b.title = es ? 'Quitar la ausencia' : plNom(x.per) + ' no está disponible ' + pmMesesTexto(x.meses) + (conProy ? ': sale de sus proyectos de ' + (uno ? 'ese mes' : 'esos meses') : '');
    b.addEventListener('click', () => pmAusentar(x.per, x.meses, es ? '' : a.id));
    fila.append(b);
  });
  if (conAus.length && !fila.querySelector('[aria-pressed="true"]')) {
    const b = crear('button', 'pl-aus-op', 'Quitar ausencia');
    b.type = 'button';
    b.dataset.op = 'a|';
    b.addEventListener('click', () => pmAusentar(x.per, conAus, ''));
    fila.append(b);
  }
  sec.append(fila);
  cuerpo.append(sec);
  cuerpo.scrollTop = primera ? 0 : scroll;
  plColocarPop();
  const volver = enfocado && pop.querySelector('[data-op="' + CSS.escape(enfocado) + '"]');
  if (volver && !volver.disabled) volver.focus({ preventScroll: true });
  else if (primera || enfocado) {
    const f = cuerpo.querySelector(MOVIL.matches ? 'input[type="checkbox"]:not([disabled]), button:not([disabled])' : 'input:not([disabled]), button:not([disabled])');
    if (f) f.focus({ preventScroll: true });
  }
}
// La franja «Qué meses»: lo que se marca vale para todos los meses elegidos, en un solo paso
function pmPopMeses(m, meses, x) {
  const cont = $('#plPopDias');
  cont.textContent = '';
  cont.hidden = false;
  cont.setAttribute('aria-label', 'Qué meses');
  const elegir = (ms) => { x.meses = ms; plPintarPop(false); };
  const iguales = (ms) => ms.length === x.meses.length && ms.every((mm) => x.meses.includes(mm));
  const cab = crear('div', 'pl-dias-cab');
  cab.append(crear('span', 'pl-dias-tit', 'Qué meses'));
  const rapido = (op, txt, ms, titulo) => {
    if (!ms.length) return;
    const b = crear('button', 'pl-dias-r', txt);
    b.type = 'button';
    b.dataset.op = op;
    b.title = titulo;
    b.setAttribute('aria-pressed', iguales(ms) ? 'true' : 'false');
    b.addEventListener('click', () => elegir(ms));
    cab.append(b);
  };
  rapido('d|todos', 'Los ' + meses.length + ' meses', meses, 'Elegir todos los meses a la vista');
  rapido('d|libres', 'Meses libres', meses.filter((mes) => !m.ausencias.has(mes + '|' + x.per) && !m.de(mes, x.per).length), 'Los meses en que ' + plNom(x.per) + ' no tiene proyectos ni ausencia');
  if (!iguales([x.mes])) rapido('d|solo', 'Solo ' + pmNombre(x.mes), [x.mes], 'Volver al mes de la casilla: ' + pmLargo(x.mes));
  const fila = crear('div', 'pl-dias-fila');
  meses.forEach((mes) => {
    const si = x.meses.includes(mes);
    const b = crear('button', 'pl-dia-op' + (mes === pmHoy() ? ' hoy' : mes < pmHoy() ? ' pasado' : ''));
    b.type = 'button';
    b.dataset.op = 'd|' + mes;
    b.setAttribute('aria-pressed', si ? 'true' : 'false');
    b.append(crear('span', null, mes.slice(0, 4)), crear('b', null, pmCorto(mes)));
    const au = m.ausencias.get(mes + '|' + x.per);
    const n = m.de(mes, x.per).length;
    const como = au ? 'ausente (' + plAusencia(au.motivo).nombre.toLowerCase() + ')' : n ? pl(n, 'proyecto', 'proyectos') : 'libre';
    if (au) b.classList.add('bloq');
    b.setAttribute('aria-label', pmLargo(mes) + ', ' + como);
    b.title = pmLargo(mes) + ': ' + como + (!si ? '. Toca para sumarlo' : x.meses.length > 1 ? '. Toca para sacarlo' : '');
    b.addEventListener('click', () => { if (!si || x.meses.length > 1) elegir(si ? x.meses.filter((mm) => mm !== mes) : x.meses.concat(mes).sort()); });
    fila.append(b);
  });
  cont.append(cab, fila);
}
