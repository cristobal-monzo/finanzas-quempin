# Portal QUEMPIN en Cloudflare (nube)

Migración en paralelo del Portal. El equipo sigue en GitHub Pages; esto lo ve solo el
usuario hasta el cambio. Plan completo: `Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md`
(en la carpeta Proyectos Claude).

## Estado

| Etapa | Estado |
|---|---|
| 0. Worker cerrado con Access, solo el usuario | En línea 2026-12-18 (Access: All traffic, regla «Cloudflare account») |
| 1. Mismo sitio: cada ruta se trae de GitHub Pages tal cual | En línea 2026-12-18 (direcciones de vuelta en Entra agregadas) |
| 2. Espejo de datos: el PC sube a D1, el Portal lee de ahí (solo lectura) | En línea 2026-12-18 |
| 3. Escritura: el Portal en la nube guarda, el PC lo baja a la carpeta | En línea 2026-12-28 |
| 4. Uso real (solo el usuario, 2–3 semanas) | En curso desde 2026-12-28: lista de paridad abajo |

Dirección: <https://portal-quempin.panol-quempin.workers.dev> (`/` lleva a `/finanzas-quempin/portal/`).

## Etapa 1: cómo funciona

`src/worker.js` (`desdeGitHub`) trae `https://cristobal-monzo.github.io<ruta>` con la misma ruta, así el Portal, los
tableros, el Formulador y la Calculadora quedan en un solo origen y los marcos y el `localStorage` funcionan como en
GitHub. No se publica nada dos veces: lo que se publica en GitHub aparece aquí al instante. A GitHub solo le llegan
`Accept`, `Accept-Language`, `If-None-Match`, `If-Modified-Since`, `Range` y `User-Agent` (nunca la cookie ni el JWT de
Access); vuelve sin `Set-Cookie` y con `Cache-Control: private, no-cache`. Una redirección de GitHub vuelve relativa.

## Etapa 2: los datos

```
PC (tarea del procesador, cada 5 min)                 Cloudflare
Sistema Intercambio/nube.py subir  ──x-clave-sync──▶  portal-quempin-sync (src/sync.js, sin Access)
                                                           │  D1 «portal»: archivos(ruta, sha, m, d), meta(revisado)
Portal en el navegador  ◀──/api/datos/* (Access)────  portal-quempin (src/worker.js, api())
```

- `nube.py` lleva **lo mismo que el resumen del teléfono** (usa `resumen_movil.PARTES` y `armar_parte`), archivo por
  archivo y sin cifrar. Solo sube lo que cambió (huella del texto) y borra lo que ya no está; deja la hora de revisión
  como máximo cada 15 min si nada cambió. La primera subida (154 archivos, 2,3 MB) tardó 35 s; después, un pedido.
  Log: `logs/nube_AAAA-MM.log`. Sin clave o sin red no falla la tarea del procesador.
- La CLAVE_SYNC vive solo en `%LOCALAPPDATA%\QUEMPIN\nube-portal.json`. `py -3.14 "Sistema Intercambio/nube.py"
  configurar` la crea (si falta) y la carga en el Worker sin imprimirla.
- El Portal (`portal/js/resumen.js`, `nbAbrir`) en una dirección `*.workers.dev` baja el índice y solo los archivos que
  cambiaron (lotes de 40), y arma la misma carpeta de mentira del teléfono: franja «Solo lectura · nube, datos de las
  HH:MM». No pide la contraseña de los tableros para los datos (los tableros dentro sí, todavía).
- El Worker no interpreta el JSON de los archivos (el plan gratis da 10 ms de CPU por pedido): lo pega tal cual.
- Base: `npx wrangler d1 execute portal --remote --file=schema.sql`. Publicar la puerta:
  `npx wrangler deploy --config wrangler.sync.toml`.

## Etapa 3: guardar desde la nube

