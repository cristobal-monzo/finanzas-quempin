// Portal QUEMPIN en la nube: la puerta del PC (etapas 2 y 3). Worker aparte, «portal-quempin-sync», sin Access:
// Access cierra el Worker del Portal a todo lo que no sea un navegador con sesión, y el procesador del PC no la
// tiene. Esta puerta solo acepta la CLAVE_SYNC del PC (cabecera x-clave-sync), igual que el Pañol. Entrega huellas y
// lo que el Portal en la nube escribió (la cola). Comparte la base D1 «portal» con el Worker del Portal.
//
//   GET    /sync/indice              {"revisado": "...", "archivos": {ruta: sha}}
//   PUT    /sync/archivo?ruta&sha&m  cuerpo = el JSON del archivo, como texto (no se interpreta: sin costo de CPU)
//   DELETE /sync/archivo?ruta
//   PUT    /sync/revisado?t=<ISO>    el PC revisó la carpeta (aunque nada cambiara)
//   GET    /sync/escritos            {"pendientes": [{id, ruta, op, tipo, n, quien, creado}], "propias": [rutas]}
//   GET    /sync/escrito?id          el contenido de uno, tal cual (texto o binario)
//   POST   /sync/aplicados           [{id, resultado}]: el PC ya lo dejó en la carpeta (o lo rechazó)
// Una fila de archivos con sha 'nube-<id>' espera en la cola: PUT y DELETE de /sync/archivo no la tocan. Al marcarse
// aplicada, su sha pasa a 'aplicado' y la próxima subida del PC la reemplaza por lo que quedó en la carpeta.

// El nombre del archivo, con la misma clase que NOMBRE de rutas.js: lo que el Portal en la nube guarda en el buzón (un
// nombre con tilde) el PC lo puede subir y borrar después. Las carpetas, solo ASCII. nube.py lleva la copia (SUBIBLE).
const RUTA_VALIDA = /^((publicado|buzon)\/([A-Za-z0-9._\- ]{1,64}\/)*[^\\\/:*?"<>|\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]{1,200}\.json|procesado\/\d{4}-\d{2}\/[^\\\/:*?"<>|\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]{1,200}\.json|esquemas\.json)$/;
const SHA_VALIDO = /^[0-9a-f]{16,64}$/;
const MAX_ARCHIVO = 1900 * 1024;      // D1: hasta 2 MB por fila

const GUARDAR_MS = 3 * 24 * 3600 * 1000;      // lo aplicado sigue en la cola 3 días, para revisar

const json = (datos, status = 200) => new Response(JSON.stringify(datos), {
  status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' },
});

// Comparación en tiempo constante.
export function igualSeguro(a, b) {
  const x = new TextEncoder().encode(String(a));
  const y = new TextEncoder().encode(String(b));
  let dif = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) dif |= (x[i] || 0) ^ (y[i] || 0);
  return dif === 0;
}

// Cada cambio en archivos (o en la hora de revisión) deja una marca nueva en meta «cambio»: el Portal pregunta con la
// que tiene y, si es la misma, el índice no recorre la tabla (D1 gratis: 5 millones de filas leídas al día).
export const marcaNueva = () => Date.now().toString(36) + '-' + crypto.randomUUID().slice(0, 8);
export const marcar = (db) => db.prepare("INSERT INTO meta (clave, valor) VALUES ('cambio', ?1) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor").bind(marcaNueva());

export function rutaValida(ruta) {
  return typeof ruta === 'string' && RUTA_VALIDA.test(ruta) && !ruta.split('/').some((p) => p === '..' || p === '.' || p === '');
}

