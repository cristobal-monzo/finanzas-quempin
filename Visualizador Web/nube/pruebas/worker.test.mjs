// Pruebas del Worker de la nube: `node --test` desde Visualizador Web/nube.
// Llaves y JWT de mentira: nunca tocan Cloudflare.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import worker, { validarAccess, ubicacionLocal, _limpiarCache } from '../src/worker.js';

const EQUIPO = 'prueba.cloudflareaccess.com';
const AUD = 'aud-de-prueba';
const ENV = { TEAM_DOMAIN: 'prueba', POLICY_AUD: AUD };

const par = await crypto.subtle.generateKey(
  { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' },
  true, ['sign', 'verify']);
const otroPar = await crypto.subtle.generateKey(
  { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' },
  true, ['sign', 'verify']);
const jwkPublica = { ...(await crypto.subtle.exportKey('jwk', par.publicKey)), kid: 'k1', alg: 'RS256' };

let pedidosCerts = 0;
let aGitHub = []; // [{ url, init }]
let respuestaGitHub = () => new Response('<!DOCTYPE html><title>Portal</title>', {
  headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'max-age=600', 'Set-Cookie': 'x=1', ETag: '"abc"' },
});
globalThis.fetch = async (url, init = {}) => {
  if (String(url) === `https://${EQUIPO}/cdn-cgi/access/certs`) {
    pedidosCerts++;
    return new Response(JSON.stringify({ keys: [jwkPublica] }), { headers: { 'Content-Type': 'application/json' } });
  }
  assert.ok(String(url).startsWith('https://cristobal-monzo.github.io/'), String(url));
  aGitHub.push({ url: String(url), init });
  return respuestaGitHub(String(url));
};

const b64url = (bytes) => Buffer.from(bytes).toString('base64url');
async function firmar(carga, { llave = par.privateKey, kid = 'k1', alg = 'RS256' } = {}) {
  const cab = b64url(new TextEncoder().encode(JSON.stringify({ alg, kid, typ: 'JWT' })));
  const cuerpo = b64url(new TextEncoder().encode(JSON.stringify(carga)));
  const firma = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', llave, new TextEncoder().encode(`${cab}.${cuerpo}`));
  return `${cab}.${cuerpo}.${b64url(new Uint8Array(firma))}`;
}

const ahora = Math.floor(Date.now() / 1000);
const cargaBuena = () => ({ aud: [AUD], iss: `https://${EQUIPO}`, email: 'usuario@ejemplo.cl', exp: ahora + 600, nbf: ahora - 10 });
const pedido = (jwt, ruta = '/', metodo = 'GET', extra = {}) =>
  new Request(`https://portal.ejemplo.workers.dev${ruta}`, { method: metodo, headers: { ...(jwt ? { 'Cf-Access-Jwt-Assertion': jwt } : {}), ...extra } });

beforeEach(() => { _limpiarCache(); pedidosCerts = 0; aGitHub = []; });

test('sin JWT: 403', async () => {
  const r = await worker.fetch(pedido(null), ENV);
  assert.equal(r.status, 403);
});

test('sin TEAM_DOMAIN o POLICY_AUD: 403 aunque el JWT sea bueno', async () => {
  const jwt = await firmar(cargaBuena());
  assert.equal((await worker.fetch(pedido(jwt), {})).status, 403);
  assert.equal((await worker.fetch(pedido(jwt), { TEAM_DOMAIN: 'prueba' })).status, 403);
  assert.equal((await worker.fetch(pedido(jwt), { POLICY_AUD: AUD })).status, 403);
});

test('JWT válido: / lleva al Portal y salud dice la etapa y el correo', async () => {
  const jwt = await firmar(cargaBuena());
  const r = await worker.fetch(pedido(jwt), ENV);
  assert.equal(r.status, 302);
  assert.equal(r.headers.get('Location'), '/finanzas-quempin/portal/');
  const s = await worker.fetch(pedido(jwt, '/salud'), ENV);
  assert.deepEqual(await s.json(), { etapa: 2, correo: 'usuario@ejemplo.cl' });
  assert.equal(s.headers.get('Cache-Control'), 'no-store');
  assert.equal(aGitHub.length, 0);
});

test('firma de otra llave: 403', async () => {
  const jwt = await firmar(cargaBuena(), { llave: otroPar.privateKey });
  assert.equal((await worker.fetch(pedido(jwt), ENV)).status, 403);
});

test('otra audiencia, otro emisor, vencido o kid desconocido: 403', async () => {
  for (const cambio of [{ aud: ['otra'] }, { iss: 'https://otro.cloudflareaccess.com' }, { exp: ahora - 5 }, { nbf: ahora + 3600 }]) {
    const jwt = await firmar({ ...cargaBuena(), ...cambio });
    assert.equal((await worker.fetch(pedido(jwt), ENV)).status, 403, JSON.stringify(cambio));
  }
  assert.equal((await worker.fetch(pedido(await firmar(cargaBuena(), { kid: 'k9' })), ENV)).status, 403);
});

test('alg distinto de RS256 o JWT roto: 403', async () => {
  assert.equal((await worker.fetch(pedido(await firmar(cargaBuena(), { alg: 'none' })), ENV)).status, 403);
  assert.equal((await worker.fetch(pedido('a.b'), ENV)).status, 403);
  assert.equal((await worker.fetch(pedido('%%%.%%%.%%%'), ENV)).status, 403);
});

test('solo GET y HEAD', async () => {
  const jwt = await firmar(cargaBuena());
  assert.equal((await worker.fetch(pedido(jwt, '/finanzas-quempin/portal/', 'POST'), ENV)).status, 405);
  assert.equal(aGitHub.length, 0);
});

test('sin JWT no se pide nada a GitHub', async () => {
  assert.equal((await worker.fetch(pedido(null, '/finanzas-quempin/portal/'), ENV)).status, 403);
  assert.equal(aGitHub.length, 0);
});

test('una ruta se trae de GitHub tal cual, con su consulta', async () => {
  const jwt = await firmar(cargaBuena());
  const r = await worker.fetch(pedido(jwt, '/finanzas-quempin/portal/js/base.js?v=123'), ENV);
  assert.equal(r.status, 200);
  assert.equal(aGitHub[0].url, 'https://cristobal-monzo.github.io/finanzas-quempin/portal/js/base.js?v=123');
  assert.equal(aGitHub[0].init.redirect, 'manual');
  assert.match(await r.text(), /Portal/);
});

test('a GitHub no le llegan las cookies ni el JWT; sí el ETag para el 304', async () => {
  const jwt = await firmar(cargaBuena());
  await worker.fetch(pedido(jwt, '/formulacion-proyectos-quempin/', 'GET', {
    Cookie: 'CF_Authorization=secreto', 'If-None-Match': '"abc"', Accept: 'text/html', Authorization: 'Bearer x',
  }), ENV);
  const h = aGitHub[0].init.headers;
  assert.equal(h.get('cookie'), null);
  assert.equal(h.get('cf-access-jwt-assertion'), null);
  assert.equal(h.get('authorization'), null);
  assert.equal(h.get('if-none-match'), '"abc"');
  assert.equal(h.get('accept'), 'text/html');
});

test('la respuesta de GitHub vuelve sin Set-Cookie y sin caché compartido', async () => {
  const jwt = await firmar(cargaBuena());
  const r = await worker.fetch(pedido(jwt, '/finanzas-quempin/portal/'), ENV);
  assert.equal(r.headers.get('set-cookie'), null);
  assert.equal(r.headers.get('cache-control'), 'private, no-cache');
  assert.equal(r.headers.get('etag'), '"abc"');
  assert.equal(r.headers.get('content-type'), 'text/html; charset=utf-8');
  assert.equal(r.headers.get('x-content-type-options'), 'nosniff');
});

test('un 404 y un 304 de GitHub se pasan igual', async () => {
  const jwt = await firmar(cargaBuena());
  respuestaGitHub = () => new Response('no', { status: 404 });
  assert.equal((await worker.fetch(pedido(jwt, '/nada'), ENV)).status, 404);
  respuestaGitHub = () => new Response(null, { status: 304 });
  assert.equal((await worker.fetch(pedido(jwt, '/finanzas-quempin/portal/'), ENV)).status, 304);
  respuestaGitHub = () => new Response('<!DOCTYPE html><title>Portal</title>', { headers: { 'Content-Type': 'text/html' } });
});

test('una redirección de GitHub vuelve a este sitio', async () => {
  const jwt = await firmar(cargaBuena());
  respuestaGitHub = () => new Response(null, { status: 301, headers: { Location: 'https://cristobal-monzo.github.io/finanzas-quempin/portal/?a=1#x' } });
  const r = await worker.fetch(pedido(jwt, '/finanzas-quempin/portal'), ENV);
  assert.equal(r.status, 301);
  assert.equal(r.headers.get('location'), '/finanzas-quempin/portal/?a=1#x');
  respuestaGitHub = () => new Response('<!DOCTYPE html><title>Portal</title>', { headers: { 'Content-Type': 'text/html' } });
});

test('ubicacionLocal deja igual lo de otro sitio', () => {
  assert.equal(ubicacionLocal('https://login.microsoftonline.com/x'), 'https://login.microsoftonline.com/x');
  assert.equal(ubicacionLocal('/a/b/'), '/a/b/');
  assert.equal(ubicacionLocal(null), null);
});

test('HEAD no trae cuerpo', async () => {
  const jwt = await firmar(cargaBuena());
  const r = await worker.fetch(pedido(jwt, '/finanzas-quempin/portal/', 'HEAD'), ENV);
  assert.equal(r.status, 200);
  assert.equal(await r.text(), '');
});

test('las llaves del equipo se piden una vez y se reusan', async () => {
  const jwt = await firmar(cargaBuena());
  await validarAccess(pedido(jwt), ENV);
  await validarAccess(pedido(jwt), ENV);
  assert.equal(pedidosCerts, 1);
});

test('TEAM_DOMAIN acepta el dominio completo o con https', async () => {
  const jwt = await firmar(cargaBuena());
  for (const team of [EQUIPO, `https://${EQUIPO}/`]) {
    assert.ok(await validarAccess(pedido(jwt), { TEAM_DOMAIN: team, POLICY_AUD: AUD }), team);
  }
});
