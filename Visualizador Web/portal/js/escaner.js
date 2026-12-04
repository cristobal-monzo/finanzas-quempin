/* Portal QUEMPIN — Escáner de documentos en la página (ez*). 2026-12-04, pedido del usuario: subir las rendiciones desde
   el celular abriendo la cámara «o idealmente el escáner de documentos del teléfono». Una página web no puede abrir el
   escáner propio del iPhone o de Android, así que el Portal hace lo mismo con la foto: busca los bordes del papel, lo
   recorta, lo endereza y lo deja blanco y negro con buen contraste («Documento») o en «Color». Las esquinas se mueven
   a mano si se equivocó. Todo en el navegador, sin librerías.
   Lo usa js/rendiciones.js: «Sacar foto» (la cámara) y «Recortar» en la ventana de un documento.
   window.QEscaner deja probar la parte que solo calcula (tests/portal/test_portal_escaner.py). */
'use strict';

const EZ_MAX_FUENTE = 3000;     // la foto se achica a esto (lado largo) antes de todo: un celular saca 12 MP o más
const EZ_MAX_SALIDA = 2200;     // el documento enderezado, lado largo
const EZ_LADO_BUSCAR = 360;     // para buscar los bordes basta una copia chica
const ez = { fuente: null, esquinas: null, modo: 'doc', fin: null, otra: null, arrastre: -1 };

// ---- Lo que solo calcula -----------------------------------------------------------------------------------------
// Umbral de Otsu de un histograma de 256 tonos
function ezOtsu(hist, total) {
  let suma = 0;
  for (let i = 0; i < 256; i++) suma += i * hist[i];
  let sB = 0, wB = 0, mejor = 0, umbral = 127;
  for (let t = 0; t < 256; t++) {
    wB += hist[t];
    if (!wB) continue;
    const wF = total - wB;
    if (!wF) break;
    sB += t * hist[t];
    const mB = sB / wB, mF = (suma - sB) / wF;
    const v = wB * wF * (mB - mF) * (mB - mF);
    if (v > mejor) { mejor = v; umbral = t; }
  }
  return umbral;
}
const ezArea = (q) => Math.abs(q.reduce((s, p, i) => { const r = q[(i + 1) % q.length]; return s + p[0] * r[1] - r[0] * p[1]; }, 0)) / 2;
const EZ_TODO = () => [[0, 0], [1, 0], [1, 1], [0, 1]];
/* Las cuatro esquinas del papel en una imagen en gris (Uint8 de w×h), como fracciones del ancho y el alto, en orden
   arriba-izquierda, arriba-derecha, abajo-derecha, abajo-izquierda. El papel es la mancha clara más grande; sus
   esquinas, los puntos más extremos en diagonal. Si no parece un papel, la foto completa ({todo: true}). */
