// Pruebas del Worker de la nube: `node --test` desde Visualizador Web/nube.
// Llaves y JWT de mentira: nunca tocan Cloudflare.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import worker, { validarAccess, _limpiarCache } from '../src/worker.js';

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
globalThis.fetch = async (url) => {
  assert.equal(String(url), `https://${EQUIPO}/cdn-cgi/access/certs`);
  pedidosCerts++;
  return new Response(JSON.stringify({ keys: [jwkPublica] }), { headers: { 'Content-Type': 'application/json' } });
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
const pedido = (jwt, ruta = '/', metodo = 'GET') =>
  new Request(`https://portal.ejemplo.workers.dev${ruta}`, { method: metodo, headers: jwt ? { 'Cf-Access-Jwt-Assertion': jwt } : {} });

beforeEach(() => { _limpiarCache(); pedidosCerts = 0; });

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

test('JWT válido: página y salud con el correo', async () => {
  const jwt = await firmar(cargaBuena());
  const r = await worker.fetch(pedido(jwt), ENV);
  assert.equal(r.status, 200);
  assert.match(await r.text(), /usuario@ejemplo\.cl/);
  const s = await worker.fetch(pedido(jwt, '/salud'), ENV);
  assert.deepEqual(await s.json(), { etapa: 0, correo: 'usuario@ejemplo.cl' });
  assert.equal(s.headers.get('Cache-Control'), 'no-store');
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

test('el correo se escapa en la página', async () => {
  const jwt = await firmar({ ...cargaBuena(), email: '<script>x</script>' });
  const html = await (await worker.fetch(pedido(jwt), ENV)).text();
  assert.ok(!html.includes('<script>x'));
  assert.ok(html.includes('&lt;script&gt;'));
});

test('solo GET y HEAD; ruta desconocida 404', async () => {
  const jwt = await firmar(cargaBuena());
  assert.equal((await worker.fetch(pedido(jwt, '/', 'POST'), ENV)).status, 405);
  assert.equal((await worker.fetch(pedido(jwt, '/nada'), ENV)).status, 404);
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
