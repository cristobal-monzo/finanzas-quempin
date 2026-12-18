/* Portal QUEMPIN — la cuenta Microsoft 365 y los accesos de cada persona (2026-11-26).
   Pedido del usuario: que cada persona entre con su cuenta de QUEMPIN SPA (../cuenta.js) y que un administrador
   cambie, desde su usuario, qué ve y qué edita cada uno. Por ahora todos tienen acceso total, como antes.
   - Sin cuenta, una pantalla tapa el Portal con «Entrar con Microsoft». La cuenta fija las iniciales (el usuario
     de siempre, quempin_usuario): si el nombre de la cuenta no basta, se elige a mano como antes.
   - Los permisos viven en la carpeta de Intercambio, publicado/accesos.json (esquema accesos): un administrador
     los cambia en «Configuración y conexiones». Sin archivo, o lo que no está, es acceso total.
   - «oculto»: la herramienta no aparece en el Inicio, el menú ni el buscador (iniApagada) y no se abre.
     «ver» (solo vistas del Portal): se ve como el resumen del teléfono, sin poder cambiar nada (soloLectura()).
   Ordena el trabajo del equipo; no es seguridad: los datos los protege la contraseña del equipo. */
'use strict';

const ACC_NIVELES = { editar: 'Edita', ver: 'Solo ve', oculto: 'No le aparece' };
const ACC_FUERA = new Set(['inicio', 'conexiones']);      // siempre a la vista: sin ellas no se conecta ni se cambia esto
const acc = {
  cuenta: null,          // la de ../cuenta.js, o null
  datos: null,           // publicado/accesos.json (sus datos), o null si no hay
  leido: false,          // ya se intentó leer la carpeta
  borrador: null,        // lo que el administrador está cambiando
  guardando: false
};

// ---- La cuenta ---------------------------------------------------------------------------------------------
const accHayCuenta = () => typeof window.QuempinCuenta === 'object' && !!window.QuempinCuenta;
function accVuelta() { return location.origin + RUTA_PORTAL; }
// Las iniciales de la cuenta (las del registro, o las que fijó un administrador para su correo), o ''
function accIniciales() {
  if (!acc.cuenta || !accHayCuenta()) return '';
  const nombres = {};
  USUARIOS.forEach((u) => { if (REG.nombres && REG.nombres[u]) nombres[u] = REG.nombres[u]; });
  return usuarioValido(QuempinCuenta.iniciales(acc.cuenta, nombres, acc.datos ? acc.datos.cuentas : null));
}
// La cuenta fija al usuario: lo de siempre (quempin_usuario) queda con sus iniciales, para el Formulador también.
function accFijarUsuario() {
  const ini = accIniciales();
  if (!ini || ini === estado.usuario) return;
  estado.usuario = ini;
  try { localStorage.setItem(LS.usuario, ini); } catch (e) { /* solo esta visita */ }
  pintarUsuario();
  if (typeof rcAlCambiarUsuario === 'function') rcAlCambiarUsuario();
}
function accPintarEntrada() {
  const sin = !acc.cuenta;
  document.documentElement.classList.toggle('sin-cuenta', sin);
  $('#entrada').hidden = !sin;
  const err = accHayCuenta() ? QuempinCuenta.error() : 'No se pudo cargar el inicio de sesión. Recarga la página.';
  $('#entradaError').textContent = err;
  $('#entradaError').hidden = !err;
  $('#entradaBoton').disabled = !accHayCuenta();
  if (sin) $('#entradaBoton').focus();
}
async function accArrancar() {
  // Dentro de otro Portal (el freno del portal anidado) no se pide nada: lo pide el de afuera
  if (window !== window.top) { acc.cuenta = { nombre: '', correo: 'marco' }; return; }
  if (accHayCuenta()) {
    try { await QuempinCuenta.listo; } catch (e) { /* el error queda en QuempinCuenta.error() */ }
    acc.cuenta = QuempinCuenta.actual();
  }
  accPintarEntrada();
  accFijarUsuario();
  pintarUsuario();
}
function accEntrar(cambiar) {
  if (!accHayCuenta()) return;
  QuempinCuenta.entrar({ vuelta: accVuelta(), cambiar: !!cambiar }).catch((e) => {
    $('#entradaError').textContent = String(e && e.message || e);
    $('#entradaError').hidden = false;
  });
}
function accSalir() {
  cerrarUsuario(false);
  if (!confirm('¿Salir de tu cuenta de Microsoft en este equipo? Para volver a usar el Portal hay que entrar de nuevo.')) return;
  if (adPortalOcupado() && !confirm('Hay algo sin guardar o abierto. ¿Salir igual?')) return;
  // Lo bajado de SharePoint con esta cuenta no queda en el equipo (js/graph.js)
  gxOlvidar().finally(() => QuempinCuenta.salir({ microsoft: true, vuelta: accVuelta() }));
}

