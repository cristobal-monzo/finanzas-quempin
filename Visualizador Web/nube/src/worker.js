// Portal QUEMPIN en Cloudflare (migración en paralelo, etapa 0).
// Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md
//
// Cerrado por defecto: cada pedido debe traer el JWT de Cloudflare Access
// (cabecera Cf-Access-Jwt-Assertion) firmado por el equipo TEAM_DOMAIN y con la
// audiencia POLICY_AUD. Sin esas variables, o con un JWT que no valida, responde 403
// y no muestra nada. Así el Worker no queda abierto aunque Access se apague.
//
// Rutas (etapa 0):
//   GET /        página de prueba con el correo que entró
//   GET /salud   {"etapa": 0, "correo": ...}

const ETAPA = 0;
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

function escapar(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function cerrado() {
  return new Response('Acceso cerrado.', {
    status: 403, headers: { ...CABECERAS, 'Content-Type': 'text/plain; charset=utf-8' },
  });
}

function paginaEtapa0(correo) {
  return `<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Portal QUEMPIN · nube</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:36rem;margin:3rem auto;padding:0 1rem;color:#222}
code{background:#f2f2f2;padding:.1em .3em;border-radius:3px}</style></head>
<body><h1>Portal QUEMPIN · nube</h1>
<p>Etapa ${ETAPA}: el acceso está cerrado y funciona.</p>
<p>Entraste como <code>${escapar(correo || '(sin correo)')}</code>.</p>
</body></html>`;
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
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Método no permitido.', { status: 405, headers: CABECERAS });
    }
    if (url.pathname === '/salud') {
      return Response.json({ etapa: ETAPA, correo: carga.email || null }, { headers: CABECERAS });
    }
    if (url.pathname === '/') {
      return new Response(paginaEtapa0(carga.email), {
        headers: { ...CABECERAS, 'Content-Type': 'text/html; charset=utf-8' },
      });
    }
    return new Response('No existe.', { status: 404, headers: CABECERAS });
  },
};

// Solo para las pruebas.
export function _limpiarCache() {
  certsCache = null;
}
