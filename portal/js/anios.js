'use strict';
/* Portal QUEMPIN — El selector de año (an*). 2026-12-28, pedido del usuario: «un selector de año en el que se pueda
   elegir más de uno» y «que para el 2027 el portal esté bien preparado para el cambio, con un inicio limpio».
   Decisiones del usuario (2026-12-28):
   - Un solo selector, en la cabecera; cada navegador guarda lo suyo (quempin_portal_anios).
   - Estricto: con solo 2027 se ve solo lo de 2027. Lo de otro año que sigue vivo aparece si se marca ese año. Una
     línea en cada vista dice cuánto queda fuera y lo muestra con un clic.
   - El año de un requerimiento es el de su fecha de apertura; sin apertura, el de su cierre.
   - Desde 2027 el N° se reinicia cada año: el año y un correlativo de 3 cifras (27001, 27002…; 2028 → 28001). El año
     de esos N° sale del N° mismo. Lo calcula igual Sistema Intercambio/planilla_escritura.py (siguiente_del_anio).
   «Inicio limpio»: lo elegido vale para el año en que se eligió. Al llegar un año nuevo, el selector vuelve solo al año
   en curso. Filtra lo que se ve en Requerimientos, el Recorrido y Proyectos en ejecución; el buscador encuentra todo,
   con lo de otros años al final. No toca lo que leen la Planificación, las notificaciones ni los diálogos.
   Desde el 2026-12-30 también filtra las herramientas que se abren dentro (tableros y Formulador): anAplicar les avisa
   por QuempinAnio.cambiar(); la regla de lo elegido está en ../filtro-anio.js, común con ellas. */

const ANIO_CORRELATIVO = QuempinAnio.CORRELATIVO;     // el mismo de planilla_escritura.py
const ANIO_SIN_FECHA = QuempinAnio.SIN_FECHA;         // lo que no trae ninguna fecha es de antes del selector

const anios = { elegidos: [], recien: false };

// ---- El año de cada cosa -------------------------------------------------------------------------------------------
const anBloque = (anio) => (anio >= ANIO_CORRELATIVO ? (anio % 100) * 1000 : null);
// El año de un N° por año (27001 → 2027), o null si es un N° seguido de antes (3–353)
const anDeN = QuempinAnio.deN;
const anDeFecha = (v) => { const f = rcFecha(v); return f ? f.getFullYear() : null; };
function anDeReq(r) {
  if (!r) return null;
  return anDeN(r.numero) || anDeFecha(r.apertura) || anDeFecha(r.cierre);
}
// Una tarjeta del Recorrido: su requerimiento, su N°, el año de su carpeta de entregados o su formulación
function anDeTarjeta(t) {
  const g = t.entregado ? /\b(20\d\d)\b/.exec(texto(t.entregado.grupo)) : null;
  return anDeReq(t.planilla) || anDeN(t.req) || (g ? Number(g[1]) : null)
    || anDeFecha(t.formulacion && t.formulacion.modificado) || ANIO_SIN_FECHA;
}
const anDeFila = (r) => anDeReq(r) || ANIO_SIN_FECHA;

/* El N° de un requerimiento nuevo desde 2027: el siguiente del bloque del año, o null si el año todavía numera seguido.
   `tomados`: los N° que ya usa algo; `eliminados`: los que se borraron desde el Portal (solo se reusan los del año). */
function anSiguienteN(tomados, eliminados, anio = new Date().getFullYear()) {
  const base = anBloque(anio);
  if (base === null) return null;
  const del = (n) => n > base && n < base + 1000;
  const libre = (eliminados || []).filter((n) => del(n) && !tomados.has(n)).sort((a, b) => a - b)[0];
  return libre || Math.max(base, ...[...tomados].filter(del)) + 1;
}

// ---- Lo elegido ----------------------------------------------------------------------------------------------------
// De otro año (o nada guardado): el año en curso, el inicio limpio
function anLeer() { anios.elegidos = QuempinAnio.leer(); }
function anGuardar() {
  try { localStorage.setItem(LS.anios, JSON.stringify({ anios: anios.elegidos, hecho: new Date().getFullYear() })); } catch (e) { /* solo esta visita */ }
}
function anVista() { return anios.elegidos.slice(); }      // la leen las herramientas al abrirse (../filtro-anio.js)
const anTodos = () => !anios.elegidos.length;
const anVale = (anio) => anTodos() || anios.elegidos.includes(anio);
const anTarjetaVale = (t) => anVale(anDeTarjeta(t));
const anFilaVale = (r) => anVale(anDeFila(r));

// Los años que hay en los datos, del más nuevo al más viejo; siempre el año en curso
function anDisponibles() {
  const s = new Set([new Date().getFullYear()]);
  ((rc.datos && rc.datos.requerimientos) || []).forEach((r) => s.add(anDeFila(r)));
  (rc.tarjetas || []).concat(rc.entregadas || []).forEach((t) => s.add(anDeTarjeta(t)));
  anios.elegidos.forEach((a) => s.add(a));
  return [...s].filter((a) => a > 2000 && a < 2100).sort((a, b) => b - a);
}
function anTexto() {
  if (anTodos()) return 'Todos los años';
  const e = anios.elegidos.slice().sort((a, b) => a - b);
  return e.length <= 2 ? e.join(' + ') : e.length + ' años';
}

