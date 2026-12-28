// Los dos Workers de verdad sobre la misma D1 de mentira (node:sqlite), en localhost, para la prueba de punta a punta
// con Python (tests/test_nube_integracion.py): /sync/* va a src/sync.js (CLAVE_SYNC de prueba) y lo demás a
// src/worker.js con un pase de Access de mentira. Escribe en la salida «puerto <n>» cuando está listo.
import http from 'node:http';
import sync from '../src/sync.js';
import worker from '../src/worker.js';
import { d1DeMentira } from './d1.mjs';

const CLAVE = process.argv[2] || 'c'.repeat(40);
const par = await crypto.subtle.generateKey(
  { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
const jwk = { ...(await crypto.subtle.exportKey('jwk', par.publicKey)), kid: 'k1' };
globalThis.fetch = async (url) => {
  if (String(url).includes('cloudflareaccess.com')) return Response.json({ keys: [jwk] });
  return new Response('sin red en la prueba', { status: 502 });
};
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
const h = b64({ alg: 'RS256', kid: 'k1' });
const c = b64({ aud: ['aud'], iss: 'https://t.cloudflareaccess.com', email: 'prueba@x.cl', exp: Math.floor(Date.now() / 1000) + 3600 });
const jwt = `${h}.${c}.${Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5', par.privateKey, new TextEncoder().encode(`${h}.${c}`))).toString('base64url')}`;
const env = { DB: d1DeMentira(), CLAVE_SYNC: CLAVE, TEAM_DOMAIN: 't', POLICY_AUD: 'aud' };

const servidor = http.createServer(async (req, res) => {
  const partes = [];
  for await (const p of req) partes.push(p);
  const cuerpo = partes.length ? Buffer.concat(partes) : undefined;
  const headers = new Headers();
  for (const [k, v] of Object.entries(req.headers)) if (typeof v === 'string') headers.set(k, v);
  const esSync = req.url.startsWith('/sync/');
  if (!esSync) headers.set('cf-access-jwt-assertion', jwt);
  const pedido = new Request('http://localhost' + req.url, {
    method: req.method, headers, body: ['GET', 'HEAD'].includes(req.method) ? undefined : cuerpo,
  });
  const r = await (esSync ? sync : worker).fetch(pedido, env);
  const salida = {};
  r.headers.forEach((v, k) => { salida[k] = v; });
  res.writeHead(r.status, salida);
  res.end(Buffer.from(await r.arrayBuffer()));
});
servidor.listen(0, '127.0.0.1', () => console.log('puerto ' + servidor.address().port));
