-- Base D1 «portal» del Portal en la nube (etapa 2: espejo de la carpeta de Intercambio).
-- Aplicar: npx wrangler d1 execute portal --remote --file=schema.sql   (solo CREATE IF NOT EXISTS)

-- Un archivo de la carpeta de Intercambio, tal como lo lee el Portal: ruta relativa a la carpeta
-- («publicado/requerimientos.json»), su contenido JSON como texto, la huella de ese texto y su mtime en ms.
CREATE TABLE IF NOT EXISTS archivos (
  ruta   TEXT PRIMARY KEY,
  sha    TEXT NOT NULL,
  m      INTEGER NOT NULL,
  d      TEXT NOT NULL,
  subido INTEGER NOT NULL
);

-- «revisado»: cuándo el PC revisó la carpeta por última vez (ISO 8601), aunque nada cambiara.
CREATE TABLE IF NOT EXISTS meta (
  clave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);

-- Etapa 3: lo que el Portal en la nube escribe, en cola hasta que el PC lo deja en la carpeta (nube.py bajar).
-- op 'poner' (d = el archivo: texto JSON o binario) o 'borrar' (recursivo = la carpeta de adjuntos entera).
-- Mientras espera, la fila de archivos de esa ruta lleva sha = 'nube-<id>': la subida del PC no la pisa ni la borra.
CREATE TABLE IF NOT EXISTS escritos (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  ruta      TEXT NOT NULL,
  op        TEXT NOT NULL,
  d         BLOB,
  tipo      TEXT,
  quien     TEXT,
  creado    INTEGER NOT NULL,
  aplicado  INTEGER,
  resultado TEXT
);
CREATE INDEX IF NOT EXISTS escritos_pendientes ON escritos (aplicado, id);
