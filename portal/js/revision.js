'use strict';
// ---- Revisar documentos (2026-12-17, pedido del usuario) ------------------------------------------------------------
// El KPI «Pendientes de revisión» del tablero del Centro de Costos lleva un botón «Revisar» que abre esta vista: a la
// izquierda los documentos con una celda roja (N° ilegible o IVA que no cuadra), al centro su imagen con zoom y a la
// derecha el valor para llenar a mano. Lee publicado/cc-revision.json y sus imágenes de publicado/cc-revision/ (las
// arma Centro de Costos/Sistema/revision_portal.py en cada vuelta del procesador). «Guardar» deja un mensaje
// correccion-cc en el buzón; el procesador lo aplica con el mismo rastro que /Revision_de_Errores. Detalle:
// docs/revision.md.
const RV_ENVIADOS = 'quempin_portal_revision_enviados';
const RV_ZOOM_MIN = 0.1, RV_ZOOM_MAX = 8;
const RV_LARGO_N = 60;      // el N° de documento cabe en 60 caracteres (esquema correccion-cc: un valor más largo se rechaza)
const rv = { lista: null, generado: '', leyendo: null, sel: '', pagina: 0, imagenes: new Map(),
  vista: { zoom: 1, x: 0, y: 0, giro: 0, ajustado: true }, arrastre: null };

function rvAlMostrar() {
  if (!rc.leyendo && (!rc.dir || !rc.leido || Date.now() - rc.leido > RC_RELEER_SEG * 1000)) rcCargar();   // al terminar llama a rvAlRecorrido
  else if (rc.dir) rvCargar();
  rvPintar();
}
function rvAlRecorrido() {
  if (!$('#vistaRevision').hidden && rc.dir) rvCargar();
}
function rvCargar() {
  if (rv.leyendo) return rv.leyendo;
  const dir = rc.dir;
  if (!dir) return Promise.resolve();
  rv.leyendo = (async () => {
    const sobre = await rcJson(await rcSub(dir, 'publicado'), 'cc-revision.json');
    const lista = sobre && sobre.datos && Array.isArray(sobre.datos.pendientes) ? sobre.datos.pendientes : null;
    if (sobre && texto(sobre.generado) !== rv.generado) rv.imagenes.clear();      // las imágenes pudieron cambiar
    rv.lista = lista;
    rv.generado = sobre ? texto(sobre.generado) : '';
    rvLimpiarEnviados();
  })().catch((e) => { console.error(e); }).then(() => { rv.leyendo = null; rvPintar(); });
  return rv.leyendo;
}

// ---- Lo enviado: queda marcado hasta que el procesador lo aplica y el documento sale de la lista ----
function rvEnviados() {
  try { return JSON.parse(localStorage.getItem(RV_ENVIADOS) || '{}') || {}; } catch (e) { return {}; }
}
function rvGuardarEnviados(o) {
  try { localStorage.setItem(RV_ENVIADOS, JSON.stringify(o)); } catch (e) { /* nada */ }
}
function rvLimpiarEnviados() {
  if (!rv.lista) return;
  const ids = new Set(rv.lista.map((p) => p.id));
  const o = rvEnviados();
  let cambio = false;
  Object.keys(o).forEach((id) => {
    if (!ids.has(id) || Date.now() - (o[id].t || 0) > 3 * 86400000) { delete o[id]; cambio = true; }
  });
  if (cambio) rvGuardarEnviados(o);
}

const rvPesos = (n) => (Number.isFinite(n) ? (n < 0 ? '-$' : '$') + Math.abs(Math.round(n)).toLocaleString('es-CL') : '—');
const rvItem = (id) => (rv.lista || []).find((p) => p.id === id) || null;
const rvQue = (p) => (p.campo === 'iva' ? 'IVA no cuadra' : 'N° de documento');

