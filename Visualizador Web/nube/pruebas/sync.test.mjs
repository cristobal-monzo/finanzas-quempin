// Pruebas de la puerta del PC (src/sync.js) y de /api/datos del Portal (src/worker.js) sobre la misma D1 de mentira.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import sync, { rutaValida, igualSeguro } from '../src/sync.js';
import worker, { _limpiarCache } from '../src/worker.js';
import { d1DeMentira } from './d1.mjs';

const CLAVE = 'c'.repeat(40);
const base = 'https://portal-quempin-sync.ejemplo.workers.dev';
const pedir = (env, ruta, { metodo = 'GET', clave = CLAVE, cuerpo } = {}) =>
  sync.fetch(new Request(base + ruta, { method: metodo, headers: clave ? { 'x-clave-sync': clave } : {}, body: cuerpo }), env);

test('sin clave, con otra o con una clave corta configurada: 403', async () => {
  const env = { DB: d1DeMentira(), CLAVE_SYNC: CLAVE };
  assert.equal((await pedir(env, '/sync/indice', { clave: null })).status, 403);
  assert.equal((await pedir(env, '/sync/indice', { clave: 'x'.repeat(40) })).status, 403);
  const corta = { DB: d1DeMentira(), CLAVE_SYNC: 'corta' };
  assert.equal((await pedir(corta, '/sync/indice', { clave: 'corta' })).status, 403);
  assert.equal((await pedir({ DB: d1DeMentira() }, '/sync/indice', { clave: '' })).status, 403);
});

test('subir, ver el índice, reemplazar y borrar', async () => {
  const env = { DB: d1DeMentira(), CLAVE_SYNC: CLAVE };
  let r = await pedir(env, '/sync/archivo?ruta=publicado/requerimientos.json&sha=0123456789abcdef&m=1700000000000',
    { metodo: 'PUT', cuerpo: '{"datos":{"requerimientos":[1,2]}}' });
  assert.equal(r.status, 200, await r.clone().text());
  r = await pedir(env, '/sync/revisado?t=2026-12-18T10:00:00-03:00', { metodo: 'PUT' });
  assert.equal(r.status, 200);
  assert.deepEqual(await (await pedir(env, '/sync/indice')).json(),
    { revisado: '2026-12-18T10:00:00-03:00', archivos: { 'publicado/requerimientos.json': '0123456789abcdef' } });
  await pedir(env, '/sync/archivo?ruta=publicado/requerimientos.json&sha=fedcba9876543210&m=1', { metodo: 'PUT', cuerpo: '{"v":2}' });
  assert.equal((await (await pedir(env, '/sync/indice')).json()).archivos['publicado/requerimientos.json'], 'fedcba9876543210');
  await pedir(env, '/sync/archivo?ruta=publicado/requerimientos.json', { metodo: 'DELETE' });
  assert.deepEqual((await (await pedir(env, '/sync/indice')).json()).archivos, {});
});

test('rutas, huellas y tamaños inválidos: 400 o 413', async () => {
  const env = { DB: d1DeMentira(), CLAVE_SYNC: CLAVE };
  for (const ruta of ['../x.json', 'publicado/../secreto.json', 'otro/x.json', 'publicado/x.txt', 'publicado//x.json']) {
    const r = await pedir(env, `/sync/archivo?ruta=${encodeURIComponent(ruta)}&sha=0123456789abcdef&m=1`, { metodo: 'PUT', cuerpo: '{}' });
    assert.equal(r.status, 400, ruta);
  }
  assert.equal((await pedir(env, '/sync/archivo?ruta=publicado/x.json&sha=XYZ&m=1', { metodo: 'PUT', cuerpo: '{}' })).status, 400);
  assert.equal((await pedir(env, '/sync/archivo?ruta=publicado/x.json&sha=0123456789abcdef&m=-1', { metodo: 'PUT', cuerpo: '{}' })).status, 400);
  assert.equal((await pedir(env, '/sync/archivo?ruta=publicado/x.json&sha=0123456789abcdef&m=1', { metodo: 'PUT', cuerpo: '' })).status, 413);
  assert.equal((await pedir(env, '/sync/revisado?t=ayer', { metodo: 'PUT' })).status, 400);
  assert.equal((await pedir(env, '/sync/otra')).status, 404);
});

test('rutaValida e igualSeguro', () => {
  assert.ok(rutaValida('publicado/planificacion/2026-W51/navegador-1.json'));
  assert.ok(rutaValida('buzon/20261218_portal_x.json'));
  assert.ok(!rutaValida('publicado/./x.json'));
  // Lo procesado de un mes (etapa 4): solo AAAA-MM/<mensaje>.json, sin subcarpetas ni copias «(2)» de OneDrive
  assert.ok(rutaValida('procesado/2026-12/20261228-101500_portal_observacion_ab12.json'));
  assert.ok(!rutaValida('procesado/2026-12/sub/x.json'));
  assert.ok(!rutaValida('procesado/diciembre/x.json'));
  assert.ok(rutaValida('procesado/2026-12/x (2).json'));                     // una copia de OneDrive: se sube igual
  assert.ok(rutaValida('buzon/Observación de Nicolás.json'));                // lo que la nube guardó con tilde, el PC lo sube
  assert.ok(!rutaValida('buzon/x\u202egpj.json'));                           // sin los invisibles que dan vuelta el texto
  assert.ok(!rutaValida('procesado/2026-12/../../x.json'));
  assert.ok(igualSeguro('abc', 'abc'));
  assert.ok(!igualSeguro('abc', 'abd'));
  assert.ok(!igualSeguro('abc', 'abcd'));
});