```
Portal en la nube ──PUT/DELETE /api/archivo (Access)──▶ portal-quempin: valida la ruta (src/rutas.js) y el JSON
                                                        → escritos (la cola) + archivos (sha «nube-<id>», se ve al tiro)
PC: nube.py subir ──GET /sync/escritos, /sync/escrito──▶ la deja en la carpeta (ESCRIBIBLES, la misma regla)
                  ──POST /sync/aplicados──────────────▶ la cola la suelta; la fila pasa a «aplicado»
                  ──luego la subida de siempre──────────▶ la fila queda igual a la carpeta
```

- **Qué se guarda** (`src/rutas.js`; la copia de Python en `nube.py`, las dos con `pruebas/rutas-casos.json`): mensajes
  y adjuntos del buzón, `publicado/accesos.json` y los archivos por navegador de presencia, uso, ejecución y
  planificación. Lo demás responde 403. Un JSON roto, 400; más de 1,9 MB, 413 (D1: 2 MB por fila).
- **En la carpeta**: un mensaje o adjunto del buzón nunca reemplaza uno que ya está; un archivo de `publicado/` se
  reemplaza con escritura atómica. Si algo falla al escribir, se detiene y lo demás espera: un mensaje nunca llega
  antes que sus adjuntos. Lo rechazado queda en la cola con el motivo y en `logs/nube_AAAA-MM.log`.
- **Mientras espera**, la subida del PC no pisa ni borra esa fila (`WHERE sha NOT LIKE 'nube-%'`), y lo de `publicado/`
  que escribió la nube y el resumen no lleva (presencia, uso) no se borra de allá (`propias`).
- **El Portal** (`portal/js/resumen.js`, `nbCarpetaRW`) en `*.workers.dev` usa una carpeta que lee y guarda, como la de
  SharePoint (`gxCarpetaRW`): `rcEscribe()` es verdadero y no hay franja de solo lectura. Revisa el índice como máximo
  cada 10 s; con la marca de cambio (`meta.cambio`) el Worker contesta «igual» leyendo una sola fila (D1 gratis: 5
  millones de filas leídas al día; recorrer las ~155 cada 10 s con el equipo entero no alcanzaría).
- **Lo que no es JSON** (fotos del Pañol, imágenes de «Revisar documentos», copias y PDF de rendiciones): la nube no
  lo guarda. En la nube el Portal lo baja de la carpeta en SharePoint con la cuenta Microsoft 365 (`nbPorSharepoint()`
  y `gxBajarRuta`, `portal/js/resumen.js` y `graph.js`); sin la cuenta, lo dice. Un adjunto que el Portal sube sí va
  a la cola y llega a la carpeta.
- **Desde la etapa 4 también suben** (`EXTRA` y `procesado/` de `nube.py`): los precios de referencia, el resumen de uso,
  la lista de revisión del CC, la presencia de todos y lo que el procesador atendió este mes y los 2 anteriores
  (`procesado/AAAA-MM/`, sin los mensajes de más de 64 KB): Requerimientos, Rendiciones y Observaciones dicen con eso
  «se guardó», «no se pudo» o la respuesta. 660 archivos en total (medido el 2026-12-28; el mayor, los precios, 710 KB).
- **Nombres**: una sola clase para el nombre del archivo en `src/rutas.js` (lo que guarda la nube), `RUTA_VALIDA` de
  `src/sync.js` (lo que sube el PC) y `nube.py` (`_NOMBRE`, `SUBIBLE`): tildes, «N°», paréntesis (el PDF «Rendición NB
  Diciembre 2026 1218-1530.pdf», una copia «… (2).json» de OneDrive), sin `\ / : * ? " < > |`, sin caracteres de
  control ni los invisibles que dan vuelta el texto (`x<U+202E>gpj.exe` se vería `xexe.jpg`), sin punto inicial. Lo que la
  puerta rechaza (400) se anota y se salta: no corta la vuelta.
- **Índice por partes (2026-12-30, capacidad para el equipo entero)**: la tabla `cambios` guarda el orden de los cambios
  (una fila por ruta, la llenan disparadores de `schema.sql`). El Portal manda `desde` y `n` (hasta dónde leyó) y el Worker
  contesta solo lo que cambió después y lo que se quitó (`parcial`, `quitados`); sin `n`, o con uno que la base no dio, va
  el índice completo. Antes, cada cambio hacía leer las ~700 filas a cada navegador (D1 gratis: 5 millones al día).