// ---- El botón y su lista -------------------------------------------------------------------------------------------
function anPintarBoton() {
  const b = $('#btnAnio');
  if (!b) return;
  const v = $('#anioActual');
  v.textContent = '';
  // En el teléfono, más corto: el más nuevo y «+» si hay más, «Todos»
  const corto = anTodos() ? 'Todos' : Math.max(...anios.elegidos) + (anios.elegidos.length > 1 ? '+' : '');
  v.append(crear('span', 'an-largo', anTexto()), crear('span', 'an-corto', corto));
  b.title = 'Años a la vista: ' + anTexto();
  b.classList.toggle('otro', !anTodos() && !(anios.elegidos.length === 1 && anios.elegidos[0] === new Date().getFullYear()));
}
function anPintarLista() {
  const ul = $('#anLista');
  ul.textContent = '';
  const cuenta = new Map();
  ((rc.datos && rc.datos.requerimientos) || []).forEach((r) => { const a = anDeFila(r); cuenta.set(a, (cuenta.get(a) || 0) + 1); });
  anDisponibles().forEach((a) => {
    const li = crear('li');
    const lab = crear('label', 'an-op');
    const cb = crear('input');
    cb.type = 'checkbox';
    cb.value = String(a);
    cb.checked = !anTodos() && anios.elegidos.includes(a);
    cb.addEventListener('change', () => anCambiar(a, cb.checked));
    const n = cuenta.get(a) || 0;
    lab.append(cb, crear('span', 'an-anio', String(a)), crear('span', 'an-n', n ? pl(n, 'requerimiento', 'requerimientos') : 'sin requerimientos'));
    li.append(lab);
    ul.append(li);
  });
  $('#anTodos').setAttribute('aria-pressed', String(anTodos()));
}
function anAbrir() {
  cerrarUsuario(false);
  ntCerrar(false);
  plCerrarPop(false);
  anPintarLista();
  $('#anPanel').hidden = false;
  $('#btnAnio').setAttribute('aria-expanded', 'true');
  anios.recien = true;
  setTimeout(() => { anios.recien = false; }, 0);
  const primero = $('#anPanel input, #anPanel button');
  if (primero) primero.focus();
}
function anCerrar(devolverFoco) {
  const p = $('#anPanel');
  if (!p || p.hidden) return;
  p.hidden = true;
  $('#btnAnio').setAttribute('aria-expanded', 'false');
  if (devolverFoco) $('#btnAnio').focus();
}
// Marcar o desmarcar un año. Desmarcar el último deja «Todos los años» (nunca una vista vacía por no elegir nada).
function anCambiar(anio, marcado) {
  const s = new Set(anTodos() ? [] : anios.elegidos);
  if (marcado) s.add(anio); else s.delete(anio);
  anios.elegidos = [...s].sort((a, b) => b - a);
  anAplicar();
}
function anElegir(lista) {
  anios.elegidos = lista.slice().sort((a, b) => b - a);
  anAplicar();
}
function anAplicar() {
  anGuardar();
  anPintarBoton();
  if (!$('#anPanel').hidden) anPintarLista();
  if (rc.leido > 0) {
    rcPintar();
    pqPintar();
    if ($('#ejProyecto').hidden) ejPintar();
  }
  estado.pestanas.forEach(anAlMarco);
}
// El año elegido, a la herramienta de una pestaña (también al terminar de cargar: pudo cambiar mientras tanto)
function anAlMarco(p) {
  try {
    const w = ventanaDe(p);
    if (w && w.QuempinAnio) w.QuempinAnio.cambiar(anios.elegidos.slice());
  } catch (e) { /* una página de otro sitio */ }
}

/* La línea de lo que queda fuera, en cada vista: «12 de 2026 no se ven · Ver también 2026». ocultos: los años de lo
   que calza con los demás filtros pero no con el año. */
function anNota(id, ocultos) {
  const p = $('#' + id);
  if (!p) return;
  p.textContent = '';
  const porAnio = new Map();
  ocultos.forEach((a) => porAnio.set(a, (porAnio.get(a) || 0) + 1));
  const lista = [...porAnio.keys()].sort((a, b) => b - a);
  p.hidden = !lista.length;
  if (!lista.length) return;
  const partes = lista.map((a) => porAnio.get(a) + ' de ' + a);
  p.append(document.createTextNode(partes.join(', ') + ' no ' + (ocultos.length === 1 ? 'se ve' : 'se ven') + ' por el año elegido. '));
  const b = crear('button', 'cx-enlace', lista.length === 1 ? 'Ver también ' + lista[0] : 'Ver todos los años');
  b.type = 'button';
  b.addEventListener('click', () => (lista.length === 1 ? anElegir(anios.elegidos.concat(lista)) : anElegir([])));
  p.append(b);
}
anLeer();
