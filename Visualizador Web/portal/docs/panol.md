# Pañol (`panol`, `js/panol.js`, `pn*`)

Pedido del usuario (2026-12-04): registrar la entrada y salida de herramientas y materiales del taller de forma
sencilla, y verlo en el Portal.

- **El Pañol es una herramienta aparte**, en Cloudflare (repo `Pañol QUEMPIN/` de Proyectos Claude): los maestros
  entran desde su celular con un PIN de 4 dígitos, sin cuenta M365, escanean el QR de cada producto y registran
  Salida (carro, con proyecto y plazo; 7 días por defecto) y Entrada. Lo que no tiene QR va a su buzón y se registra
  en el PC con Claude Code.
- **Aquí solo se mira.** El procesador (`Sistema Intercambio/panol.py`) copia el estado del Pañol a
  `publicado/panol.json` en cada vuelta; esta vista lo lee como las demás (también en el teléfono: `panol` está en
  `PARTES` de `resumen_movil.py` y en `GX.publicados`). No escribe nada: «Abrir el Pañol ↗» lleva a la página.
- **Cifras**: «Fuera del pañol», «Atrasadas» (pasó `vence`) y «En el inventario»; cada una filtra lo de abajo.
  Los días fuera y «atrasada» se calculan aquí con la fecha de hoy (el procesador no los publica, para no reescribir
  el archivo cada día).
- **Fuera**: agrupado por N° de la Planilla (vacío = «Uso en taller»), lo atrasado primero.
- **Inventario**: buscador y Todo / Herramientas / Materiales; cada producto dice si está en el pañol, fuera (con
  quién y en qué N°), su stock o «De baja».
- **Fotos y desglose** (2026-12-04, pedido del usuario): cada fila (inventario y lo que está fuera) lleva la miniatura
  de la primera foto, o el icono si no tiene. Un clic abre `#dlgPanol` (`pnDetalle`): las fotos en grande con sus
  miniaturas para cambiarlas, dónde está (con quién, N°, salida y vence), la ficha con lo que tenga datos (marca, modelo,
  serie, características, stock), sus movimientos y «Abrir en el Pañol ↗» (`url#código`, el mismo enlace del QR). Las
  fotos las baja el procesador a `publicado/panol-fotos/` (`panol.py`); `pnFoto` las lee de la carpeta conectada. En el
  teléfono (resumen o SharePoint) no hay fotos: el desglose lo dice y muestra lo demás.
- **Últimos movimientos**: los 40 más recientes, plegados.
- Aviso del buzón del Pañol (`buzonPendientes`) cuando hay casos esperando en el PC.

Pruebas: `tests/portal/test_portal_panol.py`.
- **En la página del proyecto** (2026-12-09): «Proyectos en ejecución» muestra, por N°, las herramientas fuera y los
  materiales que salieron (`ejPanolEl` en `ejecucion.js`, detalle en [ejecucion.md](ejecucion.md)).
