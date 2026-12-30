// El turno entre los PC que actualizan el Portal: nunca dos a la vez. Cada PC tiene su propia clave (cabecera
// x-clave-turno) y de ella sale qué equipo es; borrar CLAVE_APOYO deja fuera al PC de apoyo.
// CLAVE_PAQUETE cifra los paquetes: todo el equipo entra a la carpeta donde viajan, y llevan el Flujo de Caja.
//
//   POST /tomar    {motivo}            200 {id, vence, clavePaquete, paquete, ultimo} | 409 {ocupado: {equipo, motivo, desde, vence}}
//   POST /renovar  {id}                200 {vence} | 410 si ya venció
//   POST /paquete  {id, base, sha, nombre}   200 {n} | 409 si otro publicó encima | 410 si el turno venció
//   POST /soltar   {id, mojones?}      200
//   GET  /estado                       {usos, paquete, ultimo}
export const VENCE_MS = 15 * 60 * 1000;
const EQUIPOS = [['CLAVE_PRINCIPAL', 'principal'], ['CLAVE_APOYO', 'apoyo']];

const json = (datos, status = 200) => new Response(JSON.stringify(datos), {
  status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' },
});

function igualSeguro(a, b) {
  const x = new TextEncoder().encode(a);
  const y = new TextEncoder().encode(b);
  let dif = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) dif |= (x[i] || 0) ^ (y[i] || 0);
  return dif === 0;
}

export function equipoDe(request, env) {
  const dada = request.headers.get('x-clave-turno') || '';
  for (const [secreto, equipo] of EQUIPOS) {
    const clave = String(env[secreto] || '');
    if (clave.length >= 32 && igualSeguro(dada, clave)) return equipo;
  }
  return null;
}

const paqueteActual = (db) => db.prepare('SELECT n, sha, nombre, equipo, creado FROM paquete WHERE id = 1').first();
async function ultimo(db) {
  const r = await db.prepare("SELECT valor FROM meta WHERE clave = 'ultimo'").first();
  return r ? JSON.parse(r.valor) : null;
}

export default {
  async fetch(request, env) {
    const equipo = equipoDe(request, env);
    if (!equipo) return json({ error: 'sin permiso' }, 403);
    const ruta = new URL(request.url).pathname;
    const db = env.DB;
    const ahora = Date.now();
    try {
      if (request.method === 'GET' && ruta === '/estado') {
        const { results } = await db.prepare('SELECT equipo, motivo, desde, vence FROM usos WHERE vence > ?1 ORDER BY desde').bind(ahora).all();
        return json({ usos: results, paquete: await paqueteActual(db), ultimo: await ultimo(db) });
      }
      if (request.method !== 'POST') return json({ error: 'no existe' }, 404);
      let c;
      try { c = JSON.parse((await request.text()).slice(0, 100000)); } catch { c = null; }
      if (!c || typeof c !== 'object') return json({ error: 'pedido inválido' }, 400);

      if (ruta === '/tomar') {
        const clavePaquete = String(env.CLAVE_PAQUETE || '');
        if (!/^[0-9a-f]{64}$/.test(clavePaquete)) return json({ error: 'falta CLAVE_PAQUETE en el Worker' }, 500);
        const id = crypto.randomUUID();
        const vence = ahora + VENCE_MS;
        // Una sola sentencia: mirar y tomar no se pueden separar
        await db.batch([
          db.prepare('DELETE FROM usos WHERE vence <= ?1').bind(ahora),
          db.prepare('INSERT INTO usos (id, equipo, motivo, desde, vence) SELECT ?1, ?2, ?3, ?4, ?5 ' +
            'WHERE NOT EXISTS (SELECT 1 FROM usos WHERE equipo <> ?2 AND vence > ?4)')
            .bind(id, equipo, String(c.motivo || '').slice(0, 80), ahora, vence),
        ]);
        const mio = await db.prepare('SELECT id FROM usos WHERE id = ?1').bind(id).first();
        if (!mio) {
          const o = await db.prepare('SELECT equipo, motivo, desde, vence FROM usos WHERE equipo <> ?1 ORDER BY vence DESC').bind(equipo).first();
          return json({ ocupado: o || { equipo: 'otro' } }, 409);
        }
        return json({ id, vence, equipo, clavePaquete, paquete: await paqueteActual(db), ultimo: await ultimo(db) });
      }

      const id = String(c.id || '');
      const vigente = await db.prepare('SELECT id FROM usos WHERE id = ?1 AND equipo = ?2 AND vence > ?3').bind(id, equipo, ahora).first();
      if (ruta === '/soltar') {
        if (vigente && c.mojones && typeof c.mojones === 'object') {
          await db.prepare("INSERT INTO meta (clave, valor) VALUES ('ultimo', ?1) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor")
            .bind(JSON.stringify({ equipo, cuando: ahora, mojones: c.mojones })).run();
        }
        await db.prepare('DELETE FROM usos WHERE id = ?1 AND equipo = ?2').bind(id, equipo).run();
        return json({ ok: true });
      }
      if (ruta !== '/renovar' && ruta !== '/paquete') return json({ error: 'no existe' }, 404);
      if (!vigente) return json({ error: 'el turno venció' }, 410);
      if (ruta === '/renovar') {
        await db.prepare('UPDATE usos SET vence = ?1 WHERE id = ?2').bind(ahora + VENCE_MS, id).run();
        return json({ vence: ahora + VENCE_MS });
      }
      const base = c.base;
      if (!Number.isInteger(base) || base < 0 || !/^[0-9a-f]{64}$/.test(c.sha || '') || !/^paquete-[0-9a-f-]{1,60}\.cifrado$/.test(c.nombre || '')) {
        return json({ error: 'pedido inválido' }, 400);
      }
      await db.prepare('INSERT INTO paquete (id, n, sha, nombre, equipo, creado) SELECT 1, ?1 + 1, ?2, ?3, ?4, ?5 ' +
        'WHERE ?1 = COALESCE((SELECT n FROM paquete WHERE id = 1), 0) ' +
        'ON CONFLICT(id) DO UPDATE SET n = excluded.n, sha = excluded.sha, nombre = excluded.nombre, equipo = excluded.equipo, creado = excluded.creado')
        .bind(base, c.sha, c.nombre, equipo, ahora).run();
      const p = await paqueteActual(db);
      if (!p || p.n !== base + 1 || p.sha !== c.sha || p.equipo !== equipo) return json({ error: 'otro publicó un paquete', paquete: p }, 409);
      return json({ n: p.n });
    } catch (e) {
      return json({ error: 'base de datos: ' + String((e && e.message) || e).slice(0, 200) }, 500);
    }
  },
};