function ezBuscarEsquinas(gris, w, h) {
  const n = w * h;
  const hist = new Uint32Array(256);
  for (let i = 0; i < n; i++) hist[gris[i]]++;
  const umbral = ezOtsu(hist, n);
  const marca = new Int32Array(n);          // 0 = sin ver; -1 = oscuro; k = mancha k
  for (let i = 0; i < n; i++) if (gris[i] <= umbral) marca[i] = -1;
  const pila = new Int32Array(n);
  let mejor = 0, mejorTam = 0, k = 0;
  for (let i = 0; i < n; i++) {
    if (marca[i]) continue;
    k += 1;
    let tope = 0, tam = 0;
    pila[tope++] = i;
    marca[i] = k;
    while (tope) {
      const p = pila[--tope];
      tam += 1;
      const x = p % w;
      if (x > 0 && !marca[p - 1]) { marca[p - 1] = k; pila[tope++] = p - 1; }
      if (x < w - 1 && !marca[p + 1]) { marca[p + 1] = k; pila[tope++] = p + 1; }
      if (p >= w && !marca[p - w]) { marca[p - w] = k; pila[tope++] = p - w; }
      if (p < n - w && !marca[p + w]) { marca[p + w] = k; pila[tope++] = p + w; }
    }
    if (tam > mejorTam) { mejorTam = tam; mejor = k; }
  }
  if (mejorTam < n * 0.08) return { esquinas: EZ_TODO(), todo: true };
  let tl = null, tr = null, br = null, bl = null;
  let vTl = Infinity, vTr = -Infinity, vBr = -Infinity, vBl = Infinity;
  for (let i = 0; i < n; i++) {
    if (marca[i] !== mejor) continue;
    const x = i % w, y = (i - x) / w;
    if (x + y < vTl) { vTl = x + y; tl = [x, y]; }
    if (x + y > vBr) { vBr = x + y; br = [x, y]; }
    if (x - y > vTr) { vTr = x - y; tr = [x, y]; }
    if (x - y < vBl) { vBl = x - y; bl = [x, y]; }
  }
  const q = [tl, tr, br, bl].map(([x, y]) => [(x + 0.5) / w, (y + 0.5) / h]);
  const area = ezArea(q) * n;
  // Una mancha que no llena su cuadrilátero no es un papel (la mesa, una sombra): mejor la foto completa
  if (area < n * 0.08 || mejorTam / area < 0.72) return { esquinas: EZ_TODO(), todo: true };
  // Un poco hacia afuera: es más fácil mirar el borde que cortarle una letra
  const cx = q.reduce((s, p) => s + p[0], 0) / 4, cy = q.reduce((s, p) => s + p[1], 0) / 4;
  return { esquinas: q.map(([x, y]) => [Math.min(1, Math.max(0, x + (x - cx) * 0.01)), Math.min(1, Math.max(0, y + (y - cy) * 0.01))]), todo: false };
}
/* Del cuadrado unidad al cuadrilátero q (en píxeles): la proyección de Heckbert. Devuelve (u, v) => [x, y]. */
function ezProyeccion(q) {
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = q;
  const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3;
  const dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3;
  let a, b, c, d, e, f, g = 0, h = 0;
  const det = dx1 * dy2 - dx2 * dy1;
  if (Math.abs(dx3) < 1e-9 && Math.abs(dy3) < 1e-9 || Math.abs(det) < 1e-9) {
    a = x1 - x0; b = x3 - x0; c = x0; d = y1 - y0; e = y3 - y0; f = y0;
  } else {
    g = (dx3 * dy2 - dx2 * dy3) / det;
    h = (dx1 * dy3 - dx3 * dy1) / det;
    a = x1 - x0 + g * x1; b = x3 - x0 + h * x3; c = x0;
    d = y1 - y0 + g * y1; e = y3 - y0 + h * y3; f = y0;
  }
  return (u, v) => { const z = g * u + h * v + 1; return [(a * u + b * v + c) / z, (d * u + e * v + f) / z]; };
}
const ezDist = (p, r) => Math.hypot(p[0] - r[0], p[1] - r[1]);
/* Endereza: de los píxeles RGBA de la foto (w×h) y las esquinas (fracciones) a {w, h, datos RGBA} del documento. */
function ezEnderezar(px, w, h, esquinas, max) {
  const q = esquinas.map(([x, y]) => [x * (w - 1), y * (h - 1)]);
  let W = Math.max(ezDist(q[0], q[1]), ezDist(q[3], q[2]));
  let H = Math.max(ezDist(q[0], q[3]), ezDist(q[1], q[2]));
  const k = Math.min(1, (max || EZ_MAX_SALIDA) / Math.max(W, H, 1));
  W = Math.max(1, Math.round(W * k) + 1);      // + 1: de un píxel al otro hay w − 1 de distancia
  H = Math.max(1, Math.round(H * k) + 1);
  const proy = ezProyeccion(q);
  const out = new Uint8ClampedArray(W * H * 4);
  for (let j = 0; j < H; j++) {
    const v = H > 1 ? j / (H - 1) : 0;
    for (let i = 0; i < W; i++) {
      const [sx, sy] = proy(W > 1 ? i / (W - 1) : 0, v);
      const x0 = Math.max(0, Math.min(w - 1, Math.floor(sx))), y0 = Math.max(0, Math.min(h - 1, Math.floor(sy)));
      const x1 = Math.min(w - 1, x0 + 1), y1 = Math.min(h - 1, y0 + 1);
      const fx = Math.max(0, Math.min(1, sx - x0)), fy = Math.max(0, Math.min(1, sy - y0));
      const a = (y0 * w + x0) * 4, b = (y0 * w + x1) * 4, c = (y1 * w + x0) * 4, d = (y1 * w + x1) * 4;
      const o = (j * W + i) * 4;
      for (let ch = 0; ch < 3; ch++) {
        out[o + ch] = (px[a + ch] * (1 - fx) + px[b + ch] * fx) * (1 - fy) + (px[c + ch] * (1 - fx) + px[d + ch] * fx) * fy;
      }
      out[o + 3] = 255;
    }
  }
  return { w: W, h: H, datos: out };
}
/* «Documento»: gris con el fondo del papel parejo (se divide por una estimación del blanco de cada zona, así una sombra
   no queda gris) y buen contraste, como un escáner. Cambia los datos RGBA en el lugar. */
