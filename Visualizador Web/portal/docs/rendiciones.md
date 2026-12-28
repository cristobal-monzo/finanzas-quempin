# Portal — Rendiciones

Detalle de referencia: léelo solo al tocar esta parte. Las reglas generales están en `../CLAUDE.md`.

Pedido del usuario (2026-11-18): rendir vales, recuperaciones de gastos y caja chica. Se suben las fotos o PDF de las
boletas y facturas, se leen solas al subirlas, se corrigen en una tabla y el resultado es un PDF: el resumen con la
estética de los informes QUEMPIN y una página por documento con su foto. Cada documento lleva su proyecto (una rendición
puede juntar gastos de varios) y la rendición se envía al Centro de Costos.

## Dónde está

- Herramienta `rendiciones` del registro (`tipo: vista`, grupo `controlar`), sección `#vistaRendir`, funciones `rd*`,
  estado `rd`, diálogos `#dlgRdDoc` (ver la foto, girar, volver a leer) y `#dlgRdLector` (lector con IA).
- `rdAlMostrar` (desde `abrir`) y `rdAlRecorrido` (desde el `.then` de `rcCargar`) cargan la lista de proyectos.
- Pruebas: `tests/portal/test_portal_rendiciones.py`. El lector de texto se prueba solo con `window.QRendiciones.interpretar`.

## Cómo lee

1. **PDF electrónico**: pdf.js saca el texto (no hay OCR). Se guardan hasta `RD_MAX_PAGINAS` páginas como imagen.
2. **Foto**: con el lector con IA configurado, la foto va al Worker (`lector-rendiciones/`); si falla, avisa una vez y
   sigue en el navegador. Sin él, Tesseract (`spa`) lee la foto **original** (no la copia achicada que se guarda) con un
   tope de 6 MP (`area`): una boleta larga y angosta no se achica por su largo. Si la confianza es menor que 45, prueba
   la foto girada.
3. `rdInterpretar(texto, {fuente, confianza, hoy})` saca tipo, N°, fecha, proveedor, RUT, detalle y valor. Lo dudoso va a
   `dudas` y se pinta en naranjo:
   - RUT con módulo 11; nunca el de QUEMPIN; se prefiere el de una empresa (≥ 50 millones).
   - Fecha solo dentro de los últimos 400 días; un año imposible se corrige y queda en duda.
   - Valor: el total que cuadra con neto + IVA (+ exento); si no cuadra, el total más probable, en duda.
   - Proveedor: una línea con SpA/Ltda./S.A. (al menos 4 letras sin el sufijo) o una marca conocida (`MARCAS`).
   - Detalle por palabras clave (`REGLAS`), de la lista `RD_DETALLES`.
4. Las librerías (Tesseract.js 5.1.1, pdf.js 3.11.174, jsPDF 2.5.1) se bajan del CDN solo al usarlas (`rdLib`).

La lectura en el navegador acierta bien con boletas y vouchers nítidos y se equivoca con papel arrugado o fotos oscuras:
por eso cada dato dudoso queda en naranjo y el envío con datos en naranjo pide un segundo clic.

## Lo que guarda

- El borrador vive en IndexedDB `qpn-rendiciones` (almacén `borrador`, clave `actual`), con los archivos: sigue ahí al
  volver a abrir el Portal. «Nueva rendición» pide un segundo toque si no se envió ni se descargó.
- `quempin_portal_rendiciones_lector` (dirección y clave del lector con IA) y `quempin_portal_rendiciones_deudor`.
- Número de la rendición («N° de rendición» en la pantalla, «N° documento» en el PDF): `R-AAAAMMDD-HHMM-<usuario>`, se genera
  solo (pedido del usuario, 2026-12-09, `rdNumeroNuevo`). Se renueva al subir el primer documento (un borrador vacío pudo
  abrirse días antes), con «Generar» y si la casilla queda vacía; antes del PDF y del envío nunca falta (`rdNumeroAsegurar`).
  Escrito a mano (`cab.numeroAMano`) o en una corrección, no se toca.

## Los menús (2026-12-09)