// ---- Los niveles -------------------------------------------------------------------------------------------
const accAdministradores = () => (acc.datos && Array.isArray(acc.datos.administradores) && acc.datos.administradores.length
  ? acc.datos.administradores : (Array.isArray(REG.administradores) ? REG.administradores : []));
const accEsAdmin = (ini) => !!ini && accAdministradores().includes(ini);
// Las herramientas que se pueden configurar, y los niveles de cada una (las que no son vistas: se abren o no)
const accHerramientas = () => REG.herramientas.filter((h) => !ACC_FUERA.has(h.id) && h.grupo !== 'oculto' && !h.soloAdmin);
const accNivelesDe = (h) => (h.tipo === 'vista' ? ['editar', 'ver', 'oculto'] : ['editar', 'oculto']);
function accNivel(id, ini) {
  ini = ini === undefined ? estado.usuario : ini;
  const h = HERR.get(id);
  if (h && h.soloAdmin) return accEsAdmin(ini) ? 'editar' : 'oculto';      // «Uso del Portal» (2026-12-18): solo el administrador
  if (ACC_FUERA.has(id) || !ini || accEsAdmin(ini)) return 'editar';      // sin usuario: como antes, todo
  const fam = h && h.familia && h.alias ? h.familia : id;                   // «Ingresar avance» sigue a su tablero
  const p = acc.datos && acc.datos.personas ? acc.datos.personas[ini] : null;
  const n = p ? p[fam] : '';
  return n === 'ver' || n === 'oculto' ? n : 'editar';
}
const accOculta = (h) => accNivel(h.id) === 'oculto';
// La herramienta a la vista es de «solo ve» para esta persona (soloLectura() de js/resumen.js lo suma)
function accSoloVer() {
  const a = estado.activa;
  return !!a && a !== 'inicio' && accNivel(a) === 'ver';
}
// La marca html.solo-lectura sigue a la herramienta a la vista (la pone también el resumen del teléfono)
function accPintarSoloLectura() {
  document.documentElement.classList.toggle('solo-lectura', soloLectura());
}
// Después de leer los permisos: el Inicio, el menú y el buscador se rearman sin lo oculto
function accAplicar() {
  accFijarUsuario();
  document.querySelectorAll('#iniAreas .ini-tiles').forEach((ul) => { ul.textContent = ''; });
  construirMenu();
  if (typeof pintarGrupos === 'function') pintarGrupos();
  if (!$('#vistaInicio').hidden) pintarInicio();
  // Una herramienta abierta que ahora no le aparece se cierra
  estado.pestanas.slice().forEach((p) => { if (accNivel(p.herr) === 'oculto') cerrar(p.familia); });
  accPintarSoloLectura();
  if (cxArmada && !$('#vistaConexiones').hidden) accPintarTabla();
}

