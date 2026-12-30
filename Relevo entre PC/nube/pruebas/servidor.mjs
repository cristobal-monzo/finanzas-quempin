// El Worker de verdad sobre la D1 de mentira, por HTTP, para las pruebas de Python (tests/test_relevo.py).
import http from 'node:http';
import turno from '../src/turno.js';
import { d1DeMentira } from './d1.mjs';

const env = { DB: d1DeMentira(), CLAVE_PRINCIPAL: 'p'.repeat(40), CLAVE_APOYO: 'a'.repeat(40), CLAVE_PAQUETE: 'c'.repeat(64) };
const servidor = http.createServer(async (req, res) => {
  const partes = [];
  for await (const p of req) partes.push(p);
  if (req.url === '/_vencer') { env.DB._db.exec('UPDATE usos SET vence = 0'); res.end('{}'); return; }
  const r = await turno.fetch(new Request('http://x' + req.url, {
    method: req.method, headers: req.headers, body: req.method === 'GET' ? undefined : Buffer.concat(partes),
  }), env);
  res.writeHead(r.status, { 'Content-Type': 'application/json' });
  res.end(await r.text());
});
servidor.listen(0, '127.0.0.1', () => console.log('puerto ' + servidor.address().port));
