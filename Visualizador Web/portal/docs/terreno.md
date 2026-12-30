# Pauta de terreno (`terreno`, `js/terreno.js`, `ter*`)

Pedido del usuario (2026-12-30), con el documento de Enzo Saavedra que está en `Pauta de Terreno QUEMPIN/` de Proyectos Claude.

- **La app es aparte** (repo `ENLAFASE/pauta-terreno-quempin`, de Enzo; no se toca desde aquí): los técnicos registran fotos y
  avances desde el celular y la oficina los revisa y arma el informe en su web, que pide su propia cuenta.
- **La vista es la oficina** (pedido del usuario, 2026-12-30: «elimina la pantalla de Avances, deja solo Oficina»): la web de
  la app dentro de la vista (`terOficina(ir)`, `#terOficina`), que carga al abrirla, para ingresar pautas, revisarlas y armar el informe sin salir del Portal. Es de otro sitio (`enlafase.github.io`):
  - el Portal no ve lo que pasa adentro. El marco no se quita al cambiar de vista, y si alguien lo tocó (`ter.tocada`)
    el Portal no se recarga solo (`adPortalOcupado`): podría haber algo sin guardar;
  - **no pide otra clave** (pedido del usuario, 2026-12-30): la oficina pregunta quién es la persona (`postMessage`
    `quempin-identidad`) y `terIdentidad` le entrega el `id_token` de Microsoft (`QuempinCuenta.identidad()`), solo a ese marco y
    a ese sitio. Su servicio verifica la firma y abre la sesión. Sin comprobante vigente se va y vuelve de Microsoft
    (`TER_IDA`). Funciona desde que Enzo aplica `2026-12-30-oficina-sin-otra-clave.patch`; antes, la oficina no pregunta y
    muestra su ingreso. Fuera del Portal y en el celular siguen el usuario y la clave de la app;
  - **en la nube** (`*.workers.dev`) la oficina no reconoce la dirección del Portal: se abre dentro de `terreno-puente.html`, que
    se publica en GitHub y solo pasa la pregunta y la respuesta (`terMarcoUrl`). Si se cambia la dirección de la nube, va en
    `TER_NUBE` y en el puente. Cuando la app reconozca la nube (parche para Enzo), el puente sobra;
  - **se ve como parte del Portal** (pedido del usuario, 2026-12-30): la oficina saluda (`quempin-marco`, `hola`), el Portal le manda su
    tema (`terTema`, también al cambiarlo) y quita el borde y el (+); ella esconde su cabecera y usa los colores de `portal.css`
    (copiados en `.integrada` de su `oficina.css`: si aquí cambia la paleta, se le avisa a Enzo). Con una ventana abierta adentro,
    `terVelo` oscurece el resto. Requiere `2026-12-30-oficina-integrada.patch`; sin él, se ve como antes, con el tema del computador;
  - una pauta se abre cambiando el «#» de la dirección: la oficina no se recarga y pregunta si hay cambios sin guardar;
- **(+) «Nueva pauta»** (`#terNuevo`, pedido del usuario, 2026-12-30): abre la oficina en `#/nuevo`. El proyecto lo crea la
  app, no el Portal. Mientras la app de Enzo no reconozca `#/nuevo` (parche en `Pauta de Terreno QUEMPIN/`), queda en su
  lista de proyectos, donde está su botón «Nueva pauta».
- **Compartir una pauta** (pedido del usuario, 2026-12-30): `…/portal/#/terreno/p/<clave>` abre esa pauta en la oficina (`terPedir`,
  `terPedida`). El enlace lo arma la app, en el ⋯ de cada proyecto (`enlacePortal` en su `app/config.js`): si cambia la
  dirección del Portal o esta ruta, se le avisa a Enzo.
- **Los avances solo se miran**, en la página del proyecto y en la Planificación. El procesador (`Sistema Intercambio/terreno.py`)
  los copia a `publicado/terreno.json`. También por SharePoint (`GX.publicados`), en el teléfono (`PARTES` de `resumen_movil.py`)
  y en la nube. Quien no tiene cuenta en la app los ve ahí. La lista con cifras y buscador que tuvo la vista está en `5974a3e`.
- **La clave es `clave`, no el N°**: los ciclos de un contrato comparten `req`. «N por corregir» (rechazado por la oficina,
  espera al técnico) va en rojo.
- **Nombre y TAG**: por el N°, con `pnProyecto` (panol.js); sin cruce, el título de la app.
- **«Abrir en la oficina»** (el detalle) la abre aquí; con Ctrl, en otra pestaña. Enlace: `url#/p/<clave codificada>`; una `url` que no es https se cambia por la oficina de siempre (`TER_OFICINA`).
- **En la página del proyecto**: panel «Terreno» (`ejTerrenoEl`); en un contrato, los ciclos abiertos y el último cerrado. En
  «Avance», el % de terreno al lado, solo de los trabajos únicos.
- **El avance al Análisis Financiero** (decisión del usuario) lo pide el procesador, no el Portal: nunca pisa lo que
  escribió una persona.
- **Jornadas en la Planificación semanal** (decisión del usuario): panel «Jornadas en terreno» de la vista General
  (`terJornadas`, `terPanelJornadas`). Lo planificado que se trabajó, lo trabajado sin planificar y lo planificado sin
  registro. «Sin registro» solo mira días pasados y proyectos que usan la app. Sin nada que comparar, no aparece.
- El selector de año no la filtra: la oficina es otra web.
- **En las pruebas** la oficina es una página de mentira (`portal_comun.py`): ninguna sale a internet.

Pruebas: `tests/portal/test_portal_terreno.py`.
