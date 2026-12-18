// Portal QUEMPIN en la nube: la puerta del PC (etapa 2). Worker aparte, «portal-quempin-sync», sin Access:
// Access cierra el Worker del Portal a todo lo que no sea un navegador con sesión, y el procesador del PC no la
// tiene. Esta puerta solo acepta la CLAVE_SYNC del PC (cabecera x-clave-sync), igual que el Pañol, y no entrega
// datos: solo huellas. Comparte la base D1 «portal» con el Worker del Portal.
//
//   GET    /sync/indice              {"revisado": "...", "archivos": {ruta: sha}}
//   PUT    /sync/archivo?ruta&sha&m  cuerpo = el JSON del archivo, como texto (no se interpreta: sin costo de CPU)
//   DELETE /sync/archivo?ruta
//   PUT    /sync/revisado?t=<ISO>    el PC revisó la carpeta (aunque nada cambiara)

const RUTA_VALIDA = /^(publicado|buzon)\/[A-Za-z0-9._\-\/ ]{1,200}\.json$/;
const SHA_VALIDO = /^[0-9a-f]{16,64}$/;
const MAX_ARCHIVO = 1900 * 1024;      // D1: hasta 2 MB por fila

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
        await env.DB.prepare(
          'INSERT INTO archivos (ruta, sha, m, d, subido) VALUES (?1, ?2, ?3, ?4, ?5) ' +
          'ON CONFLICT(ruta) DO UPDATE SET sha = excluded.sha, m = excluded.m, d = excluded.d, subido = excluded.subido'
        ).bind(ruta, sha, Math.round(m), d, Date.now()).run();
        return json({ ok: true });
      }
      if (url.pathname === '/sync/archivo' && request.method === 'DELETE') {
        const ruta = p.get('ruta');
        if (!rutaValida(ruta)) return json({ error: 'pedido inválido' }, 400);
        await env.DB.prepare('DELETE FROM archivos WHERE ruta = ?1').bind(ruta).run();
        return json({ ok: true });
      }
      if (url.pathname === '/sync/revisado' && request.method === 'PUT') {
        const t = p.get('t') || '';
        if (!Number.isFinite(Date.parse(t)) || t.length > 40) return json({ error: 'pedido inválido' }, 400);
        await env.DB.prepare(
          "INSERT INTO meta (clave, valor) VALUES ('revisado', ?1) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor"
        ).bind(t).run();
        return json({ ok: true });
      }
    } catch (e) {
      return json({ error: 'base de datos: ' + String(e && e.message || e).slice(0, 200) }, 500);
    }
    return json({ error: 'no existe' }, 404);
  },
};