- **La cola se limpia**: lo aplicado se borra de `escritos` a los 3 días (ya está en la carpeta); lo rechazado se queda. Lo
  que la nube escribió en `publicado/` se recuerda aparte, en la tabla `propias`.
- Pruebas: `pruebas/escritos.test.mjs`, `tests/portal/test_portal_nube.py`, `Sistema Intercambio/tests/test_nube.py` y la
  de punta a punta `tests/test_nube_integracion.py` (los dos Workers en Node sobre `pruebas/d1.mjs` y `nube.py` por HTTP).

## Etapa 4: uso real y paridad

**La suite del Portal corre contra los dos**: `QUEMPIN_PORTAL_NUBE=1 py -3.14 -m pytest "Visualizador Web/tests/portal"`
corre cada prueba que conecta la carpeta con el Portal «en la nube» (`JS_NUBE_EN_LA_CARPETA` en
`tests/portal/portal_comun.py`: un Worker de mentira dentro de la página que imita al de verdad sobre la misma carpeta
de prueba, con las reglas de `src/rutas.js`). Sin la variable, la suite corre como siempre. Lo que falla solo en la
nube es una diferencia: se arregla o se anota abajo. El CI la corre en las dos formas (`portal` y `portal-nube`), y
`tests/portal/test_portal_nube.py` (siempre) prueba lo que la revisión del 2026-12-28 arregló: Observaciones y los
errores automáticos por la nube, Conexiones, nombres con tildes y una lectura que se cruza con un guardado
(`nbTraer`: una sola lectura a la vez; la que se cruzó con un guardado de este navegador no se aplica).

**Diferencias que se aceptan** (no son errores):

| Qué | En GitHub (carpeta) | En la nube |
|---|---|---|
| Lo que cambia otra persona | Lo trae OneDrive (segundos a minutos) | Llega en la vuelta siguiente del PC (cada 5 min) |
| Lo que guardas tú | En la carpeta al tiro | Se ve al tiro en la nube; en la carpeta, en la vuelta siguiente |
| «Actualizar datos» del Recorrido | Espera la vuelta del procesador | Igual, más la vuelta de la nube (hasta ~5 min más) |
| Fotos del Pañol, imágenes de «Revisar documentos», copias y PDF de rendiciones | De la carpeta | De SharePoint, con la cuenta Microsoft 365 |
| Conexiones | «Conectada» (la carpeta) | «Nube»; la carpeta solo hace falta para abrir el Excel de cada oferta |
| Permiso de la carpeta | El navegador lo pide | No hay: guarda el Worker (con Access) |
| El PC apagado | Lo de los demás llega por OneDrive | La nube no se pone al día hasta que el PC vuelve |

**Lista de paridad** (la marca el usuario usando solo la nube; cada fila, igual que en GitHub):

- [ ] Inicio: las herramientas y la semana
- [ ] Recorrido: tarjetas, filtros, «Actualizar datos»
- [ ] Requerimientos: ver, ingresar uno nuevo (llega al Excel), editar, eliminar
- [ ] Planificación semanal y Meses: asignar, mover, ausencias, vehículos; lo ve otra persona en GitHub
- [ ] Proyectos en ejecución: página del proyecto, anotar una compra (sugiere precios), mano de obra, presupuesto
- [ ] Rendiciones: armar una, enviar, pagar con comprobante
- [ ] Notificaciones: la campana, un aviso al equipo
- [ ] Observaciones: reportar una; llega a `/Observaciones_Portal`
- [ ] Pañol (sin fotos), Oportunidades, Uso del Portal, Accesos del equipo
- [ ] Los tableros, el Formulador y la Calculadora abren dentro
- [ ] El teléfono: entrar y guardar algo

Si algo no funciona: repórtalo con «Observaciones» del Portal en la nube (llega igual al buzón) o dile a Claude.
Revisar: `logs/nube_AAAA-MM.log` y la cola (`npx wrangler d1 execute portal --remote --command "SELECT id, ruta,
op, aplicado, resultado FROM escritos ORDER BY id DESC LIMIT 20"`).