// ---- /api/datos del Worker del Portal, con un pase de Access de mentira ----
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
const api = (env, ruta, { metodo = 'GET', cuerpo, conPase = true } = {}) => worker.fetch(new Request('https://portal.ejemplo' + ruta, {
  method: metodo, headers: { ...(conPase ? { 'Cf-Access-Jwt-Assertion': jwt } : {}), 'Content-Type': 'application/json' }, body: cuerpo,
}), { ...env, TEAM_DOMAIN: 't', POLICY_AUD: 'aud' });

async function sembrado() {
  const DB = d1DeMentira();
  const env = { DB, CLAVE_SYNC: CLAVE };
  await pedir(env, '/sync/archivo?ruta=publicado/requerimientos.json&sha=0123456789abcdef&m=5', { metodo: 'PUT', cuerpo: '{"datos":{"n":"Café «ñ»"}}' });
  await pedir(env, '/sync/archivo?ruta=publicado/planificacion/2026-W51/a.json&sha=1111111111111111&m=6', { metodo: 'PUT', cuerpo: '[1,2,3]' });
  await pedir(env, '/sync/revisado?t=2026-12-18T10:00:00-03:00', { metodo: 'PUT' });
  return { DB };
}

test('/api sin pase de Access: 403, sin tocar la base', async () => {
  _limpiarCache();
  const r = await api({ DB: null }, '/api/datos/indice', { conPase: false });
  assert.equal(r.status, 403);
});

test('/api/datos/indice da huellas y horas, sin contenido', async () => {
  _limpiarCache();
  const r = await api(await sembrado(), '/api/datos/indice');
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('cache-control'), 'no-store');
  const indice = await r.json();
  assert.match(indice.cambio, /^[0-9a-z]+-[0-9a-f]{8}$/);
  assert.equal(indice.n, 2);
  delete indice.cambio;
  delete indice.n;
  assert.deepEqual(indice, {
    revisado: '2026-12-18T10:00:00-03:00',
    archivos: {
      'publicado/requerimientos.json': { sha: '0123456789abcdef', m: 5 },
      'publicado/planificacion/2026-W51/a.json': { sha: '1111111111111111', m: 6 },
    },
  });
});

test('/api/datos/archivos entrega el JSON de cada ruta pedida, tal cual', async () => {
  _limpiarCache();
  const env = await sembrado();
  const r = await api(env, '/api/datos/archivos', { metodo: 'POST', cuerpo: JSON.stringify({ rutas: ['publicado/requerimientos.json', 'publicado/no-esta.json'] }) });
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { 'publicado/requerimientos.json': { sha: '0123456789abcdef', m: 5, d: { datos: { n: 'Café «ñ»' } } } });
  const vacio = await api(env, '/api/datos/archivos', { metodo: 'POST', cuerpo: '{"rutas":[]}' });
  assert.deepEqual(await vacio.json(), {});
});

test('/api/datos/archivos: lote grande, cuerpo roto u otro método: 400/404', async () => {
  _limpiarCache();
  const env = await sembrado();
  const muchas = Array.from({ length: 41 }, (_, i) => `publicado/${i}.json`);
  assert.equal((await api(env, '/api/datos/archivos', { metodo: 'POST', cuerpo: JSON.stringify({ rutas: muchas }) })).status, 400);
  assert.equal((await api(env, '/api/datos/archivos', { metodo: 'POST', cuerpo: 'no es json' })).status, 400);
  assert.equal((await api(env, '/api/datos/archivos', { metodo: 'POST', cuerpo: '{"rutas":[1]}' })).status, 400);
  assert.equal((await api(env, '/api/datos/archivos')).status, 404);
  assert.equal((await api(env, '/api/otra')).status, 404);
});

test('/api sin base de datos: 503', async () => {
  _limpiarCache();
  assert.equal((await api({}, '/api/datos/indice')).status, 503);
});

test('/api/datos/indice con la marca que ya tiene: igual, sin recorrer la tabla; con un cambio, todo', async () => {
  _limpiarCache();
  const env = await sembrado();
  const { cambio } = await (await api(env, '/api/datos/indice')).json();
  let sql = [];
  const prep = env.DB.prepare;
  env.DB.prepare = (s) => { sql.push(s); return prep(s); };
  assert.deepEqual(await (await api(env, '/api/datos/indice?desde=' + cambio)).json(), { igual: true, cambio });
  assert.ok(!sql.some((s) => /FROM archivos/.test(s)));
  env.DB.prepare = prep;
  await pedir({ DB: env.DB, CLAVE_SYNC: CLAVE }, '/sync/archivo?ruta=publicado/x.json&sha=2222222222222222&m=7', { metodo: 'PUT', cuerpo: '{}' });
  const otro = await (await api(env, '/api/datos/indice?desde=' + cambio)).json();
  assert.notEqual(otro.cambio, cambio);
  assert.ok(otro.archivos['publicado/x.json']);
});