Pedido del usuario: «los menús desplegables con buen formato». La lista del sistema de un `<datalist>` no se puede pintar
(gris, angosta, cortaba el nombre del proyecto). Proyecto, Detalle, la persona y «Proyecto para todos» usan `rdCombo(casilla,
fuente)`: una lista propia (`#rdComboLista`, popover) con la paleta del Portal, más ancha que la casilla, que filtra sin tildes
(el proyecto también por su N°) y se maneja con ↑ ↓ Enter Esc. Elegir escribe el valor y dispara `input` y `change`: la casilla
sigue con sus eventos de siempre. Dentro de un diálogo modal la lista va dentro de él (si no, el diálogo la deja inerte). Los
`<datalist>` quedan solo como depósito de las opciones. El Tipo sigue siendo un `<select>`, con la flecha y la lista de los
tableros (`appearance: base-select`).

## El PDF

jsPDF, carta, en mm (`rdGenerarPdf`): cabecera con el logo (`../marca/logo.png`, que `publicar.py` copia) y la línea
naranja; ficha del deudor; tres cifras (total, documentos, saldo); la tabla; totales; «Distribución por proyecto»;
firmas «Firma Deudor» y «Firma Director Proyecto»; una página por documento con la foto girada y ajustada. Nombre (pedido del usuario,
2026-12-18): `Rendición <iniciales> <mes> <código>.pdf` (`rdNombrePdf`), p. ej. «Rendición NB Noviembre 2026 1118-1000.pdf»;
las iniciales salen del nombre del deudor (sin tildes ni «de», «la»...); el mes es el período (o el mes actual) y el código corto es el N° `R-AAAAMMDD-HHMM-XX` como `MMDD-HHMM`. Se descarga también en el celular, sin la carpeta del equipo.

## Envío al Centro de Costos

- Con la carpeta de Intercambio conectada (Chrome o Edge de escritorio), como «Subir documentos»; sin ella (el celular,
  Safari), por SharePoint con la cuenta Microsoft 365 (abajo, «Desde el celular»).
- Un mensaje `documento-cc` por carpeta, con `rendicion` (id común, N°, tipo, deudor, total, cantidad y los datos de cada
  documento). Archivo: `<N° rendición> - <n> <Tipo> <N°><ext>`. Esquema: `Sistema Intercambio/esquemas/mensajes/documento-cc.json`.
- **Envío a medias** (rendición de LC, 2026-12-28): si un proyecto falla, los ya enviados quedan en `cab.parcial` y el botón dice
  «Enviar lo que falta»: manda solo el resto, con el mismo id (el procesador junta todo en un registro). Cada archivo se copia
  en memoria al agregarlo; si aun así no se lee, viaja la imagen que ya tiene el Portal (`rdArchivoParaCC`).
- El procesador (`documentos_cc.py`) copia los archivos a «Facturas y Boletas/<país>/<carpeta>/» y publica
  `rendiciones.json`. `driver.py status` del Centro de Costos muestra esos datos para el Paso 2, y la skill los usa tal cual.
- «Rendiciones enviadas» lee lo publicado y lo que espera en el buzón (`rdLeerEnvios`).

## Enviar rendición: registro y correo (2026-11-18)

Pedido del usuario: «Enviar rendición» la guarda en un registro de rendiciones y envía un correo automático, muy
ejecutivo, con el monto total, el período (del documento más antiguo al más reciente) y la persona con nombre y apellido.

- **Persona**: el campo lleva por defecto el nombre de quien usa el portal (`nombres` del registro: NB, ES, CM, LC, MP,
  EV, RL) y ofrece los demás. Sin nombre y apellido no se envía.
- **Registro**: `publicado/rendiciones.json` (todas, la más reciente primero). El panel «Registro de rendiciones» lo junta
  con lo que espera en el buzón (`rdRegistro`): «En camino», «Correo pendiente», «Correo enviado» o «No se pudo».