export default {
  async fetch(request, env) {
    const clave = String(env.CLAVE_SYNC || '');
    if (clave.length < 32 || !igualSeguro(request.headers.get('x-clave-sync') || '', clave)) {
      return json({ error: 'sin permiso' }, 403);
    }
    const url = new URL(request.url);
    const p = url.searchParams;
    try {
      if (url.pathname === '/sync/indice' && request.method === 'GET') {
        const { results } = await env.DB.prepare('SELECT ruta, sha FROM archivos').all();
        const meta = await env.DB.prepare("SELECT valor FROM meta WHERE clave = 'revisado'").first();
        const archivos = {};
        for (const r of results) archivos[r.ruta] = r.sha;
        return json({ revisado: meta ? meta.valor : null, archivos });
      }
      if (url.pathname === '/sync/archivo' && request.method === 'PUT') {
        const ruta = p.get('ruta');
        const sha = p.get('sha') || '';
        const m = Number(p.get('m'));
        if (!rutaValida(ruta) || !SHA_VALIDO.test(sha) || !Number.isFinite(m) || m < 0) return json({ error: 'pedido inválido' }, 400);
        const d = await request.text();
        if (!d || d.length > MAX_ARCHIVO) return json({ error: 'archivo vacío o muy grande' }, 413);
        await env.DB.batch([env.DB.prepare(
          'INSERT INTO archivos (ruta, sha, m, d, subido) VALUES (?1, ?2, ?3, ?4, ?5) ' +
          'ON CONFLICT(ruta) DO UPDATE SET sha = excluded.sha, m = excluded.m, d = excluded.d, subido = excluded.subido ' +
          "WHERE archivos.sha NOT LIKE 'nube-%'"
        ).bind(ruta, sha, Math.round(m), d, Date.now()), marcar(env.DB)]);
        return json({ ok: true });
      }
      if (url.pathname === '/sync/archivo' && request.method === 'DELETE') {
        const ruta = p.get('ruta');
        if (!rutaValida(ruta)) return json({ error: 'pedido inválido' }, 400);
        await env.DB.batch([env.DB.prepare("DELETE FROM archivos WHERE ruta = ?1 AND sha NOT LIKE 'nube-%'").bind(ruta), marcar(env.DB)]);
        return json({ ok: true });
      }
      if (url.pathname === '/sync/revisado' && request.method === 'PUT') {
        const t = p.get('t') || '';
        if (!Number.isFinite(Date.parse(t)) || t.length > 40) return json({ error: 'pedido inválido' }, 400);
        await env.DB.batch([env.DB.prepare(
          "INSERT INTO meta (clave, valor) VALUES ('revisado', ?1) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor"
        ).bind(t), marcar(env.DB)]);
        return json({ ok: true });
      }
      if (url.pathname === '/sync/escritos' && request.method === 'GET') {
        const { results } = await env.DB.prepare(
          'SELECT id, ruta, op, tipo, length(d) AS n, quien, creado FROM escritos WHERE aplicado IS NULL ORDER BY id LIMIT 200'
        ).all();
        const propias = await env.DB.prepare(
          'SELECT ruta FROM propias'
        ).all();
        return json({ pendientes: results, propias: propias.results.map((r) => r.ruta) });
      }
      if (url.pathname === '/sync/escrito' && request.method === 'GET') {
        const id = Number(p.get('id'));
        if (!Number.isInteger(id) || id < 1) return json({ error: 'pedido inválido' }, 400);
        const r = await env.DB.prepare('SELECT d, tipo FROM escritos WHERE id = ?1').bind(id).first();
        if (!r || r.d == null) return json({ error: 'no existe' }, 404);
        const cuerpo = typeof r.d === 'string' ? r.d : new Uint8Array(r.d);
        return new Response(cuerpo, { headers: {
          'Content-Type': r.tipo === 'json' ? 'application/json; charset=utf-8' : 'application/octet-stream', 'Cache-Control': 'no-store',
        } });
      }
      if (url.pathname === '/sync/aplicados' && request.method === 'POST') {
        let lista;
        try { lista = await request.json(); } catch { lista = null; }
        if (!Array.isArray(lista) || lista.length > 200 || !lista.every((x) => x && Number.isInteger(x.id) && x.id > 0)) {
          return json({ error: 'pedido inválido' }, 400);
        }
        const ahora = Date.now();
        const pasos = [];
        for (const x of lista) {
          pasos.push(env.DB.prepare('UPDATE escritos SET aplicado = ?1, resultado = ?2 WHERE id = ?3 AND aplicado IS NULL')
            .bind(ahora, String(x.resultado || 'aplicado').slice(0, 300), x.id));
          pasos.push(env.DB.prepare("UPDATE archivos SET sha = 'aplicado' WHERE ruta = (SELECT ruta FROM escritos WHERE id = ?1) AND sha = ?2")
            .bind(x.id, 'nube-' + x.id));
        }
        // La cola no crece sin fin: lo que ya está en la carpeta se suelta a los GUARDAR_MS; lo rechazado se queda
        pasos.push(env.DB.prepare("DELETE FROM escritos WHERE aplicado < ?1 AND resultado LIKE 'aplicado%'").bind(ahora - GUARDAR_MS));
        if (lista.length) await env.DB.batch([...pasos, marcar(env.DB)]);
        return json({ ok: true, n: lista.length });
      }
    } catch (e) {
      return json({ error: 'base de datos: ' + String(e && e.message || e).slice(0, 200) }, 500);
    }
    return json({ error: 'no existe' }, 404);
  },
};
