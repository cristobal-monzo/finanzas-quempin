// Portal QUEMPIN en Cloudflare (migración en paralelo, etapa 2).
// Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md
//
// Cerrado por defecto: cada pedido debe traer el JWT de Cloudflare Access
// (cabecera Cf-Access-Jwt-Assertion) firmado por el equipo TEAM_DOMAIN y con la
// audiencia POLICY_AUD. Sin esas variables, o con un JWT que no valida, responde 403
// y no muestra nada. Así el Worker no queda abierto aunque Access se apague.
//
// Rutas (etapa 1):
//   GET /        → 302 al Portal (/finanzas-quempin/portal/)
//   GET /salud   {"etapa": 2, "correo": ...}
//   /api/datos/* los datos de la carpeta de Intercambio desde D1 (etapa 2, ver api())
//   GET /<ruta>  la misma ruta de GitHub Pages (ORIGEN), tal cual: el Portal, los
//                tableros, el Formulador y la Calculadora quedan en un solo origen,
//                como hoy en cristobal-monzo.github.io. A GitHub no le llegan las
//                cookies ni el JWT de Access; las redirecciones de GitHub vuelven aquí.

const ETAPA = 2;
const ORIGEN = 'https://cristobal-monzo.github.io';
const PORTAL = '/finanzas-quempin/portal/';
// Lo único que se reenvía a GitHub del pedido del navegador.
const CABECERAS_IDA = ['accept', 'accept-language', 'if-none-match', 'if-modified-since', 'range', 'user-agent'];
// Lo que no vuelve de GitHub al navegador.
const CABECERAS_FUERA = ['set-cookie', 'strict-transport-security', 'access-control-allow-origin', 'x-github-request-id',
  'x-fastly-request-id', 'x-served-by', 'x-cache', 'x-cache-hits', 'x-timer', 'via', 'x-proxy-cache', 'age'];
const CERTS_TTL_MS = 10 * 60 * 1000;
let certsCache = null; // { equipo, hasta, llaves: Map<kid, CryptoKey> }

function b64urlBytes(s) {
  const b64 = s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4);
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function b64urlJson(s) {
  return JSON.parse(new TextDecoder().decode(b64urlBytes(s)));
}

function equipoNormalizado(team) {
  // Acepta «quempin», «quempin.cloudflareaccess.com» o «https://quempin.cloudflareaccess.com/».
  const t = String(team || '').trim().replace(/^https?:\/\//, '').replace(/\/+$/, '');
  if (!t) return '';
  return t.includes('.') ? t : `${t}.cloudflareaccess.com`;
}

async function llavesDelEquipo(equipo) {
  const ahora = Date.now();
  if (certsCache && certsCache.equipo === equipo && certsCache.hasta > ahora) return certsCache.llaves;
  const r = await fetch(`https://${equipo}/cdn-cgi/access/certs`);
  if (!r.ok) throw new Error(`certs ${r.status}`);
  const { keys = [] } = await r.json();
  const llaves = new Map();
  for (const jwk of keys) {
    if (jwk.kty !== 'RSA' || !jwk.kid) continue;
    llaves.set(jwk.kid, await crypto.subtle.importKey(
      'jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']));
  }
  certsCache = { equipo, hasta: ahora + CERTS_TTL_MS, llaves };
  return llaves;
}

// Devuelve el payload del JWT si es válido; si no, null.
export async function validarAccess(request, env, ahoraSeg = Math.floor(Date.now() / 1000)) {
  const equipo = equipoNormalizado(env.TEAM_DOMAIN);
  const aud = String(env.POLICY_AUD || '').trim();
  if (!equipo || !aud) return null;
  const jwt = request.headers.get('Cf-Access-Jwt-Assertion');
  if (!jwt) return null;
  const partes = jwt.split('.');
  if (partes.length !== 3) return null;
  let cab, carga;
  try {
    cab = b64urlJson(partes[0]);
    carga = b64urlJson(partes[1]);
  } catch {
    return null;
  }
  if (cab.alg !== 'RS256' || !cab.kid) return null;
  const llaves = await llavesDelEquipo(equipo);
  const llave = llaves.get(cab.kid);
  if (!llave) return null;
  const ok = await crypto.subtle.verify(
    'RSASSA-PKCS1-v1_5', llave, b64urlBytes(partes[2]),
    new TextEncoder().encode(`${partes[0]}.${partes[1]}`));
  if (!ok) return null;
  const auds = Array.isArray(carga.aud) ? carga.aud : [carga.aud];
  if (!auds.includes(aud)) return null;
  if (carga.iss !== `https://${equipo}`) return null;
  if (typeof carga.exp !== 'number' || carga.exp < ahoraSeg) return null;
  if (typeof carga.nbf === 'number' && carga.nbf > ahoraSeg + 60) return null;
  return carga;
}

const CABECERAS = {
  'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'same-origin',
};