- **Correo**: el procesador (`Sistema Intercambio/correo_rendiciones.py`, paso `correo-rendiciones`) lo entrega a Outlook
  del PC donde corre, a los destinatarios de `rendiciones_destinatarios.json` (gitignoreado, junto al módulo). Sale una
  vez por rendición, cuando llegaron todos sus documentos (o a las 2 horas, con lo que llegó). Si ese PC está apagado,
  sale en su primera vuelta al encenderse. `py -3.14 correo_rendiciones.py vista` escribe el próximo como `.html`.
- **Vista previa y confirmación** (pedido del usuario, 2026-11-25): «Enviar rendición» arma el PDF y abre `#dlgRdCorreo`
  con el correo tal como saldrá (Para, Asunto, el PDF adjunto, que se abre con un clic, y el cuerpo). Nada llega al
  buzón hasta «Enviar»; «Volver» o cerrar no envían nada. El cuerpo lo arma `rdCorreoArmar`, copia de `armar()` de
  `correo_rendiciones.py`: si cambias una, cambia la otra (`_rd_correo_igual` en la prueba compara las dos). «Para» muestra
  los destinatarios del último correo del registro; el Portal no lee `rendiciones_destinatarios.json`.
- **Siempre con el PDF adjunto** (pedido del usuario, 2026-11-18: «para la revisión de Nicolás y de Gonzalo»):
  «Enviar rendición» arma el PDF (`rdGenerarPdf({ datos: true })`) y lo manda en `rendicion.pdf` del primer mensaje,
  aparte de los documentos (no se copia a la carpeta del proyecto). El procesador lo deja en
  `publicado/rendiciones/<N°>.pdf` y lo anota en `pdf` del registro; el panel lo abre con «Ver PDF». En el
  correo va con el mismo nombre legible (`nombre_adjunto()` de `correo_rendiciones.py`, gemela de `rdNombrePdf`). Si el PDF no se
  puede armar, el Portal no envía; si no llega, el correo no sale y a las 2 horas el paso falla en `estado.json`. El
  script de Outlook también se niega si un adjunto falta.

## El pago de una rendición (2026-12-09)

Pedido del usuario: registrar formalmente el pago de las rendiciones, y poder editar las que aún no se pagan. Decidió que
**solo los revisores** registran el pago y que editar = **corregir y reenviar como versión nueva** (ver «Editar»).

- **Quién**: `revisoresRendiciones` del registro (hoy `["NB", "CM"]`; CM desde el 2026-12-18) = `documentos_cc.REVISORES_PAGO`; lo compara
  `test_los_revisores_del_portal_son_los_que_el_procesador_acepta`. El Portal solo esconde los botones: quien manda es el
  procesador, que rechaza el pago de otro usuario. Gonzalo Carroza recibe las rendiciones pero aún no tiene usuario en el
  Portal: cuando lo tenga, se agrega a las dos listas.
- **Cómo** (hasta el 2026-12-18; hoy es «Marcar pagada sin aviso», ver abajo): «Registrar pago» abría `#dlgRdPago` (fecha, por defecto hoy, y N° de transferencia
  opcional) y deja un mensaje `pago-rendicion` en el buzón (`rdEnviarPago`; con carpeta o por SharePoint, como el envío).
  El procesador (`documentos_cc.atender_pagos`) anota `pago {fecha, referencia, usuario, registrado}` en `rendiciones.json`.
  Mientras llega se ve «Pago en camino» (`rd.pagosPend`); después, «Pagada» con su fecha.
- **Anular**: «Anular pago» (`anula: true`) quita el pago por si el revisor se equivocó. Pagar dos veces deja el primer pago.

### Pagar rendiciones: comprobante y aviso por correo (2026-12-18)

Pedido del usuario: una sección para pagar, solo para NB y CM, donde se arrastra o pega el pantallazo del comprobante de
transferencia y «Enviar» avisa el pago por correo; las rendiciones antiguas se marcan pagadas sin aviso.

- **Dónde**: tarjeta `#rdPagarC` sobre el registro (`rdPintarPagar`, la llama `rdPintarEnvios`). Se ve solo si
  `rdEsRevisor()` y hay vía para escribir (`rdModo()`: carpeta o SharePoint, también en el teléfono). Lista las publicadas
  sin pago, sin pago en camino y no reemplazadas (`rdPorPagar`). El botón «Registrar pago» del registro ya no existe;
  «Anular pago» sigue ahí.
