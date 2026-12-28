// Qué rutas de la carpeta de Intercambio puede escribir el Portal en la nube (etapa 3). Una sola regla para los dos
// Workers; Sistema Intercambio/nube.py lleva la misma (ESCRIBIBLES) y pruebas/rutas.test.mjs + tests/test_nube.py
// comparan las dos con los mismos casos (pruebas/rutas-casos.json).
//
// Son las que el Portal escribe hoy con la carpeta conectada:
//   buzon/<mensaje>.json                      un pedido a otra herramienta (nunca se reemplaza uno que ya está)
//   buzon/adjuntos/<id>/<archivo>             los archivos de un documento-cc, una rendición o una observación
//   publicado/accesos.json                    qué ve y edita cada persona (un administrador)
//   publicado/(presencia|uso-portal|ejecucion|avisos|notificaciones)/<navegador>.json
//   publicado/planificacion/<semana|lista|cierres|meses>/<navegador>.json

// Un nombre de archivo: lo que el Portal deja en un nombre (sus limpiadores solo quitan \ / : * ? " < > |), con tildes,
// «N°» o paréntesis («Rendición NB Diciembre 2026 1218-1530.pdf»); sin separadores, sin lo que Windows no acepta, sin
// caracteres de control (tampoco los invisibles que dan vuelta el texto: «x<U+202E>gpj.exe» se vería «xexe.jpg») y sin
// empezar con punto. sinTrucos() quita además «.», «..» y el punto o espacio final. La misma clase va en RUTA_VALIDA de
// sync.js y en nube.py.
const NOMBRE = '[^\\\\/:*?"<>|\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2066-\\u2069\\ufeff.][^\\\\/:*?"<>|\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2066-\\u2069\\ufeff]{0,150}';
export const ESCRIBIBLES = [
  new RegExp(`^buzon/${NOMBRE}\\.json$`),
  new RegExp(`^buzon/adjuntos/[A-Za-z0-9_\\-]{1,64}/${NOMBRE}$`),
  /^publicado\/accesos\.json$/,
  new RegExp(`^publicado/(presencia|uso-portal|ejecucion|avisos|notificaciones)/${NOMBRE}\\.json$`),
  new RegExp(`^publicado/planificacion/[A-Za-z0-9_\\-]{1,32}/${NOMBRE}\\.json$`),
];
// Lo que se puede borrar: un mensaje del buzón (el Portal retira un pedido que todavía espera) y la carpeta de
// adjuntos de ese mensaje.
export const BORRABLES = [
  new RegExp(`^buzon/${NOMBRE}\\.json$`),
  /^buzon\/adjuntos\/[A-Za-z0-9_\-]{1,64}$/,
];

const sinTrucos = (ruta) => typeof ruta === 'string' && ruta.length <= 260 &&
  !ruta.split('/').some((p) => p === '' || p === '.' || p === '..' || p.endsWith('.') || p.endsWith(' '));

export const escribible = (ruta) => sinTrucos(ruta) && ESCRIBIBLES.some((r) => r.test(ruta));
export const borrable = (ruta) => sinTrucos(ruta) && BORRABLES.some((r) => r.test(ruta));
export const esJson = (ruta) => /\.json$/i.test(ruta);