function ezDocumento(datos, W, H) {
  const n = W * H;
  const g = new Float32Array(n);
  for (let i = 0; i < n; i++) g[i] = (datos[i * 4] * 299 + datos[i * 4 + 1] * 587 + datos[i * 4 + 2] * 114) / 1000;
  const B = Math.max(8, Math.ceil(Math.max(W, H) / 28));
  const gw = Math.ceil(W / B), gh = Math.ceil(H / B);
  const fondo = new Float32Array(gw * gh);
  const caja = new Float32Array(B * B);
  for (let by = 0; by < gh; by++) {
    for (let bx = 0; bx < gw; bx++) {
      let m = 0;
      for (let y = by * B; y < Math.min(H, by * B + B); y++) for (let x = bx * B; x < Math.min(W, bx * B + B); x++) caja[m++] = g[y * W + x];
      // El blanco de la zona: el tono del 90 % (el máximo se lo lleva un brillo)
      const zona = caja.subarray(0, m).slice().sort();
      fondo[by * gw + bx] = Math.max(60, zona[Math.floor(m * 0.9)] || 255);
    }
  }
  for (let y = 0; y < H; y++) {
    const fy = Math.max(0, Math.min(gh - 1, y / B - 0.5));
    const y0 = Math.floor(fy), y1 = Math.min(gh - 1, y0 + 1), ty = fy - y0;
    for (let x = 0; x < W; x++) {
      const fx = Math.max(0, Math.min(gw - 1, x / B - 0.5));
      const x0 = Math.floor(fx), x1 = Math.min(gw - 1, x0 + 1), tx = fx - x0;
      const bg = (fondo[y0 * gw + x0] * (1 - tx) + fondo[y0 * gw + x1] * tx) * (1 - ty) + (fondo[y1 * gw + x0] * (1 - tx) + fondo[y1 * gw + x1] * tx) * ty;
      let v = g[y * W + x] / bg * 255;
      v = (v - 70) * 255 / 165;                     // lo de 70 o menos queda negro, lo de 235 o más, blanco
      const o = (y * W + x) * 4;
      datos[o] = datos[o + 1] = datos[o + 2] = v;
    }
  }
}
window.QEscaner = { buscarEsquinas: ezBuscarEsquinas, enderezar: ezEnderezar, documento: ezDocumento, proyeccion: ezProyeccion };

