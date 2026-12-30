import { test } from 'node:test';
import assert from 'node:assert/strict';
import turno from '../src/turno.js';
import { d1DeMentira } from './d1.mjs';

const P = 'p'.repeat(40), A = 'a'.repeat(40);
const nuevo = () => ({ DB: d1DeMentira(), CLAVE_PRINCIPAL: P, CLAVE_APOYO: A, CLAVE_PAQUETE: 'c'.repeat(64) });
async function pedir(env, ruta, clave, cuerpo) {
  const r = await turno.fetch(new Request('https://t.ejemplo' + ruta, {
    method: cuerpo ? 'POST' : 'GET', headers: clave ? { 'x-clave-turno': clave } : {}, body: cuerpo && JSON.stringify(cuerpo),
  }), env);
  return { status: r.status, ...(await r.json()) };
}
const sha = 'a'.repeat(64);

test('sin clave, con una mala o sin claves cargadas: 403', async () => {
  assert.equal((await pedir(nuevo(), '/estado')).status, 403);
  assert.equal((await pedir(nuevo(), '/estado', 'x'.repeat(40))).status, 403);
  assert.equal((await pedir({ DB: d1DeMentira() }, '/estado', '')).status, 403);
  assert.equal((await pedir({ DB: d1DeMentira(), CLAVE_APOYO: 'corta' }, '/estado', 'corta')).status, 403);
});

test('nunca dos equipos a la vez; las tareas de un mismo equipo sí conviven', async () => {
  const env = nuevo();
  const uno = await pedir(env, '/tomar', P, { motivo: 'procesador' });
  const dos = await pedir(env, '/tomar', P, { motivo: 'planilla' });
  assert.equal(uno.status, 200);
  assert.equal(dos.status, 200);
  const no = await pedir(env, '/tomar', A, { motivo: 'todo' });
  assert.equal(no.status, 409);
  assert.equal(no.ocupado.equipo, 'principal');
  await pedir(env, '/soltar', P, { id: uno.id });
  assert.equal((await pedir(env, '/tomar', A, { motivo: 'todo' })).status, 409);
  await pedir(env, '/soltar', P, { id: dos.id });
  assert.equal((await pedir(env, '/tomar', A, { motivo: 'todo' })).status, 200);
  assert.equal((await pedir(env, '/tomar', P, { motivo: 'procesador' })).status, 409);
});

test('sin CLAVE_PAQUETE nadie toma el turno; con ella, solo la recibe quien lo tomó', async () => {
  const env = nuevo();
  assert.equal((await pedir({ ...env, CLAVE_PAQUETE: '' }, '/tomar', P, {})).status, 500);
  assert.equal((await pedir(env, '/tomar', P, {})).clavePaquete, 'c'.repeat(64));
  assert.equal((await pedir(env, '/tomar', A, {})).clavePaquete, undefined);
  assert.equal((await pedir(env, '/estado', P)).clavePaquete, undefined);
});

test('un turno vencido no bloquea, y su dueño no puede renovar ni publicar', async () => {
  const env = nuevo();
  const t = await pedir(env, '/tomar', A, { motivo: 'todo' });
  assert.equal((await pedir(env, '/renovar', A, { id: t.id })).status, 200);
  env.DB._db.exec('UPDATE usos SET vence = 1');
  assert.equal((await pedir(env, '/tomar', P, { motivo: 'x' })).status, 200);
  assert.equal((await pedir(env, '/renovar', A, { id: t.id })).status, 410);
  assert.equal((await pedir(env, '/paquete', A, { id: t.id, base: 0, sha, nombre: 'paquete-1-ab.cifrado' })).status, 410);
});

test('un equipo no usa ni suelta el turno del otro', async () => {
  const env = nuevo();
  const t = await pedir(env, '/tomar', P, { motivo: 'x' });
  assert.equal((await pedir(env, '/renovar', A, { id: t.id })).status, 410);
  await pedir(env, '/soltar', A, { id: t.id });
  assert.equal((await pedir(env, '/estado', P)).usos.length, 1);
});

test('el paquete sube de a uno y no se publica sobre una base vieja', async () => {
  const env = nuevo();
  const t = await pedir(env, '/tomar', P, { motivo: 'x' });
  const poner = (base, s = sha) => pedir(env, '/paquete', P, { id: t.id, base, sha: s, nombre: 'paquete-1-ab.cifrado' });
  assert.equal((await poner(3)).status, 409);
  assert.equal((await poner(0)).n, 1);
  assert.equal((await poner(0, 'b'.repeat(64))).status, 409);
  assert.equal((await poner(1)).n, 2);
  assert.equal((await poner(2, 'corta')).status, 400);
  assert.equal((await pedir(env, '/paquete', P, { id: t.id, base: 2, sha, nombre: '../x.cifrado' })).status, 400);
});

test('al soltar quedan los mojones para el otro equipo', async () => {
  const env = nuevo();
  const t = await pedir(env, '/tomar', P, { motivo: 'x' });
  await pedir(env, '/soltar', P, { id: t.id, mojones: { estado: 5 } });
  const o = await pedir(env, '/tomar', A, { motivo: 'todo' });
  assert.equal(o.ultimo.equipo, 'principal');
  assert.deepEqual(o.ultimo.mojones, { estado: 5 });
});
