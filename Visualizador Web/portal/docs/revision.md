# Revisar documentos (`revision-cc`, `js/revision.js`)

Pedido del usuario (2026-12-17): un botón en el KPI «Pendientes de revisión» del tablero del Centro de Costos para revisar
los errores posibles: qué documento y qué dato fallan, la imagen con zoom y el valor para llenar a mano. Eligió guardar
por el Portal y el buzón (no copiar un texto para Claude) y el diseño «lista + visor» (de dos maquetas).

## Recorrido

1. **Tablero del CC**: el KPI lleva «Revisar →» (`revisarHtml` en `Centro de Costos/Visualizador Web/template.html`) si hay
   pendientes en lo filtrado. Va a `../portal/#/revision-cc`; dentro del Portal, `destinoDeEnlace` (base.js) abre la vista
   en su pestaña en vez del Inicio. En el teléfono (`html[data-portal-solo-ver]`) no aparece.
2. **Publicación**: `publicado/cc-revision.json` + `publicado/cc-revision/<N° Ref>-<página>.jpg`. Las arma
   `Centro de Costos/Sistema/revision_portal.py` en el paso `revision-cc` del procesador (abre el Excel solo si cambió o
   hay correcciones). Las celdas son las de `listar_celdas_rojas` (las mismas que cuenta el KPI): N° Documento y IVA.
3. **Vista**: lista (izquierda), visor (centro) y formulario (derecha); bajo 1180 px el formulario baja, bajo 760 px todo
   en una columna. Visor: rueda o + / − (zoom hacia el puntero), arrastrar, doble clic (100 % / ajustar), flechas,
   «Girar» y una botonera por página (PDF de hasta 3 páginas).
4. **Guardar**: `buzon/<ts>_portal_correccion-cc_<id>.json` (escribe con la carpeta, `rcEscribe()`). N° Documento: el
   número, o «No tiene N°» (`sinNumero`, el CC escribe «N/A», precedente de peajes y estacionamientos en ERRORES.md).
   IVA: el monto, o «Está bien así» (manda el registrado: una factura con parte exenta o impuesto específico).
   Queda «Enviado» en este navegador (`quempin_portal_revision_enviados`) hasta que el documento sale de la lista
   (máximo 3 días) y la vista pasa al siguiente.
5. **Aplicar**: `revision_portal.atender` usa `corregir_valor_manual` (respaldo, azul marino, comentario «Corregido desde el
   Portal (<usuario>)», `correcciones_manuales.json`, ERRORES.md) y refleja al sitio. Excel abierto: el mensaje espera.
   Celda que ya no está en rojo: `sin-cambios`. El KPI del tablero baja con el próximo registro del CC (`/Actualizar_Finanzas`).

Solo Chile. Pruebas: `tests/portal/test_portal_revision.py` y `Centro de Costos/Sistema/tests/test_revision_portal.py`.
