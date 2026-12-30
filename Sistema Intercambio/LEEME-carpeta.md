# Carpeta de intercambio de las herramientas de QUEMPIN

Por esta carpeta se comunican el **Formulador de proyectos**, **Sistema
QUEMPIN** (QUEMPIN.exe), el **Análisis Financiero** y las demás herramientas de
Finanzas. Vive en la biblioteca «Formulación de proyectos», dentro de
`.Herramientas formulación`, para que todo el equipo tenga acceso.

**No edites, muevas ni borres estos archivos a mano.** Cada herramienta los
maneja sola. Este archivo también: lo deja aquí el procesador desde su copia
versionada (`Finanzas QUEMPIN/Sistema Intercambio/LEEME-carpeta.md`), y un
cambio hecho aquí se pierde en la siguiente vuelta.

| Carpeta o archivo | Qué hay |
|---|---|
| `buzon/` | Envíos que todavía no se atienden: costos y venta del Formulador para el Análisis Financiero, lo ingresado en «Ingresar datos» del tablero AF, borradores de cotización para Sistema QUEMPIN, lo ingresado en la Planilla de Ingreso del Portal, sugerencias para la Planilla, documentos para el Centro de Costos, las observaciones que el equipo reporta con clic derecho en el Portal, los pedidos de «Actualizar datos» al procesador y los de llevar la carpeta de un proyecto cerrado a «0 Proyectos Entregados». |
| `buzon/adjuntos/` | Los archivos (facturas, boletas) que se suben desde «Subir documentos» del Portal, uno por envío, hasta que el procesador los deja en el Centro de Costos; y las imágenes de pantalla de una observación, hasta que se revisa. |
| `procesado/` | Envíos ya atendidos, por mes, con su resultado: aplicado, sin cambios, reemplazado por uno más reciente, rechazado o descartado. |
| `publicado/` | Lo que cada herramienta comparte con las demás (ver abajo). Un archivo se reescribe solo cuando cambia lo que dice. |
| `publicado/formulador/` | Un archivo por cada proyecto del Formulador: así el equipo ve los mismos proyectos. |
| `publicado/planificacion/` | La Planificación semanal del Portal QUEMPIN: quién va a qué proyecto cada día. Una carpeta por semana y, dentro, un archivo por computador; el Portal los junta. En `meses/`, la planificación por meses: quién trabaja en qué proyecto cada mes. |
| `publicado/ejecucion/` | «Proyectos en ejecución» del Portal QUEMPIN: las cotizaciones y gastos que se esperan, los días trabajados, la venta corregida, las notas y los pendientes de cada proyecto en obra. Un archivo por computador; el Portal los junta. No son costos reales: no llegan al Centro de Costos. |
| `publicado/calculos/` | Los cálculos de la Calculadora Técnica QUEMPIN guardados en un proyecto (por su N° de la Planilla): lo que se tecleó y el veredicto con sus KPI. Un archivo por cálculo; el Portal los muestra en la página del proyecto en ejecución. Sin montos. |
| `accesos.json` | Qué puede hacer cada persona en el Portal y el Formulador (ver, editar u oculto por herramienta) y quién administra. Lo cambia un administrador desde «Configuración y conexiones» del Portal. Sin este archivo, todos tienen acceso total. |
| `publicado/presencia/` | Qué semana de la Planificación o qué proyecto en ejecución tiene abierto cada computador en el Portal, para avisar «NB también está en esta semana». Un archivo por computador; lo que no se renovó en 5 minutos no cuenta. |
| `publicado/avisos/` | Los avisos al equipo de la campana del Portal (los dan CM, NB y ES). Un archivo por computador. |
| `publicado/notificaciones/` | Qué notificaciones de la campana del Portal ya leyó cada persona, para que no vuelvan a salir como nuevas en otro computador. Un archivo por computador. |
| `publicado/uso-portal/` | Cuántas veces se abre cada herramienta del Portal QUEMPIN por día, sin nombres: un archivo por computador. Sirve para saber qué usa el equipo y mejorar eso primero. |
| `esquemas.json` | El formato de cada envío y de cada publicación. |
| `intercambio.json` | Marca que identifica esta carpeta. |

## Qué se publica

| Archivo | Quién lo escribe | Para qué |
|---|---|---|
| `requerimientos.json` | el computador del procesador, cuando cambia el Excel de la Planilla de Ingreso (cada minuto) | la Planilla de Ingreso del Portal y el N° de requerimiento en el Formulador y en Sistema QUEMPIN |
| `analisis-financiero.json` | Análisis Financiero | los proyectos en ejecución y sus costos, en el Formulador |
| `documentos-comerciales.json`, `contrapartes.json`, `folios.json` | Sistema QUEMPIN | cotizaciones y OC emitidas, clientes y proveedores, último N° del Control de Documentos |
| `precios-referencia.json` | Cotizador Histórico | precios de compra reajustados, en el Formulador |
| `licitaciones.json` | el procesador (Mercado Público) | quién ganó cada licitación de la Planilla |
| `oportunidades-ajustes.json` | Oportunidades, al actualizar su tablero | lo que el equipo cambió en «Qué buscamos»: qué temas, regiones y montos interesan, con quién lo cambió |
| `proyectos.json` | el procesador | el cruce N° de requerimiento ↔ TAG ↔ formulaciones ↔ cotizaciones ↔ carpetas |
| `documentos-proyecto.json` | el procesador, desde el Centro de Costos | las facturas de cada proyecto, en «Proyectos en ejecución» del Portal |
| `centro-costos-carpetas.json` | el procesador | las carpetas de proyecto de «Facturas y Boletas», para «Subir documentos» y «Rendiciones» del Portal |
| `cc-revision.json` | el Centro de Costos (`revision_portal.py`, en cada vuelta del procesador) | los documentos con una celda roja (N° ilegible o IVA que no cuadra), para «Revisar documentos» del Portal; sus imágenes, en `cc-revision/` |
| `rendiciones.json` | el procesador, al copiar los documentos de una rendición | el registro de rendiciones del Portal, con los datos de cada documento ya revisados (el Centro de Costos los usa al registrar) y cuándo salió su correo automático; su PDF queda en `rendiciones/<N°>.pdf` |
| `panol.json` | el procesador, desde el Pañol del taller (Cloudflare) | las herramientas y materiales del taller: qué hay, qué está fuera, con quién y en qué proyecto, y los últimos movimientos (área «Pañol» del Portal); sus fotos, en `panol-fotos/` |
| `terreno.json` | el procesador, desde la app Pauta de terreno (Cloudflare) | un informe por trabajo o por ciclo de contrato: su etapa, tareas, jornadas, N° Doc., entrega y factura (vista «Pauta de terreno» del Portal); sin montos, datos del cliente ni fotos |
| `estado.json` | el procesador, cuando algo cambia (y al menos cada 15 minutos) | el pulso: si el procesador está corriendo |