// ---- La carpeta: publicado/accesos.json ----------------------------------------------------------------------
async function accLeer(dir) {
  let s = null;
  try { s = await rcJson(await rcSub(dir, 'publicado'), 'accesos.json'); } catch (e) { s = null; }
  const d = s && s.datos && typeof s.datos === 'object' ? s.datos : null;
  const antes = JSON.stringify(acc.datos);
  acc.datos = d ? { administradores: Array.isArray(d.administradores) ? d.administradores : [],
    cuentas: d.cuentas && typeof d.cuentas === 'object' ? d.cuentas : {},
    personas: d.personas && typeof d.personas === 'object' ? d.personas : {}, por: texto(d.por), t: texto(d.t) } : null;
  const cambio = !acc.leido || antes !== JSON.stringify(acc.datos);
  acc.leido = true;
  if (cambio) accAplicar();
}
async function accGuardar() {
  if (acc.guardando || !acc.borrador) return;
  if (mvNoSe()) return;
  if (!rcEscribe()) { avisar('Para guardar los accesos, conecta la carpeta del equipo.'); return; }
  if (!accEsAdmin(estado.usuario)) { avisar('Solo un administrador cambia los accesos.'); return; }
  const b = acc.borrador;
  if (!b.administradores.length) { avisar('Tiene que quedar al menos un administrador.'); return; }
  if (!b.administradores.includes(estado.usuario) && !confirm('Te quitas como administrador: después no podrás cambiar los accesos. ¿Seguir?')) return;
  acc.guardando = true;
  $('#accGuardar').disabled = true;
  try {
    // Solo lo que no es «editar»: lo que no está es acceso total
    const personas = {};
    Object.keys(b.personas).forEach((ini) => {
      const p = {};
      Object.keys(b.personas[ini]).forEach((id) => { const n = b.personas[ini][id]; if (n === 'ver' || n === 'oculto') p[id] = n; });
      if (Object.keys(p).length) personas[ini] = p;
    });
    const cuentas = {};
    Object.keys(b.correos).forEach((ini) => { const c = texto(b.correos[ini]).toLowerCase(); if (/^[^@\s]+@[^@\s]+$/.test(c)) cuentas[c] = ini; });
    const sobre = { esquema: 'quempin.intercambio/1', herramienta: 'portal', generado: new Date().toISOString(),
      datos: { administradores: b.administradores.slice(), cuentas, personas, por: estado.usuario, t: new Date().toISOString() } };
    await exigirEsquema(rc.dir, 'accesos', sobre);
    const pub = await rc.dir.getDirectoryHandle('publicado', { create: true });
    const w = await (await pub.getFileHandle('accesos.json', { create: true })).createWritable();
    await w.write(JSON.stringify(sobre, null, 1));
    await w.close();
    acc.datos = sobre.datos;
    acc.borrador = null;
    avisar('Accesos guardados. Cada persona los ve al abrir o recargar el Portal.');
    accAplicar();
  } catch (e) {
    console.error(e);
    avisar('No se guardaron los accesos: ' + (e && e.message ? e.message : e));
  }
  acc.guardando = false;
  $('#accGuardar').disabled = false;
}

