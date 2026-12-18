# Uso del Portal (analítica propia)

Pedido del usuario (CM, encargado del Portal), 2026-12-18: saber qué sirve y dónde se traba el equipo, para
mejorar con datos. Eligió la **opción B**: un contador propio, sin Clarity, Hotjar ni PostHog (grabarían las cifras
ya abiertas con el candado y las mandarían afuera; con 5 personas, sus mapas de calor dicen poco). De 6 maquetas
(`Documentación/Planes y análisis/2026-12-18-uso-del-portal-maquetas.html`) eligió la **B** («Lo que hay que
arreglar») como entrada, con la **C** (diálogos) y la **D** (mapa de clics) como detalle. La vista la ve **solo el
administrador** (`"soloAdmin": true` en el registro; hoy `administradores: ["CM"]`).

## Qué se anota (`js/uso.js`)

Anónimo: el archivo es del navegador (`publicado/uso-portal/<dispositivo>.json`, esquema `uso-portal`), sin usuario.
Las etiquetas van sin dígitos (`#`): no salen montos ni N°. Una fila de una lista de más de 6 es «una fila de la lista».

| Tipo | Qué es |
|---|---|
| `clic` | Un clic de una persona (`isTrusted`) en algo interactivo. |
| `rabia` | 3 clics en menos de 0,8 s a menos de 24 px: una vez por ráfaga. |
| `muerto` | Un clic en un botón, o en un texto corto o imagen que parece botón, y en 0,7 s nada cambia en la página (un atributo puesto con el mismo valor no cuenta). No cuentan campos, enlaces ni texto seleccionado. |
| `abre` / `termina` | Un `<dialog>` con id (sin `menuCtx` ni `dlgInfo`). Terminado = se cerró después de un botón que no es Cancelar, Cerrar, Volver, No, Salir o ✕, y sin Escape. |
| `segundos` | Cada 15 s, si la pestaña está a la vista y hubo movimiento en el último minuto. |
| `carga`, `carga-ms` | De `crearMarco` al `load` del marco: cuántas cargas y cuántos milisegundos. |

Clave de un elemento: `ancla␟etiqueta` (`usoElemento`): el id propio o el del antepasado más cercano con id, y la
etiqueta (aria-label, title o texto). El mapa ubica cada elemento con esa misma función, así funciona a cualquier
ancho. Dentro de las herramientas en marco se escucha igual (`usoVigilarMarco`, desde `alCargar`). Un error en la
analítica nunca interrumpe: todo va en `try`.

## El resumen (`Sistema Intercambio/uso_portal.py`)

El paso `uso-portal` del procesador (una vez por hora; firma = la hora) escribe `publicado/uso-portal-resumen.json`
(esquema `uso-portal-resumen`): uso por vista en 7 y 28 días, minutos activos, carga promedio, diálogos, los 200
elementos con más clics, los errores automáticos del buzón por firma y **`problemas`**: frases listas, la más grave
primero (máx. 12). Umbrales (arriba del archivo): diálogo abierto ≥ 5 veces y terminado ≤ 60 %; rabia ≥ 3; sin
respuesta ≥ 5; Conexiones ≥ 10 aperturas y ≥ 3 % del total; carga ≥ 5 s con ≥ 3 medidas; herramientas usadas en
90 días y no en 28. A mano: `py -3.14 "Sistema Intercambio/uso_portal.py" --problemas`.

Lo lee también la **revisión semanal** ([revision-semanal.md](revision-semanal.md), sección 1) desde SharePoint.

## La vista (`js/usoportal.js`, `up*`)

- **Para arreglar**: una tarjeta por problema, con su acción: «Ver en la pantalla» (rabia, sin respuesta), «Ver los
  diálogos», «Ver el error» (Errores y observaciones), «Abrir Conexiones».
- **¿Se terminan las tareas?**: barra por diálogo, % terminado y «N de M» (naranja si ≤ 60 % con ≥ 5 aperturas).
- **Uso por herramienta**: aperturas 7 y 28 días, minutos activos, «Abre en», y «Mapa». Bajo 640 px, tarjetas.
- **Mapa** (`upMapa`): abre la herramienta y pone encima una capa que no se toca (`pointer-events: none`) con un
  halo por elemento (más intenso con más clics) y su marca «clics · rabia · sin respuesta». Se repinta al
  desplazar, al cambiar el tamaño y cada 1,5 s. Se cierra con «Cerrar el mapa» o al ir a otra herramienta.

Pruebas: `tests/portal/test_portal_uso.py` y `Sistema Intercambio/tests/test_uso_portal.py`.