- **Comprobante** (`rd.pg`): se arrastra a `#rdPgZona`, se elige o se pega (Ctrl V; `paste` en `document` con la sección
  a la vista y sin diálogo abierto). PNG, JPG y PDF van tal cual; otra imagen se pasa a PNG (`rdPgComprobante`).
- **Avisar a** (`#rdPgPara`): se propone el correo de quien rindió: la persona del registro (`nombres`) con el nombre del
  deudor o, si no es de nadie, quien la envió; su cuenta sale de `acc.datos.cuentas` (los accesos del equipo). Se puede
  cambiar a mano. «Enviar» exige comprobante, fecha y correo (`rdPgFalta`).
- **Mensaje**: el mismo `pago-rendicion` (`rdEnviarPago`) con `comprobante {nombre, bytes, sha256}` (el archivo va antes
  en `buzon/adjuntos/<id>/`) y `aviso {para}`. `documentos_cc.atender_pagos` espera el adjunto como los de
  documento-cc, lo copia a `publicado/rendiciones/<N°>/comprobante-pago.<ext>` (`guardar_comprobante`) y anota
  `pago.comprobante` y `pago.aviso`.
- **Correo**: `correo_rendiciones.ejecutar` envía «Rendición pagada …» (`armar_pago`) a `aviso.para` más los destinatarios
  de siempre, con el comprobante adjunto («Comprobante de pago <iniciales> <código>.png»). Una vez por pago (`pagos` del
  registro local) y deja `aviso.fecha/estado/enviadoA` en `rendiciones.json`. Sin el comprobante no sale y el paso queda
  con error. El registro del Portal muestra «Aviso por enviar a …» / «Aviso enviado a …» y «Ver comprobante».
- **Sin aviso** (`#rdPgSinAviso` → `#dlgRdPago`, «Marcar pagada»): para las antiguas; el mensaje va sin `comprobante` ni
  `aviso` y no sale correo.

### Editar una rendición que aún no se paga

«Editar» aparece en cada fila del registro (a cualquiera que pueda escribir) mientras la rendición no esté pagada, ni con
un pago en camino, ni reemplazada, y tenga la copia de cada documento (`rdPuedeEditar`).

- **Las fotos**: tras procesar un envío, los adjuntos se borran y las fotos quedan solo en la carpeta del proyecto del Centro
  de Costos, que el Portal no ve. Por eso el procesador deja una copia de cada documento en
  `publicado/rendiciones/<N°>/` (`documentos_cc.guardar_copias`, campo `copia` de cada documento) y, para las rendiciones
  anteriores, las copia desde la carpeta del Centro de Costos (`completar_copias`, una vez por archivo). Es una copia más de
  documentos que ya viven en esa biblioteca. No se borran al pagar.
- **Cómo**: `rdEditar` baja esas copias (`rdBajarPublicado`: carpeta o SharePoint), arma el borrador con los datos ya
  revisados (`soloImagen`: no se vuelve a leer, solo se arma la imagen) y marca `cab.reemplaza = {id, numero}`. Aparece la
  franja «Corrigiendo la rendición …» con «Cancelar la corrección». Se corrige y se envía como cualquier rendición: número
  nuevo, PDF nuevo y el mismo correo con el aviso «Rendición corregida … reemplaza a la rendición R-…» (asunto y cuerpo
  también en `rdCorreoArmar`).
- **El procesador** (`documentos_cc.publicar_rendicion`): la nueva lleva `reemplaza` y la anterior queda con `reemplazada`
  (se ve «Reemplazada» y ya no se edita ni se paga). Si la anterior ya está pagada, o ya la reemplazó otra versión, rechaza
  el envío (`_no_se_puede_reemplazar`): carrera entre un pago y una edición.
- **Centro de Costos**: `/Registro_Centro_de_Costos` ignora las rendiciones `reemplazada` (`rendiciones_publicadas` del
  `driver.py`). Un documento que se quitó en la versión corregida **sigue en la carpeta del proyecto**, ahora sin datos de
  rendición: hay que borrarlo a mano. Si la rendición anterior ya se había registrado en el Excel del Centro de Costos, la
  corrección no cambia ese registro: se corrige allá a mano.