**Microsoft 365**: el Portal pide entrar con la cuenta (`cuenta.js`), que vuelve a
`<origen>/finanzas-quempin/portal/`. Esa dirección tiene que estar en la app «Portal QUEMPIN» de Entra, plataforma
**Single-page application** (la misma lista donde están las de github.io), o Microsoft responde «redirect_uri no
coincide»:

    https://portal-quempin.panol-quempin.workers.dev/finanzas-quempin/portal/
    https://portal-quempin.panol-quempin.workers.dev/formulacion-proyectos-quempin/

## Cómo está cerrado

El Worker **no muestra nada** si el pedido no trae el JWT de Cloudflare Access firmado por el
equipo (`TEAM_DOMAIN`) para esta aplicación (`POLICY_AUD`). Sin esos dos secretos responde 403
a todo. Dos candados: Access en el borde y la revisión del JWT en el código
(`src/worker.js`, `validarAccess`).

## Pasos del usuario: cerrar el acceso (una vez, ~5 min)

1. Entra a <https://dash.cloudflare.com> con tu cuenta (la misma del Pañol).
2. **Workers & Pages → `portal-quempin` → Settings → Domains & Routes**.
3. En la fila **workers.dev**, botón **Enable Cloudflare Access**. Si pide crear Zero Trust
   o un nombre de equipo, elige el plan **Free** (hasta 50 usuarios; puede pedir una tarjeta
   aunque cobre $0) y un nombre de equipo, por ejemplo `quempin`.
4. En **Manage Cloudflare Access**, deja **solo tu correo** (`…@quempin.cl`).
5. La ventana muestra dos datos: el **AUD tag** y el **team domain**. Cópialos y pásaselos a
   Claude, o cárgalos tú desde esta carpeta:

   ```
   npx wrangler secret put TEAM_DOMAIN     # ej. quempin.cloudflareaccess.com
   npx wrangler secret put POLICY_AUD      # el AUD tag
   ```

   No son contraseñas, pero no van en git.
6. Abre `https://portal-quempin.<tu-subdominio>.workers.dev`: pide tu correo, llega un código,
   y la página dice «Entraste como …». En una ventana privada sin entrar: debe pedir el código.

## Probar y publicar

```
npm install          # una vez
npm run pruebas      # node --test; también corre en pytest (tests/test_nube_worker.py)
npm run publicar     # pruebas + wrangler deploy
npx wrangler deploy --config wrangler.sync.toml      # la puerta del PC
```

**Si cambia `schema.sql`**: primero la base (`npx wrangler d1 execute portal --remote --file=schema.sql`, se puede repetir),
después los Workers. La cuenta va fija en los dos `wrangler*.toml` (`account_id`).

**Orden** cuando cambia una regla compartida (`rutas.js`, `RUTA_VALIDA`): primero los dos Workers, después el merge a
`master`. `nube.py` corre desde la carpeta principal cada 5 minutos y sube con la regla nueva apenas entra.

## Lo que vive solo en el navegador (inventario 2026-12-18, para la etapa 5)

El `localStorage` y el IndexedDB son por origen: en la dirección nueva parten vacíos. Lo que
hay que llevar con la página «Llevar mis datos»:

- **Formulador: los proyectos** (`qpn.formulacion.proyectos.v1`, `…config.v1`, `…oferta.v1`,
  `…compartida.v1`, `…iniciales`, `quempin_fp_*`). Los proyectos viven en el navegador de cada
  persona: **es lo más delicado**.
- Portal: lo pendiente de guardar (`quempin_portal_*_pendiente`), `quempin_portal_dispositivo`,
  pestañas, menú, conexiones, `quempin_portal_graph`.
- Comunes: `quempin_usuario`, `quempin_viz_clave` (la clave del candado), `quempin_cuenta*`, temas.
- IndexedDB: `qpn-intercambio` (carpeta conectada: se conecta otra vez), `qpn-graph` (caché),
  `qpn-rendiciones` (borradores de rendiciones: hay que llevarlos).
