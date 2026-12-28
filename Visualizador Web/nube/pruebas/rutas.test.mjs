// La regla de rutas escribibles (src/rutas.js) con los casos que también prueba Python (tests/test_nube.py).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { escribible, borrable } from '../src/rutas.js';

const casos = JSON.parse(readFileSync(new URL('./rutas-casos.json', import.meta.url), 'utf8'));

test('escribible', () => {
  for (const [ruta, esperado] of Object.entries(casos.escribible)) assert.equal(escribible(ruta), esperado, ruta);
});
test('borrable', () => {
  for (const [ruta, esperado] of Object.entries(casos.borrable)) assert.equal(borrable(ruta), esperado, ruta);
});