// ---- La foto ---------------------------------------------------------------------------------------------------------
async function ezAbrirFoto(archivo) {
  let img = null;
  if (window.createImageBitmap) {
    try { img = await createImageBitmap(archivo, { imageOrientation: 'from-image' }); } catch (e) { img = null; }
  }
  if (!img) {
    const url = URL.createObjectURL(archivo);
    try { img = new Image(); img.src = url; await img.decode(); } finally { setTimeout(() => URL.revokeObjectURL(url), 2000); }
  }
  const w0 = img.naturalWidth || img.width, h0 = img.naturalHeight || img.height;
  const k = Math.min(1, EZ_MAX_FUENTE / Math.max(w0, h0));
  const c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(w0 * k));
  c.height = Math.max(1, Math.round(h0 * k));
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
  return c;
}
function ezGirarLienzo(c) {
  const r = document.createElement('canvas');
  r.width = c.height;
  r.height = c.width;
  const x = r.getContext('2d');
  x.translate(r.width, 0);
  x.rotate(Math.PI / 2);
  x.drawImage(c, 0, 0);
  return r;
}
function ezBuscarEn(c) {
  const k = Math.min(1, EZ_LADO_BUSCAR / Math.max(c.width, c.height));
  const w = Math.max(1, Math.round(c.width * k)), h = Math.max(1, Math.round(c.height * k));
  const p = document.createElement('canvas');
  p.width = w;
  p.height = h;
  const x = p.getContext('2d', { willReadFrequently: true });
  x.filter = 'blur(1px)';
  x.drawImage(c, 0, 0, w, h);
  const d = x.getImageData(0, 0, w, h).data;
  const gris = new Uint8Array(w * h);
  for (let i = 0; i < w * h; i++) gris[i] = (d[i * 4] * 299 + d[i * 4 + 1] * 587 + d[i * 4 + 2] * 114) / 1000;
  return ezBuscarEsquinas(gris, w, h);
}