test('/api/datos/indice por partes: solo lo cambiado y lo quitado desde n, sin recorrer archivos', async () => {
  _limpiarCache();
  const env = await sembrado();
  const pc = (ruta, op) => pedir({ DB: env.DB, CLAVE_SYNC: CLAVE }, ruta, op);
  const todo = await (await api(env, '/api/datos/indice')).json();
  await pc('/sync/archivo?ruta=publicado/x.json&sha=2222222222222222&m=7', { metodo: 'PUT', cuerpo: '{}' });
  await pc('/sync/archivo?ruta=publicado/x.json&sha=3333333333333333&m=8', { metodo: 'PUT', cuerpo: '{}' });
  await pc('/sync/archivo?ruta=publicado/requerimientos.json', { metodo: 'DELETE' });
  const sql = [];
  const prep = env.DB.prepare;
  env.DB.prepare = (s) => { sql.push(s); return prep(s); };
  const parte = await (await api(env, `/api/datos/indice?desde=${todo.cambio}&n=${todo.n}`)).json();
  env.DB.prepare = prep;
  assert.ok(!sql.some((s) => /FROM archivos/.test(s)));
  assert.equal(parte.parcial, true);
  assert.deepEqual(parte.archivos, { 'publicado/x.json': { sha: '3333333333333333', m: 8 } });
  assert.deepEqual(parte.quitados, ['publicado/requerimientos.json']);
  assert.ok(parte.n > todo.n);
  // Solo cambió la hora de revisión: parcial y vacío
  await pc('/sync/revisado?t=2026-12-18T10:15:00-03:00', { metodo: 'PUT' });
  const hora = await (await api(env, `/api/datos/indice?desde=${parte.cambio}&n=${parte.n}`)).json();
  assert.deepEqual([hora.parcial, hora.archivos, hora.quitados, hora.revisado], [true, {}, [], '2026-12-18T10:15:00-03:00']);
  // Vuelve lo que se había quitado
  await pc('/sync/archivo?ruta=publicado/requerimientos.json&sha=4444444444444444&m=9', { metodo: 'PUT', cuerpo: '{}' });
  const vuelve = await (await api(env, `/api/datos/indice?desde=${hora.cambio}&n=${hora.n}`)).json();
  assert.deepEqual([Object.keys(vuelve.archivos), vuelve.quitados], [['publicado/requerimientos.json'], []]);
  // Una n que esta base no dio (base nueva) o que no es un número: todo
  for (const n of ['999999', 'x', '-1', '0']) {
    const r = await (await api(env, `/api/datos/indice?desde=otra&n=${n}`)).json();
    assert.equal(r.parcial, undefined, n);
    assert.equal(Object.keys(r.archivos).length, 3, n);
  }
});

test('el esquema se puede aplicar otra vez sobre una base con datos', async () => {
  const { readFileSync } = await import('node:fs');
  const env = await sembrado();
  const ver = () => env.DB._db.prepare('SELECT n, ruta FROM cambios ORDER BY n').all().map((x) => ({ ...x }));
  const antes = ver();
  env.DB._db.exec(readFileSync(new URL('../schema.sql', import.meta.url), 'utf8'));
  assert.deepEqual(ver(), antes);
});

test('la cola suelta lo aplicado a los 3 días; lo rechazado, lo pendiente y las propias se quedan', async () => {
  const env = { DB: d1DeMentira(), CLAVE_SYNC: CLAVE };
  const db = env.DB._db;
  const viejo = Date.now() - 4 * 24 * 3600 * 1000;
  const poner = db.prepare("INSERT INTO escritos (ruta, op, d, creado, aplicado, resultado) VALUES (?, 'poner', '{}', ?, ?, ?)");
  poner.run('publicado/presencia/a.json', viejo, viejo, 'aplicado');
  poner.run('buzon/b.json', viejo, viejo, 'rechazado: ya hay un archivo');
  poner.run('buzon/c.json', viejo, null, null);
  poner.run('publicado/presencia/a.json', Date.now(), null, null);
  const r = await pedir(env, '/sync/aplicados', { metodo: 'POST', cuerpo: JSON.stringify([{ id: 4, resultado: 'aplicado' }]) });
  assert.equal(r.status, 200, await r.clone().text());
  assert.deepEqual(db.prepare('SELECT id FROM escritos ORDER BY id').all().map((x) => x.id), [2, 3, 4]);
  const cola = await (await pedir(env, '/sync/escritos')).json();
  assert.deepEqual(cola.propias, ['publicado/presencia/a.json']);
  assert.deepEqual(cola.pendientes.map((x) => x.id), [3]);
});
