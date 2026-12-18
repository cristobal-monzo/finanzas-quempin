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