// ---- La ventana ------------------------------------------------------------------------------------------------------
function ezPintar() {
  const foto = $('#ezFoto');
  const marco = $('#ezMarco');
  const pts = ez.esquinas.map(([x, y]) => (x * 100).toFixed(2) + ',' + (y * 100).toFixed(2)).join(' ');
  marco.querySelector('polygon').setAttribute('points', pts);
  document.querySelectorAll('#ezLienzo .ez-esquina').forEach((b, i) => {
    b.style.left = (ez.esquinas[i][0] * 100) + '%';
    b.style.top = (ez.esquinas[i][1] * 100) + '%';
  });
  foto.classList.toggle('ez-doc', ez.modo === 'doc');
  document.querySelectorAll('#ezModo button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.modo === ez.modo)));
}
function ezMostrarFuente() {
  const vista = document.createElement('canvas');
  const k = Math.min(1, 1200 / Math.max(ez.fuente.width, ez.fuente.height));
  vista.width = Math.round(ez.fuente.width * k);
  vista.height = Math.round(ez.fuente.height * k);
  vista.getContext('2d').drawImage(ez.fuente, 0, 0, vista.width, vista.height);
  $('#ezFoto').src = vista.toDataURL('image/jpeg', 0.8);
  const r = ezBuscarEn(ez.fuente);
  ez.esquinas = r.esquinas;
  $('#ezAyuda').textContent = r.todo
    ? 'No se encontraron los bordes del papel: mueve las esquinas naranjas hasta ellos, o usa la foto completa.'
    : 'Revisa que las esquinas naranjas estén en las del papel; si no, muévelas.';
  ezPintar();
}
/* Abre la ventana con la foto. op.otra: función que vuelve a abrir la cámara («Usar y sacar otra»). Promesa con un File
   JPG del documento enderezado, o null si se cerró sin usarla. */
async function ezEscanear(archivo, op) {
  if (ez.fin) ez.fin(null);
  const dlg = $('#dlgEscaner');
  ez.otra = op && typeof op.otra === 'function' ? op.otra : null;
  $('#ezOtra').hidden = !ez.otra;
  $('#ezAyuda').textContent = 'Abriendo la foto…';
  $('#ezFoto').removeAttribute('src');
  dlg.returnValue = '';
  if (!dlg.open) dlg.showModal();
  try { ez.fuente = await ezAbrirFoto(archivo); } catch (e) {
    console.error(e);
    dlg.close();
    avisar('Este navegador no abre esta foto. Súbela con «elígelos».');
    return null;
  }
  ezMostrarFuente();
  return new Promise((listo) => { ez.fin = listo; });
}
async function ezResultado() {
  const c = ez.fuente;
  const x = c.getContext('2d', { willReadFrequently: true });
  const px = x.getImageData(0, 0, c.width, c.height).data;
  const r = ezEnderezar(px, c.width, c.height, ez.esquinas);
  if (ez.modo === 'doc') ezDocumento(r.datos, r.w, r.h);
  const s = document.createElement('canvas');
  s.width = r.w;
  s.height = r.h;
  s.getContext('2d').putImageData(new ImageData(r.datos, r.w, r.h), 0, 0);
  const blob = await new Promise((ok) => s.toBlob(ok, 'image/jpeg', 0.88));
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  const nombre = 'Escaneo ' + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds()) + '.jpg';
  return new File([blob], nombre, { type: 'image/jpeg', lastModified: Date.now() });
}
function ezTerminar(usar) {
  const fin = ez.fin;
  ez.fin = null;
  if (!fin) return;
  const fuente = ez.fuente;
  // Con «Usar y sacar otra», la foto siguiente puede llegar antes de terminar esta: solo se suelta la propia
  const soltar = () => { if (ez.fuente === fuente) ez.fuente = null; };
  if (!usar) { soltar(); fin(null); return; }
  ezResultado().then((f) => { soltar(); fin(f); }, (e) => { console.error(e); avisar('No se pudo recortar la foto.'); soltar(); fin(null); });
}
// Mover una esquina con el dedo o el mouse (y con las flechas del teclado)
function ezMover(i, ev) {
  const r = $('#ezFoto').getBoundingClientRect();
  if (!r.width || !r.height) return;
  ez.esquinas[i] = [Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height))];
  ezPintar();
}
function ezEnganchar() {
  const nombres = ['arriba a la izquierda', 'arriba a la derecha', 'abajo a la derecha', 'abajo a la izquierda'];
  const lienzo = $('#ezLienzo');
  nombres.forEach((nom, i) => {
    const b = crear('button', 'ez-esquina');
    b.type = 'button';
    b.setAttribute('aria-label', 'Esquina ' + nom + ' (muévela con las flechas)');
    b.addEventListener('pointerdown', (ev) => { ev.preventDefault(); ez.arrastre = i; b.setPointerCapture(ev.pointerId); });
    b.addEventListener('pointermove', (ev) => { if (ez.arrastre === i) ezMover(i, ev); });
    b.addEventListener('pointerup', () => { ez.arrastre = -1; });
    b.addEventListener('pointercancel', () => { ez.arrastre = -1; });
    b.addEventListener('keydown', (ev) => {
      const paso = ev.shiftKey ? 0.05 : 0.01;
      const m = { ArrowLeft: [-paso, 0], ArrowRight: [paso, 0], ArrowUp: [0, -paso], ArrowDown: [0, paso] }[ev.key];
      if (!m) return;
      ev.preventDefault();
      const [x, y] = ez.esquinas[i];
      ez.esquinas[i] = [Math.min(1, Math.max(0, x + m[0])), Math.min(1, Math.max(0, y + m[1]))];
      ezPintar();
    });
    lienzo.append(b);
  });
  document.querySelectorAll('#ezModo button').forEach((b) => b.addEventListener('click', () => { ez.modo = b.dataset.modo; ezPintar(); }));
  $('#ezGirar').addEventListener('click', () => { if (ez.fuente) { ez.fuente = ezGirarLienzo(ez.fuente); ezMostrarFuente(); } });
  $('#ezTodo').addEventListener('click', () => { if (ez.esquinas) { ez.esquinas = EZ_TODO(); ezPintar(); } });
  // «Usar y sacar otra»: la cámara se abre en el mismo toque (el navegador solo la abre si viene de uno)
  $('#ezOtra').addEventListener('click', () => {
    const otra = ez.otra;
    $('#dlgEscaner').close('usar');
    if (otra) otra();
  });
  $('#dlgEscaner').addEventListener('close', () => ezTerminar($('#dlgEscaner').returnValue === 'usar'));
}