// ---- «Accesos del equipo» en Configuración y conexiones (solo administradores) --------------------------------
function accBorrador() {
  if (acc.borrador) return acc.borrador;
  const personas = {};
  const correos = {};
  const asignadas = acc.datos ? acc.datos.cuentas : {};
  USUARIOS.forEach((ini) => {
    personas[ini] = Object.assign({}, acc.datos && acc.datos.personas ? acc.datos.personas[ini] : {});
    correos[ini] = Object.keys(asignadas || {}).find((c) => asignadas[c] === ini) || '';
  });
  acc.borrador = { administradores: accAdministradores().slice(), personas, correos };
  return acc.borrador;
}
function accPintarTabla() {
  const sec = $('#accPanel');
  const admin = accEsAdmin(estado.usuario) && !!acc.cuenta;
  sec.hidden = !admin;
  if (!admin) return;
  const b = accBorrador();
  const tabla = $('#accTabla');
  tabla.textContent = '';
  const cab = crear('thead');
  const fc = crear('tr');
  fc.append(crear('th', '', 'Herramienta'));
  USUARIOS.forEach((ini) => { const th = crear('th', 'acc-per', ini); th.scope = 'col'; th.title = (REG.nombres && REG.nombres[ini]) || ini; fc.append(th); });
  cab.append(fc);
  const cuerpo = crear('tbody');
  // Quién administra: ve y edita todo y cambia esta tabla
  const fa = crear('tr', 'acc-admin');
  const tha = crear('th', '', 'Administra');
  tha.scope = 'row';
  fa.append(tha);
  USUARIOS.forEach((ini) => {
    const td = crear('td');
    const c = crear('input');
    c.type = 'checkbox';
    c.checked = b.administradores.includes(ini);
    c.setAttribute('aria-label', ini + ' administra');
    c.disabled = !rcEscribe();
    c.addEventListener('change', () => {
      b.administradores = c.checked ? b.administradores.concat(ini) : b.administradores.filter((x) => x !== ini);
      accPintarTabla();
    });
    td.append(c);
    fa.append(td);
  });
  cuerpo.append(fa);
  accHerramientas().forEach((h) => {
    const tr = crear('tr');
    const th = crear('th', '', h.corto || h.nombre);
    th.scope = 'row';
    th.title = h.nombre;
    tr.append(th);
    USUARIOS.forEach((ini) => {
      const td = crear('td');
      if (b.administradores.includes(ini)) { td.append(crear('span', 'acc-todo', 'Todo')); tr.append(td); return; }
      const s = crear('select', 'acc-nivel');
      s.setAttribute('aria-label', (h.corto || h.nombre) + ' · ' + ini);
      accNivelesDe(h).forEach((n) => {
        const o = crear('option', '', n === 'editar' && h.tipo !== 'vista' ? 'La abre' : ACC_NIVELES[n]);
        o.value = n;
        s.append(o);
      });
      s.value = b.personas[ini][h.id] || 'editar';
      s.dataset.nivel = s.value;
      s.disabled = !rcEscribe();
      s.addEventListener('change', () => { b.personas[ini][h.id] = s.value; s.dataset.nivel = s.value; });
      td.append(s);
      tr.append(td);
    });
    cuerpo.append(tr);
  });
  // El correo de cada uno: solo si el nombre de su cuenta no basta para saber quién es
  const fco = crear('tr', 'acc-correos');
  const thc = crear('th', '', 'Correo de su cuenta');
  thc.scope = 'row';
  fco.append(thc);
  USUARIOS.forEach((ini) => {
    const td = crear('td');
    const c = crear('input', 'acc-correo');
    c.type = 'email';
    c.placeholder = 'si no lo reconoce';
    c.value = b.correos[ini] || '';
    c.setAttribute('aria-label', 'Correo de la cuenta de ' + ini);
    c.disabled = !rcEscribe();
    c.addEventListener('input', () => { b.correos[ini] = c.value; });
    td.append(c);
    fco.append(td);
  });
  cuerpo.append(fco);
  tabla.append(cab, cuerpo);
  const ult = acc.datos && acc.datos.t ? 'Últimos cambios: ' + acc.datos.por + ', ' + new Date(acc.datos.t).toLocaleString('es-CL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + '.' : 'Todos tienen acceso total.';
  $('#accEstado').textContent = rcEscribe() ? ult : ult + ' Para cambiarlos, conecta la carpeta del equipo.';
  $('#accGuardar').hidden = !rcEscribe();
  $('#accDeshacer').hidden = !rcEscribe();
}
function accDeshacer() {
  acc.borrador = null;
  accPintarTabla();
}

// ---- La cuenta en la ventana del usuario ------------------------------------------------------------------------
function accPintarUsuario() {
  const c = acc.cuenta && acc.cuenta.correo !== 'marco' ? acc.cuenta : null;
  const fija = !!accIniciales();
  $('#usrCuenta').hidden = !c;
  if (c) {
    $('#usrCuentaNombre').textContent = c.nombre || c.correo;
    $('#usrCuentaCorreo').textContent = c.correo;
  }
  // Con la cuenta reconocida, las iniciales no se eligen: son las suyas
  $('#listaUsuarios').hidden = fija;
  $('#sinUsuario').hidden = fija;
  $('#usrElegir').hidden = fija;
  $('#salirCuenta').hidden = !c;
}

$('#entradaBoton').addEventListener('click', () => accEntrar(false));
$('#salirCuenta').addEventListener('click', accSalir);
$('#accGuardar').addEventListener('click', accGuardar);
$('#accDeshacer').addEventListener('click', accDeshacer);
// Si en otra pestaña se entra o se sale, esta se pone igual
window.addEventListener('storage', (e) => {
  if (!accHayCuenta() || (e.key !== QuempinCuenta.GUARDADA && e.key !== null)) return;
  const antes = acc.cuenta ? acc.cuenta.correo : '';
  acc.cuenta = QuempinCuenta.actual();
  if ((acc.cuenta ? acc.cuenta.correo : '') === antes) return;
  accPintarEntrada();
  accFijarUsuario();
  pintarUsuario();
});
