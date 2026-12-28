// Una D1 de mentira con SQLite de Node (node:sqlite, Node 22.5+): las consultas de los Workers se prueban con SQL
// de verdad. Imita lo que usan: prepare(sql).bind(...).all() / first() / run() y batch([...]). D1 numera con ?1, ?2...
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';

export function d1DeMentira() {
  const db = new DatabaseSync(':memory:');
  db.exec(readFileSync(new URL('../schema.sql', import.meta.url), 'utf8'));
  const preparar = (sql, args = []) => ({
    bind: (...a) => preparar(sql, a.map((x) => (x instanceof ArrayBuffer ? new Uint8Array(x) : x))),
    async all() { return { results: db.prepare(sql).all(...args) }; },
    async first() { return db.prepare(sql).get(...args) ?? null; },
    async run() { db.prepare(sql).run(...args); return { success: true }; },
  });
  return {
    prepare: (sql) => preparar(sql),
    async batch(pasos) { db.exec('BEGIN'); try { for (const p of pasos) await p.run(); db.exec('COMMIT'); } catch (e) { db.exec('ROLLBACK'); throw e; } },
    _db: db,
  };
}
