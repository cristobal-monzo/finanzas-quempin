# Pauta de terreno (`terreno`, `js/terreno.js`, `ter*`)

Pedido del usuario (2026-12-30), con el documento de Enzo Saavedra que está en `Pauta de Terreno QUEMPIN/` de Proyectos Claude.

- **La app es aparte** (repo `ENLAFASE/pauta-terreno-quempin`, de Enzo; no se toca desde aquí): los técnicos registran fotos y
  avances desde el celular y la oficina los revisa y arma el informe en su web, que pide su propia cuenta.
- **«Oficina»** (pedido del usuario, 2026-12-30): la web de la app dentro de la vista (`terModo`, `#terOficina`), para
  ingresar pautas, revisarlas y armar el informe sin salir del Portal. Es de otro sitio (`enlafase.github.io`):
  - el Portal no ve lo que pasa adentro. El marco no se quita al cambiar de vista, y si alguien lo tocó (`ter.tocada`)
    el Portal no se recarga solo (`adPortalOcupado`): podría haber algo sin guardar;
  - su sesión es la de la app (ingeniero o administrador) y es aparte de la que tenga abierta en otra pestaña;
  - su tema sigue al del computador, no al del Portal;
  - una pauta se abre cambiando el «#» de la dirección: la oficina no se recarga y pregunta si hay cambios sin guardar;
  - el ingreso con Microsoft (en pausa) no funciona dentro de un marco si navega a la página de Microsoft: debe abrir una
    ventana.
- **(+) «Nuevo proyecto»** (`#terNuevo`, pedido del usuario, 2026-12-30): abre la oficina en `#/nuevo`. El proyecto lo crea la
  app, no el Portal. Mientras la app de Enzo no reconozca `#/nuevo` (parche en `Pauta de Terreno QUEMPIN/`), queda en su
  lista de proyectos, donde está su botón «Nuevo proyecto».
- **«Avances» solo se mira.** El procesador (`Sistema Intercambio/terreno.py`) copia sus avances a `publicado/terreno.json`. También
  por SharePoint (`GX.publicados`), en el teléfono (`PARTES` de `resumen_movil.py`) y en la nube.
- **La clave es `clave`, no el N°**: los ciclos de un contrato comparten `req`. Se agrupan por `contrato`.
- **Cifras que filtran**: parte en «Por revisar» si hay alguna; si no, en «En terreno». «N por corregir» (rechazado por la
  oficina, espera al técnico) va en rojo.
- **Nombre y TAG**: por el N°, con `pnProyecto` (panol.js); sin cruce, el título de la app.
- **«Abrir en la oficina»** (el detalle) la abre aquí; con Ctrl, en otra pestaña. Enlace: `url#/p/<clave codificada>`; una `url` que no es https se cambia por la oficina de siempre (`TER_OFICINA`).
- **En la página del proyecto**: panel «Terreno» (`ejTerrenoEl`); en un contrato, los ciclos abiertos y el último cerrado. En
  «Avance», el % de terreno al lado, solo de los trabajos únicos.
- **El avance al Análisis Financiero** (decisión del usuario) lo pide el procesador, no el Portal: nunca pisa lo que
  escribió una persona.
- **Jornadas en la Planificación semanal** (decisión del usuario): panel «Jornadas en terreno» de la vista General
  (`terJornadas`, `terPanelJornadas`). Lo planificado que se trabajó, lo trabajado sin planificar y lo planificado sin
  registro. «Sin registro» solo mira días pasados y proyectos que usan la app. Sin nada que comparar, no aparece.
- El selector de año no la filtra: muestra lo vigente, como el Pañol.

Pruebas: `tests/portal/test_portal_terreno.py`.
