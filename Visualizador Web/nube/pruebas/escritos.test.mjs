// Etapa 3: el Portal escribe (/api/archivo del Worker del Portal) y el PC lo baja (/sync/escritos de la puerta).
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import sync from '../src/sync.js';
import worker, { _limpiarCache } from '../src/worker.js';
import { d1DeMentira } from './d1.mjs';

const CLAVE = 'c'.repeat(40);
const par = await crypto.subtle.generateKey(
  { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
const jwk = { ...(await crypto.subtle.exportKey('jwk', par.publicKey)), kid: 'k1' };
globalThis.fetch = async (url) => {
  if (String(url).includes('cloudflareaccess.com')) return Response.json({ keys: [jwk] });
  throw new Error('no debería ir a ' + url);
};
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
const ahora = Math.floor(Date.now() / 1000);
const h = b64({ alg: 'RS256', kid: 'k1' });
const c = b64({ aud: ['aud'], iss: 'https://t.cloudflareaccess.com', email: 'u@x.cl', exp: ahora + 600 });
const jwt = `${h}.${c}.${Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', par.privateKey, new TextEncoder().encode(`${h}.${c}`))).toString('base64url')}`;

let env;
beforeEach(() => { _limpiarCache(); env = { DB: d1DeMentira(), CLAVE_SYNC: CLAVE, TEAM_DOMAIN: 't', POLICY_AUD: 'aud' }; });

const portal = (metodo, ruta, cuerpo, tipo = 'application/json') => worker.fetch(new Request(
  'https://portal.ejemplo/api/archivo?ruta=' + encodeURIComponent(ruta),
  { method: metodo, headers: { 'Cf-Access-Jwt-Assertion': jwt, 'Content-Type': tipo }, body: cuerpo }), env);
const pc = (metodo, ruta, cuerpo) => sync.fetch(new Request('https://sync.ejemplo' + ruta,
  { method: metodo, headers: { 'x-clave-sync': CLAVE }, body: cuerpo }), env);
const leer = async (ruta) => (await (await worker.fetch(new Request('https://portal.ejemplo/api/datos/archivos', {
  method: 'POST', headers: { 'Cf-Access-Jwt-Assertion': jwt }, body: JSON.stringify({ rutas: [ruta] }) }), env)).json())[ruta];

const MSG = 'buzon/20261228-101500_portal_nuevo-requerimiento_ab12.json';

test('un JSON escrito se ve al tiro y queda en la cola, con quién lo escribió', async () => {
  const r = await portal('PUT', MSG, '{"tipo":"nuevo-requerimiento","titulo":"Café"}');
  assert.equal(r.status, 200);
  const { id, sha } = await r.json();
  assert.equal(sha, 'nube-' + id);
  assert.deepEqual((await leer(MSG)).d, { tipo: 'nuevo-requerimiento', titulo: 'Café' });
  const cola = await (await pc('GET', '/sync/escritos')).json();
  assert.equal(cola.pendientes.length, 1);
  assert.deepEqual({ ...cola.pendientes[0], creado: 0 }, { id, ruta: MSG, op: 'poner', tipo: 'json', n: cola.pendientes[0].n, quien: 'u@x.cl', creado: 0 });
  assert.equal(await (await pc('GET', '/sync/escrito?id=' + id)).text(), '{"tipo":"nuevo-requerimiento","titulo":"Café"}');
});

test('un binario va solo a la cola y vuelve igual, byte a byte', async () => {
  const bytes = new Uint8Array([0xff, 0xd8, 0xff, 0x00, 0x10, 0x80, 0xfe]);
  const r = await portal('PUT', 'buzon/adjuntos/rd-1/boleta.jpg', bytes, 'image/jpeg');
  assert.equal(r.status, 200);
  const { id } = await r.json();
  assert.equal(await leer('buzon/adjuntos/rd-1/boleta.jpg'), undefined);
  const vuelta = new Uint8Array(await (await pc('GET', '/sync/escrito?id=' + id)).arrayBuffer());
  assert.deepEqual([...vuelta], [...bytes]);
});

test('rutas fuera de la regla, JSON roto, vacío o muy grande: rechazado', async () => {
  assert.equal((await portal('PUT', 'publicado/requerimientos.json', '{}')).status, 403);
  assert.equal((await portal('PUT', 'buzon/../x.json', '{}')).status, 403);
  assert.equal((await portal('PUT', MSG, '{roto')).status, 400);
  assert.equal((await portal('PUT', MSG, '')).status, 413);
  assert.equal((await portal('PUT', MSG, '"' + 'x'.repeat(1900 * 1024) + '"')).status, 413);
  assert.equal((await portal('DELETE', 'publicado/accesos.json')).status, 403);
  assert.deepEqual((await (await pc('GET', '/sync/escritos')).json()).pendientes, []);
});

test('mientras espera, la subida del PC no la pisa ni la borra; al aplicarse, sí', async () => {
  const ruta = 'publicado/ejecucion/k3j4h5g6f7d8.json';
  const { id } = await (await portal('PUT', ruta, '{"v":"nube"}')).json();
  await pc('PUT', `/sync/archivo?ruta=${ruta}&sha=0123456789abcdef&m=1`, '{"v":"pc-viejo"}');
  assert.deepEqual((await leer(ruta)).d, { v: 'nube' });
  await pc('DELETE', `/sync/archivo?ruta=${ruta}`);
  assert.deepEqual((await leer(ruta)).d, { v: 'nube' });
  const indice = await (await pc('GET', '/sync/indice')).json();
  assert.equal(indice.archivos[ruta], 'nube-' + id);

  assert.equal((await pc('POST', '/sync/aplicados', JSON.stringify([{ id, resultado: 'aplicado' }]))).status, 200);
  assert.deepEqual((await (await pc('GET', '/sync/escritos')).json()).pendientes, []);
  assert.equal((await (await pc('GET', '/sync/indice')).json()).archivos[ruta], 'aplicado');
  await pc('PUT', `/sync/archivo?ruta=${ruta}&sha=0123456789abcdef&m=2`, '{"v":"pc"}');
  assert.deepEqual((await leer(ruta)).d, { v: 'pc' });
});

test('dos escrituras seguidas: aplicar la primera no libera la segunda', async () => {
  const ruta = 'publicado/ejecucion/k3j4h5g6f7d8.json';
  const a = (await (await portal('PUT', ruta, '{"v":1}')).json()).id;
  const b = (await (await portal('PUT', ruta, '{"v":2}')).json()).id;
  await pc('POST', '/sync/aplicados', JSON.stringify([{ id: a }]));
  assert.equal((await (await pc('GET', '/sync/indice')).json()).archivos[ruta], 'nube-' + b);
  const cola = await (await pc('GET', '/sync/escritos')).json();
  assert.deepEqual(cola.pendientes.map((x) => x.id), [b]);
  assert.deepEqual(cola.propias, [ruta]);
});

test('retirar un mensaje del buzón y su carpeta de adjuntos', async () => {
  await portal('PUT', MSG, '{"a":1}');
  const r = await portal('DELETE', MSG);
  assert.equal(r.status, 200);
  assert.equal(await leer(MSG), undefined);
  await portal('DELETE', 'buzon/adjuntos/rd-1');
  const ops = (await (await pc('GET', '/sync/escritos')).json()).pendientes.map((x) => [x.op, x.ruta, x.tipo]);
  assert.deepEqual(ops, [['poner', MSG, 'json'], ['borrar', MSG, 'json'], ['borrar', 'buzon/adjuntos/rd-1', 'carpeta']]);
});

test('aplicados: lista rota o ids inválidos, 400; la puerta pide la clave', async () => {
  assert.equal((await pc('POST', '/sync/aplicados', 'x')).status, 400);
  assert.equal((await pc('POST', '/sync/aplicados', '[{"id":0}]')).status, 400);
  assert.equal((await pc('GET', '/sync/escrito?id=abc')).status, 400);
  assert.equal((await pc('GET', '/sync/escrito?id=99')).status, 404);
  const sinClave = await sync.fetch(new Request('https://sync.ejemplo/sync/escritos'), env);
  assert.equal(sinClave.status, 403);
});

test('la puerta acepta esquemas.json (el Portal valida con él antes de guardar)', async () => {
  assert.equal((await pc('PUT', '/sync/archivo?ruta=esquemas.json&sha=0123456789abcdef&m=1', '{"publicaciones":{}}')).status, 200);
});