## Datos en naranjo y varias boletas en una foto (2026-11-24)

- **«Están bien»** (`rdConfirmar`): bajo la lectura, si hay datos en naranjo ya escritos, los da por buenos sin cambiarlos.
  Lo vacío sigue en naranjo: hay que llenarlo.
- **«+» Otra boleta de esta foto** (`rdOtra`): una fila nueva justo debajo, con la misma imagen y archivo, y tipo, fecha,
  proveedor, detalle y proyecto copiados; N° y valor quedan por llenar. No se vuelve a leer. Al enviar, cada fila lleva
  su copia del archivo al Centro de Costos, y el PDF muestra la foto en cada documento.

## Lector con IA

`lector-rendiciones/`: Cloudflare Worker con el SDK de Anthropic. Instalación, costo y cuidados en su `LEEME.md`. Necesita
una clave de API de Anthropic y una cuenta de Cloudflare; ninguna clave llega al Portal ni al repositorio.

## Desde el celular: SharePoint y el escáner (2026-12-04)

Pedido del usuario: «que se puedan subir las rendiciones desde la versión celular; que se pueda abrir la cámara o
idealmente el scanner de documentos del teléfono desde la página». Eligió enviar por SharePoint con la cuenta
Microsoft 365 y la cámara con recorte automático.

- **Envío** (`rdModo`, `rdEscritor`): sin la carpeta, los adjuntos y el mensaje `documento-cc` van con `gxSubir`
  (`js/graph.js`) a la misma carpeta de Intercambio en SharePoint: mismo protocolo, mismas rutas, y el procesador los
  atiende igual cuando OneDrive los baja a su PC. Rendiciones aparece entonces en el Inicio, el menú y el buscador del
  teléfono (`iniApagada`), aunque el resto siga en solo lectura. La lista de proyectos sale del resumen del teléfono,
  que desde ahora lleva `centro-costos-carpetas.json` y `rendiciones.json` (`resumen_movil.py`, `GX.publicados`).
- **Permiso**: `Files.ReadWrite.All`, una vez por persona («Dar permiso en Microsoft», `#rdPermiso`; `rd.permiso`).
  Si la empresa no deja que cada persona lo acepte, Microsoft pide un administrador.
- **«Ver PDF»** del registro en el teléfono: se baja de SharePoint (`gxBajarRuta`); el resumen no lleva los PDF.
- **Escáner** (`js/escaner.js`): una página web no puede abrir el escáner propio del iPhone o de Android. «Sacar foto»
  (`#rdCamara`, `capture="environment"`, solo en pantallas táctiles) abre la cámara; la foto pasa por `#dlgEscaner`:
  busca el papel (la mancha clara más grande con el umbral de Otsu, sus 4 puntos extremos en diagonal; si no parece un
  papel, la foto completa), las esquinas se mueven con el dedo o las flechas, «Girar», «Foto completa», «Documento»
  (gris con el blanco de cada zona parejo: una sombra no queda gris) o «Color». «Usar» endereza (proyección de
  Heckbert, bilineal) a un JPG `Escaneo AAAAMMDD-HHMMSS.jpg` de hasta 2 200 px; «Usar y sacar otra» vuelve a abrir la
  cámara en el mismo toque. «Recortar» en la ventana de un documento hace lo mismo con una foto ya subida y la vuelve a
  leer. Pruebas: `tests/portal/test_portal_escaner.py` (fotos dibujadas en la página).

## Proyectos que ofrece la lista (2026-12-09)

`rdOpciones()`: las carpetas del Centro de Costos, los proyectos en ejecución sin carpeta y, por pedido del usuario, los
requerimientos vivos de la Planilla (`RC_VIVOS`: Evaluación, Ofertado, Adjudicado) que tengan N°. Los que no tienen carpeta
salen «(carpeta nueva)» y el procesador la crea al enviar. No entran No adjudicado, Descartado ni Cerrado.