## El procesador

Un computador del equipo corre el **procesador** cada 5 minutos (Mercado
Público, cada 3 horas), con el computador encendido. Aplica los envíos, republica lo que
cambió y deja `estado.json`. Si pasan más de 4 horas hábiles sin una vuelta,
el Formulador y la pestaña «Ingresar datos» lo avisan en rojo: lo enviado queda
esperando hasta que vuelva a correr.

Los documentos subidos desde el Portal («Subir documentos») los copia a
«Facturas y Boletas/<país>/<proyecto>/» del sitio del Centro de Costos, sin
pisar ningún archivo. Desde ahí se registran con `/Registro_Centro_de_Costos`,
igual que los subidos a SharePoint. Si un archivo no termina de llegar en 7
días, el envío se rechaza y el Portal lo muestra como «No se pudo».

Cuando la carpeta de un proyecto pasa a «0 Proyectos Entregados <año>» en
«Gestión de Proyectos», el procesador lo marca «Cerrado» en la Planilla de
Ingreso (si estaba «Adjudicado»).

Cada requerimiento nuevo de la Planilla recibe su carpeta «N°. Título» en
«Formulación de proyectos», con ANTECEDENTES, DOCUMENTOS EN TRABAJO, ENTREGABLES
y VISITA TÉCNICA. Al cambiar el Estado en Requerimientos del Portal, una casilla
ya marcada lleva su carpeta adonde corresponde: Ofertado a «0 OFERTAS
PRESENTADAS»; No adjudicado y Descartado a «0 Ofertas Cerradas <año>»;
Adjudicado a «0 OFERTAS ADJUDICADAS» con su copia en «Gestión de Proyectos»;
Cerrado, la de Gestión a «0 Proyectos Entregados <año>». La mueve el procesador,
sin pisar ninguna otra. Arriba de la tabla, el Portal cuenta las carpetas que no
están donde dice su Estado, con un botón para moverlas. Y el Estado que cambia en
la Planilla pasa también al proyecto del Formulador.

Cuando un proyecto se adjudica (en el Formulador, la Planilla o el Análisis
Financiero), el procesador crea su carpeta «N°. Nombre» en «Facturas y
Boletas» aunque todavía no tenga facturas. La carpeta del proyecto en «Gestión
de Proyectos» trae «Formulación» (la copia de la oferta) y «Facturas del
proyecto», un acceso directo que abre esa carpeta del Centro de Costos en
SharePoint: ahí se ven sus facturas y lo que se sube entra al Centro de
Costos.

## La Planilla de Ingreso

Desde el 2026-10-29 se ingresa y se cambia en la «Planilla de Ingreso» del
Portal QUEMPIN. El Excel de la raíz de la biblioteca queda de respaldo. Cada 10
minutos, el computador del procesador pasa al Excel lo del Portal y publica lo
que se haya cambiado en el Excel. Si una casilla cambió en los dos lados, queda
el cambio más reciente. El Portal muestra las columnas que se usan de verdad; las
demás se siguen llenando en el Excel.

## Lo que espera a una persona

- **Sugerencias para la Planilla de Ingreso** (estado, valor ofertado o
  adjudicado, del Formulador o de Mercado Público). Se pasan a mano desde
  «Pendientes del equipo» del Formulador, y el procesador cierra la sugerencia
  cuando la Planilla ya lo muestra. Si llega una más nueva para lo mismo, la
  anterior se archiva sola.
- **Borradores de cotización:** se revisan y emiten en Sistema QUEMPIN, en
  «Borradores del Formulador».
- **Envíos al Análisis Financiero** que pisarían un valor escrito a mano:
  esperan una decisión en el Análisis Financiero.
- **Errores y observaciones del Portal:** se revisan una por una, y quien la
  escribió ve la respuesta en «Errores y observaciones» del Portal. Las imágenes
  de pantalla quedan aquí, a la vista de quien entra a la biblioteca.

## Cómo se conecta cada computador

Cada colega necesita la biblioteca «Formulación de proyectos - Documentos»
sincronizada en su OneDrive (botón *Sincronizar* en SharePoint). En el
Formulador o en el Portal QUEMPIN («Configuración y conexiones → Preparar este
computador»), Chrome o Edge de escritorio, se elige esa biblioteca una vez.
Quien no puede (otro navegador, el celular) usa **Descargar** y deja el
archivo en `buzon/`.

Quien tenga acceso a la biblioteca ve también lo publicado aquí, incluidos
los costos por proyecto de `analisis-financiero.json`.

Detalle técnico: `Finanzas QUEMPIN/Sistema Intercambio/CLAUDE.md`.
