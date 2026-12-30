-- Base D1 «portal» del Portal en la nube (etapa 2: espejo de la carpeta de Intercambio).
-- Aplicar: npx wrangler d1 execute portal --remote --file=schema.sql   (se puede repetir)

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

-- Índice por partes (2026-12-30): qué ruta cambió y en qué orden. Una fila por ruta, siempre la de su último cambio
-- (n solo crece); una ruta que ya no está en archivos es una que se quitó. La llenan los disparadores, así ninguna
-- escritura se la salta. El Portal pide «lo cambiado desde n» y el Worker lee solo esas filas, no la tabla entera.
CREATE TABLE IF NOT EXISTS cambios (
  n    INTEGER PRIMARY KEY AUTOINCREMENT,
  ruta TEXT NOT NULL UNIQUE
);
CREATE TRIGGER IF NOT EXISTS archivos_pone AFTER INSERT ON archivos BEGIN
  DELETE FROM cambios WHERE ruta = NEW.ruta;
  INSERT INTO cambios (ruta) VALUES (NEW.ruta);
END;
CREATE TRIGGER IF NOT EXISTS archivos_cambia AFTER UPDATE ON archivos BEGIN
  DELETE FROM cambios WHERE ruta = NEW.ruta;
  INSERT INTO cambios (ruta) VALUES (NEW.ruta);
END;
CREATE TRIGGER IF NOT EXISTS archivos_quita AFTER DELETE ON archivos BEGIN
  DELETE FROM cambios WHERE ruta = OLD.ruta;
  INSERT INTO cambios (ruta) VALUES (OLD.ruta);
END;
INSERT INTO cambios (ruta) SELECT ruta FROM archivos WHERE ruta NOT IN (SELECT ruta FROM cambios);

-- Lo de publicado/ que alguna vez escribió la nube (el PC no lo borra de allá aunque no lo suba). Aparte de la cola,
-- que se limpia: lo aplicado se borra a los 3 días (sync.js); lo rechazado se queda, con su motivo.
CREATE TABLE IF NOT EXISTS propias (ruta TEXT PRIMARY KEY);
CREATE TRIGGER IF NOT EXISTS escritos_propias AFTER INSERT ON escritos
WHEN NEW.op = 'poner' AND substr(NEW.ruta, 1, 10) = 'publicado/' BEGIN
  INSERT INTO propias (ruta) SELECT NEW.ruta WHERE NOT EXISTS (SELECT 1 FROM propias WHERE ruta = NEW.ruta);
END;
INSERT INTO propias (ruta) SELECT DISTINCT ruta FROM escritos
  WHERE op = 'poner' AND substr(ruta, 1, 10) = 'publicado/' AND ruta NOT IN (SELECT ruta FROM propias);