function cerrado() {
  return new Response('Acceso cerrado.', {
    status: 403, headers: { ...CABECERAS, 'Content-Type': 'text/plain; charset=utf-8' },
  });
}

// Una redirección de GitHub (p. ej. /portal → /portal/) apunta a github.io: se vuelve
// relativa para que el navegador siga en este sitio. Lo de otro sitio queda igual.
export function ubicacionLocal(location) {
  if (!location) return location;
  try {
    const u = new URL(location, ORIGEN);
    if (u.origin === ORIGEN) return u.pathname + u.search + u.hash;
  } catch {
    /* se deja tal cual */
  }
  return location;
}

async function desdeGitHub(request, url) {
  const ida = new Headers();
  for (const nombre of CABECERAS_IDA) {
    const v = request.headers.get(nombre);
    if (v) ida.set(nombre, v);
  }
  const r = await fetch(ORIGEN + url.pathname + url.search, {
    method: request.method, headers: ida, redirect: 'manual',
  });
  const vuelta = new Headers(r.headers);
  for (const nombre of CABECERAS_FUERA) vuelta.delete(nombre);
  for (const [k, v] of Object.entries(CABECERAS)) if (k !== 'Cache-Control') vuelta.set(k, v);
  // Detrás de Access: que ningún caché compartido lo guarde.
  vuelta.set('Cache-Control', 'private, no-cache');
  if (vuelta.has('location')) vuelta.set('location', ubicacionLocal(vuelta.get('location')));
  return new Response(request.method === 'HEAD' ? null : r.body, {
    status: r.status, statusText: r.statusText, headers: vuelta,
  });
}

// ---- Etapa 2: los datos de la carpeta de Intercambio, desde D1 (los sube el PC por portal-quempin-sync) ----
// GET  /api/datos/indice    {"revisado": "...", "archivos": {ruta: {"sha", "m"}}}: el Portal ve qué cambió
// POST /api/datos/archivos  {"rutas": [...]} (hasta MAX_LOTE) → {ruta: {"sha", "m", "d"}}
// El JSON de cada archivo ya viene como texto desde D1 y se pega tal cual en la respuesta: el Worker no lo
// interpreta (el plan gratis da 10 ms de CPU por pedido y hay archivos de 650 KB).
const MAX_LOTE = 40;

const jsonApi = (texto, status = 200) => new Response(texto, {
  status, headers: { ...CABECERAS, 'Content-Type': 'application/json; charset=utf-8' },
});

async function api(request, url, env) {
  if (!env.DB) return jsonApi('{"error":"sin base de datos"}', 503);
  if (url.pathname === '/api/datos/indice' && request.method === 'GET') {
    const { results } = await env.DB.prepare('SELECT ruta, sha, m FROM archivos').all();
    const meta = await env.DB.prepare("SELECT valor FROM meta WHERE clave = 'revisado'").first();
    const archivos = {};
    for (const r of results) archivos[r.ruta] = { sha: r.sha, m: r.m };
    return jsonApi(JSON.stringify({ revisado: meta ? meta.valor : null, archivos }));
  }
  if (url.pathname === '/api/datos/archivos' && request.method === 'POST') {
    let rutas;
    try {
      rutas = (await request.json()).rutas;
    } catch {
      rutas = null;
    }
    if (!Array.isArray(rutas) || rutas.length > MAX_LOTE || !rutas.every((r) => typeof r === 'string' && r.length <= 260)) {
      return jsonApi('{"error":"pedido inválido"}', 400);
    }
    if (!rutas.length) return jsonApi('{}');
    const marcas = rutas.map((_, i) => '?' + (i + 1)).join(',');
    const { results } = await env.DB.prepare(`SELECT ruta, sha, m, d FROM archivos WHERE ruta IN (${marcas})`)
      .bind(...rutas).all();
    const partes = results.map((r) => `${JSON.stringify(r.ruta)}:{"sha":${JSON.stringify(r.sha)},"m":${Number(r.m) || 0},"d":${r.d}}`);
    return jsonApi('{' + partes.join(',') + '}');
  }
  return jsonApi('{"error":"no existe"}', 404);
}

export default {
  async fetch(request, env) {
    let carga = null;
    try {
      carga = await validarAccess(request, env);
    } catch {
      carga = null;
    }
    if (!carga) return cerrado();
    const url = new URL(request.url);
    if (url.pathname.startsWith('/api/')) return api(request, url, env);
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Método no permitido.', { status: 405, headers: CABECERAS });
    }
    if (url.pathname === '/salud') {
      return Response.json({ etapa: ETAPA, correo: carga.email || null }, { headers: CABECERAS });
    }
    if (url.pathname === '/') {
      return new Response(null, { status: 302, headers: { ...CABECERAS, Location: PORTAL } });
    }
    return desdeGitHub(request, url);
  },
};

// Solo para las pruebas.
export function _limpiarCache() {
  certsCache = null;
}