// ---- Pintar ----
function rvPintar() {
  const cuerpo = $('#rvCuerpo');
  if (!cuerpo) return;
  $('#rvAlDia').textContent = rv.generado ? 'datos del ' + new Date(rv.generado).toLocaleString('es-CL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  cuerpo.replaceChildren();
  if (!rv.lista) {
    const v = crear('div', 'pn-vacio');
    v.append(crear('p', '', rc.dir || rc.leyendo ? (rc.leyendo || rv.leyendo ? 'Leyendo los documentos…'
      : 'Todavía no hay datos: llegan con la vuelta del procesador (cada 5 minutos).')
      : 'Conecta la carpeta del equipo para revisar los documentos.'));
    cuerpo.append(v);
    return;
  }
  if (!rv.lista.length) {
    const v = crear('div', 'pn-vacio rv-vacio');
    v.append(icono('visto', 28), crear('p', '', 'No hay documentos por revisar.'));
    cuerpo.append(v);
    return;
  }
  if (!rvItem(rv.sel)) { rv.sel = rvSiguiente('') || rv.lista[0].id; rv.pagina = 0; rv.vista.ajustado = true; }
  const enviados = rvEnviados();
  // Lista
  const lado = crear('nav', 'rv-lista');
  lado.setAttribute('aria-label', 'Documentos por revisar');
  const ul = crear('ul');
  rv.lista.forEach((p) => {
    const li = crear('li');
    const b = crear('button', 'rv-doc' + (p.id === rv.sel ? ' activo' : '') + (enviados[p.id] ? ' enviado' : ''));
    b.type = 'button'; b.dataset.id = p.id;
    if (p.id === rv.sel) b.setAttribute('aria-current', 'true');
    const cab = crear('span', 'rv-doc-cab');
    cab.append(crear('strong', '', p.nRef), crear('span', 'rv-doc-que', enviados[p.id] ? 'Enviado' : rvQue(p)));
    b.append(cab, crear('span', 'rv-doc-prov', [p.proveedor, p.fecha].filter(Boolean).join(' · ')));
    li.append(b);
    ul.append(li);
  });
  lado.append(ul);
  // Visor y formulario
  const p = rvItem(rv.sel);
  cuerpo.append(lado, rvVisor(p), rvFormulario(p, enviados[p.id]));
  rvMostrarImagen(p);
}

function rvSiguiente(desde) {
  const enviados = rvEnviados();
  const lista = rv.lista || [];
  const i = lista.findIndex((p) => p.id === desde);
  for (let k = 1; k <= lista.length; k++) {
    const p = lista[(i + k + lista.length) % lista.length];
    if (p && !enviados[p.id] && p.id !== desde) return p.id;
  }
  return '';
}

// ---- El visor: rueda o botones = zoom, arrastrar = mover, doble clic = ajustar/100 % ----
function rvVisor(p) {
  const sec = crear('section', 'rv-visor');
  sec.setAttribute('aria-label', 'Imagen del documento');
  const marco = crear('div', 'rv-marco');
  marco.id = 'rvMarco';
  marco.tabIndex = 0;
  marco.setAttribute('aria-label', 'Imagen del documento: rueda o + y − para acercar, arrastrar para mover');
  const img = crear('img', 'rv-img');
  img.id = 'rvImg';
  img.alt = 'Documento ' + p.nRef + (p.proveedor ? ' de ' + p.proveedor : '');
  img.draggable = false;
  marco.append(img, crear('p', 'rv-sin-img', ''));
  const barra = crear('div', 'rv-barra');
  const btn = (accion, etiqueta, contenido) => {
    const b = crear('button', 'rv-btn');
    b.type = 'button'; b.dataset.accion = accion;
    b.setAttribute('aria-label', etiqueta); b.title = etiqueta;
    if (typeof contenido === 'string') b.textContent = contenido; else b.append(contenido);
    return b;
  };
  const pct = crear('span', 'rv-pct');
  pct.id = 'rvPct';
  barra.append(btn('menos', 'Alejar', '−'), pct, btn('mas', 'Acercar', '+'), btn('ajustar', 'Ajustar a la ventana', 'Ajustar'),
    btn('girar', 'Girar 90°', icono('recargar', 16)));
  if ((p.imagenes || []).length > 1) {
    const pags = crear('span', 'rv-pags');
    p.imagenes.forEach((_, i) => {
      const b = btn('pagina', 'Página ' + (i + 1), String(i + 1));
      b.dataset.pagina = String(i);
      b.setAttribute('aria-pressed', String(i === rv.pagina));
      pags.append(b);
    });
    barra.append(pags);
  }
  sec.append(marco, barra);
  return sec;
}

async function rvUrlImagen(nombre) {
  if (!nombre || !rc.dir) return null;
  if (!rv.imagenes.has(nombre)) {
    rv.imagenes.set(nombre, (async () => {
      if (nbPorSharepoint()) return URL.createObjectURL(await gxBajarRuta('publicado/cc-revision/' + nombre));
      const dir = await (await rcSub(rc.dir, 'publicado')).getDirectoryHandle('cc-revision');
      return URL.createObjectURL(await (await dir.getFileHandle(nombre)).getFile());
    })().catch(() => { rv.imagenes.delete(nombre); return null; }));
  }
  return rv.imagenes.get(nombre);
}
async function rvMostrarImagen(p) {
  const img = $('#rvImg'), aviso = $('#rvMarco .rv-sin-img');
  if (!img) return;
  const nombre = (p.imagenes || [])[rv.pagina];
  const url = await rvUrlImagen(nombre);
  if ($('#rvImg') !== img) return;      // se pintó otro mientras tanto
  if (!url) {
    img.hidden = true;
    aviso.textContent = nombre ? (nbEsNube(rc.dir) ? 'En la nube, la imagen se ve con tu cuenta Microsoft 365 (entra con ella) o en un computador con la carpeta conectada.'
      : 'La imagen todavía no llega a este computador (OneDrive la está bajando).')
      : 'No se encontró el archivo del documento' + (p.archivo ? ' (' + p.archivo + ')' : '') + '.';
    return;
  }
  img.hidden = false;
  aviso.textContent = '';
  img.onload = () => { if (rv.vista.ajustado) rvAjustar(); else rvAplicarVista(); };
  if (img.src !== url) img.src = url; else img.onload();
}
function rvAjustar() {
  const marco = $('#rvMarco'), img = $('#rvImg');
  if (!marco || !img || !img.naturalWidth) return;
  const girado = rv.vista.giro % 180 !== 0;
  const w = girado ? img.naturalHeight : img.naturalWidth, h = girado ? img.naturalWidth : img.naturalHeight;
  const z = Math.min(marco.clientWidth / w, marco.clientHeight / h) * 0.98;
  rv.vista.zoom = Math.max(RV_ZOOM_MIN, Math.min(RV_ZOOM_MAX, z));
  rv.vista.x = (marco.clientWidth - img.naturalWidth * rv.vista.zoom) / 2;
  rv.vista.y = (marco.clientHeight - img.naturalHeight * rv.vista.zoom) / 2;
  rv.vista.ajustado = true;
  rvAplicarVista();
}
function rvAplicarVista() {
  const img = $('#rvImg');
  if (!img) return;
  const v = rv.vista;
  const cx = img.naturalWidth / 2, cy = img.naturalHeight / 2;
  img.style.transform = `translate(${v.x}px, ${v.y}px) scale(${v.zoom}) translate(${cx}px, ${cy}px) rotate(${v.giro}deg) translate(${-cx}px, ${-cy}px)`;
  const pct = $('#rvPct');
  if (pct) pct.textContent = Math.round(v.zoom * 100) + ' %';
}
// Acercar o alejar dejando quieto el punto (px, py) del marco
function rvZoom(factor, px, py) {
  const marco = $('#rvMarco');
  if (!marco) return;
  const v = rv.vista;
  if (px === undefined) { px = marco.clientWidth / 2; py = marco.clientHeight / 2; }
  const z = Math.max(RV_ZOOM_MIN, Math.min(RV_ZOOM_MAX, v.zoom * factor));
  v.x = px - (px - v.x) * (z / v.zoom);
  v.y = py - (py - v.y) * (z / v.zoom);
  v.zoom = z;
  v.ajustado = false;
  rvAplicarVista();
}

// ---- El formulario ----
function rvDato(dl, nombre, valor) {
  if (valor === undefined || valor === null || valor === '') return;
  dl.append(crear('dt', '', nombre), crear('dd', '', String(valor)));
}
function rvFormulario(p, enviado) {
  const form = crear('form', 'rv-form');
  form.id = 'rvForm';
  form.noValidate = true;
  const cab = crear('div', 'rv-form-cab');
  const h = crear('h2', '', p.nRef);
  cab.append(h, info(p.campo === 'iva'
    ? 'El IVA registrado no es el 19 % del neto. Puede estar bien: una factura con una parte exenta (peajes, por ejemplo) o un impuesto específico (combustible). Mira los totales del documento: si el IVA registrado es el que dice, usa «Está bien así»; si no, escribe el correcto.'
    : 'No se pudo leer el N° del documento desde la foto. Búscalo en la imagen (folio, N° de boleta o, en un voucher de tarjeta, el N° de operación) y escríbelo. Si el documento no tiene número (peaje, estacionamiento), marca «No tiene N°».',
  'Qué hay que revisar'));
  const dl = crear('dl', 'rv-datos');
  rvDato(dl, 'Proyecto', p.proyecto);
  rvDato(dl, 'Proveedor', p.proveedor);
  rvDato(dl, 'Documento', [p.tipoDocumento, p.fecha].filter(Boolean).join(' · '));
  rvDato(dl, 'Neto', Number.isFinite(p.neto) ? rvPesos(p.neto) : '');
  if (p.campo === 'iva' && Number.isFinite(p.ivaEsperado)) rvDato(dl, '19 % del neto', rvPesos(p.ivaEsperado));
  rvDato(dl, 'Total', Number.isFinite(p.total) ? rvPesos(p.total) : '');
  rvDato(dl, 'Archivo', p.archivo);
  form.append(cab, dl);

  const campo = crear('div', 'rv-campo');
  const lab = crear('label', '', p.campo === 'iva' ? 'IVA correcto (pesos)' : 'N° de documento');
  lab.htmlFor = 'rvValor';
  const inp = crear('input', 'rv-input');
  inp.id = 'rvValor';
  inp.autocomplete = 'off';
  if (p.campo === 'iva') { inp.inputMode = 'numeric'; inp.dataset.num = 'entero'; inp.value = Number.isFinite(p.iva) ? String(Math.round(p.iva)) : ''; }
  else inp.maxLength = RV_LARGO_N;
  const actual = crear('p', 'rv-actual');
  actual.append('Registrado: ', crear('span', '', p.campo === 'iva' ? rvPesos(Number(p.valor)) : p.valor || '—'));
  campo.append(lab, inp, actual);
  form.append(campo);
  if (p.campo === 'n-documento') {
    const sn = crear('label', 'rv-check');
    const cb = crear('input');
    cb.type = 'checkbox'; cb.id = 'rvSinNumero';
    sn.append(cb, ' No tiene N° (peaje, estacionamiento)');
    form.append(sn);
  }
  const nota = crear('label', 'rv-nota-lab', 'Nota (opcional)');
  nota.htmlFor = 'rvNota';
  const ta = crear('textarea', 'rv-nota');
  ta.id = 'rvNota'; ta.rows = 2; ta.maxLength = 300;
  form.append(nota, ta);

  const acc = crear('div', 'rv-acc');
  const guardar = crear('button', 'cx-boton', 'Guardar');
  guardar.type = 'submit'; guardar.id = 'rvGuardar';
  acc.append(guardar);
  if (p.campo === 'iva') {
    const bien = crear('button', 'cx-enlace', 'Está bien así');
    bien.type = 'button'; bien.id = 'rvBien';
    acc.append(bien);
  }
  const saltar = crear('button', 'cx-enlace', 'Saltar');
  saltar.type = 'button'; saltar.id = 'rvSaltar';
  acc.append(saltar);
  form.append(acc);
  if (enviado) {
    const e = crear('p', 'rv-enviado');
    e.append(icono('reloj', 16), ` Enviado${enviado.u ? ' por ' + enviado.u : ''}: «${enviado.v}». El Centro de Costos lo aplica en unos minutos.`);
    form.append(e);
  }
  if (!rcEscribe()) {
    form.querySelectorAll('input, textarea, button[type="submit"], #rvBien').forEach((x) => { x.disabled = true; });
  }
  return form;
}

async function rvEnviar(valor, sinNumero) {
  if (mvNoSe() || !rcEscribe()) return;
  const p = rvItem(rv.sel);
  if (!p) return;
  const nota = texto($('#rvNota') && $('#rvNota').value);
  if (!sinNumero) {
    valor = texto(valor);
    if (p.campo === 'iva') {
      const n = valor.replace(/[.,$\s]/g, '');      // un IVA en pesos no lleva decimales
      if (!/^\d{1,12}$/.test(n)) { avisar('Escribe el IVA como un monto entero en pesos.'); $('#rvValor').focus(); return; }
      valor = n;
    } else if (!valor) { avisar('Escribe el N° del documento o marca «No tiene N°».'); $('#rvValor').focus(); return; }
    else if (/^s\/n/i.test(valor)) { avisar('Ese N° sigue siendo «S/N»: escribe el número o marca «No tiene N°».'); return; }
    else if (valor.length > RV_LARGO_N) { avisar('El N° del documento tiene más de ' + RV_LARGO_N + ' caracteres: escribe solo el número.'); $('#rvValor').focus(); return; }
  }
  const enviado = scAhora();
  const id = scId();
  const msg = {
    esquema: 'quempin.intercambio/1', id, tipo: 'correccion-cc', destino: 'centro-costos',
    origen: { herramienta: 'portal', enviado, usuario: estado.usuario },
    nRef: p.nRef, campo: p.campo, valorAnterior: String(p.valor || '').slice(0, 200)
  };
  if (sinNumero) msg.sinNumero = true; else msg.valor = valor;
  if (nota) msg.nota = nota.slice(0, 300);
  const boton = $('#rvGuardar');
  if (boton) boton.disabled = true;
  try {
    const buzon = await rc.dir.getDirectoryHandle('buzon', { create: true });
    const h = await buzon.getFileHandle(enviado.slice(0, 19).replace(/[-:]/g, '').replace('T', '-') + '_portal_correccion-cc_' + id + '.json', { create: true });
    const w = await h.createWritable();
    await w.write(JSON.stringify(msg, null, 1));
    await w.close();
  } catch (err) {
    console.error(err);
    avisar('No se pudo guardar: revisa que OneDrive esté funcionando y la carpeta del equipo conectada.');
    if (boton) boton.disabled = false;
    return;
  }
  const o = rvEnviados();
  o[p.id] = { v: sinNumero ? 'No tiene N°' : (p.campo === 'iva' ? rvPesos(Number(valor)) : valor), u: estado.usuario || '', t: Date.now() };
  rvGuardarEnviados(o);
  avisar(p.nRef + ': enviado. El Centro de Costos lo aplica en unos minutos.');
  const sig = rvSiguiente(p.id);
  if (sig) { rv.sel = sig; rv.pagina = 0; rv.vista.giro = 0; rv.vista.ajustado = true; }
  rvPintar();
}

// ---- Eventos (uno por vista, delegados) ----
function rvEnganchar() {
  const vista = $('#vistaRevision');
  if (!vista || vista.dataset.rv) return;
  vista.dataset.rv = '1';
  vista.addEventListener('click', (e) => {
    const doc = e.target.closest('.rv-doc');
    if (doc) {
      if (doc.dataset.id !== rv.sel) { rv.sel = doc.dataset.id; rv.pagina = 0; rv.vista.giro = 0; rv.vista.ajustado = true; rvPintar(); }
      return;
    }
    const b = e.target.closest('.rv-btn');
    if (b) {
      const a = b.dataset.accion;
      if (a === 'mas') rvZoom(1.25);
      else if (a === 'menos') rvZoom(0.8);
      else if (a === 'ajustar') rvAjustar();
      else if (a === 'girar') { rv.vista.giro = (rv.vista.giro + 90) % 360; rvAjustar(); }
      else if (a === 'pagina') { rv.pagina = Number(b.dataset.pagina) || 0; rv.vista.ajustado = true; rvPintar(); }
      return;
    }
    if (e.target.closest('#rvSaltar')) {
      const sig = rvSiguiente(rv.sel);
      if (sig) { rv.sel = sig; rv.pagina = 0; rv.vista.giro = 0; rv.vista.ajustado = true; rvPintar(); }
      return;
    }
    if (e.target.closest('#rvBien')) { const p = rvItem(rv.sel); if (p) rvEnviar(String(Math.round(Number(p.valor) || 0)), false); }
  });
  vista.addEventListener('change', (e) => {
    if (e.target.id === 'rvSinNumero') {
      const inp = $('#rvValor');
      inp.disabled = e.target.checked;
      if (e.target.checked) inp.value = '';
    }
  });
  vista.addEventListener('submit', (e) => {
    if (e.target.id !== 'rvForm') return;
    e.preventDefault();
    const sn = $('#rvSinNumero');
    rvEnviar($('#rvValor').value, !!(sn && sn.checked));
  });
  vista.addEventListener('wheel', (e) => {
    const marco = e.target.closest('#rvMarco');
    if (!marco) return;
    e.preventDefault();
    const r = marco.getBoundingClientRect();
    rvZoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  vista.addEventListener('dblclick', (e) => {
    const marco = e.target.closest('#rvMarco');
    if (!marco) return;
    const r = marco.getBoundingClientRect();
    if (rv.vista.ajustado) rvZoom(1 / rv.vista.zoom, e.clientX - r.left, e.clientY - r.top);
    else rvAjustar();
  });
  vista.addEventListener('pointerdown', (e) => {
    const marco = e.target.closest('#rvMarco');
    if (!marco || e.button !== 0) return;
    rv.arrastre = { id: e.pointerId, x: e.clientX, y: e.clientY, vx: rv.vista.x, vy: rv.vista.y };
    marco.setPointerCapture(e.pointerId);
    marco.classList.add('arrastrando');
  });
  vista.addEventListener('pointermove', (e) => {
    const a = rv.arrastre;
    if (!a || a.id !== e.pointerId) return;
    rv.vista.x = a.vx + e.clientX - a.x;
    rv.vista.y = a.vy + e.clientY - a.y;
    rv.vista.ajustado = false;
    rvAplicarVista();
  });
  const soltar = (e) => {
    if (!rv.arrastre || rv.arrastre.id !== e.pointerId) return;
    rv.arrastre = null;
    const marco = $('#rvMarco');
    if (marco) marco.classList.remove('arrastrando');
  };
  vista.addEventListener('pointerup', soltar);
  vista.addEventListener('pointercancel', soltar);
  vista.addEventListener('keydown', (e) => {
    if (!e.target.closest('#rvMarco')) return;
    const paso = 60;
    const mov = { ArrowLeft: [paso, 0], ArrowRight: [-paso, 0], ArrowUp: [0, paso], ArrowDown: [0, -paso] }[e.key];
    if (e.key === '+' || e.key === '=') rvZoom(1.25);
    else if (e.key === '-') rvZoom(0.8);
    else if (e.key === '0') rvAjustar();
    else if (mov) { rv.vista.x += mov[0]; rv.vista.y += mov[1]; rv.vista.ajustado = false; rvAplicarVista(); }
    else return;
    e.preventDefault();
  });
  window.addEventListener('resize', () => { if (!vista.hidden && rv.vista.ajustado) rvAjustar(); });
}
rvEnganchar();
