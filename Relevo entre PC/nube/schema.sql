-- Base D1 «quempin-turno». Aplicar: npx wrangler d1 execute quempin-turno --remote --file=schema.sql
-- No lleva datos de la empresa: solo quién trabaja, y la huella y el nombre del último paquete.

-- Quién está actualizando ahora. Varias filas del mismo equipo conviven (sus tareas se cuidan solas); nunca dos equipos.
CREATE TABLE IF NOT EXISTS usos (
  id     TEXT PRIMARY KEY,
  equipo TEXT NOT NULL,
  motivo TEXT NOT NULL,
  desde  INTEGER NOT NULL,
  vence  INTEGER NOT NULL
);

-- El último paquete de datos (una sola fila, id = 1). n sube de a uno.
CREATE TABLE IF NOT EXISTS paquete (
  id     INTEGER PRIMARY KEY CHECK (id = 1),
  n      INTEGER NOT NULL,
  sha    TEXT NOT NULL,
  nombre TEXT NOT NULL,
  equipo TEXT NOT NULL,
  creado INTEGER NOT NULL
);

-- «ultimo»: {equipo, cuando, mojones} del último que soltó el turno.
CREATE TABLE IF NOT EXISTS meta (
  clave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);
