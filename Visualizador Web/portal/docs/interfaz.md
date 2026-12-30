# Portal — interfaz, registro y enlaces

Detalle de referencia: léelo solo al tocar esta parte. Las reglas generales están en `../CLAUDE.md`.

## El Inicio: las herramientas por área (2026-11-10)

Pedido del usuario: el Inicio con el saludo y las herramientas de cada área del trabajo, cada una con su ícono, sin
cifras ni gráficos; desde el 2026-11-18, con la semana de la Planificación abajo. Sección `#vistaInicio`; funciones `ini*` y estado `ini`, después del Recorrido. Reemplaza al
«Inicio minimalista» del 2026-10-16 (más abajo, como historia).

- **Saludo**: «Buenos días, LC» (la fecha y la semana van en su title); sin usuario, sus iniciales para elegirlo con
  un clic (`#iniQuien`).
- **Cuatro áreas** (`#iniAreas`, los grupos del registro en el orden del menú): Ofertar, Ejecutar, Controlar y
  Calcular, de a dos. Cada herramienta es un botón con su ícono y su nombre (`iniBoton`); ↗ si se abre fuera del
  portal, un punto naranjo si ya tiene pestaña y, en la Planificación semanal, su alarma (`plPintarAlarmaGlobal`: es
  lo único que viene de la carpeta, por eso el Inicio sigue pidiendo la lectura del Recorrido). Seis botones por fila,
  del mismo ancho en las cuatro áreas.
- **La semana de la Planificación** (2026-11-18; el usuario eligió la maqueta V4 entre 6: «herramientas como hoy +
  franja de la semana»): `#iniSemana`, bajo las áreas, la arma `iniPintarSemana` con la semana de hoy que ya lee
  `plCargar` (la misma de la alarma). Un día por columna (`.ini-sem-dia`, hoy en tinte): sus proyectos con su color,
  los de más gente primero y hasta tres (`INI_SEM_MAX`), «+N más», cuántas personas tienen algo y el detalle en el
  `title`. Tocar un día abre la Planificación en General con ese día en grande (`iniAbrirDia`); «Abrir», la
  Planificación. Sin carpeta o sin leerla, la franja no se ve. Con ella a la vista, las áreas se compactan
  (`.inicio:has(> .ini-semana:not([hidden]))`) y con 520 px de alto o menos cada día muestra dos proyectos
  (`.p3`/`.m3` se esconden, `.m2` cuenta desde dos). En el teléfono, un día por fila. Pruebas:
  `test_el_inicio_muestra_la_semana_de_la_planificacion`, `test_la_semana_cabe_en_el_inicio` (el peor caso: tres
  proyectos y «+1 más»; en 1024×640 quedan ~6 px libres).
- **Íconos**: uno por herramienta, en `ICONOS` y en el campo `icono` del registro, así su pestaña lleva el mismo
  (`test_el_inicio_son_las_herramientas_por_area` revisa que ninguno se repita ni falte).
- **Nombres**: el `corto`, salvo «Análisis Financiero» y «Subir docs.» (`INI_NOMBRE`). Los de una palabra larga
  llevan guiones suaves entre sílabas (`INI_SILABAS`): desde 1280 px caben enteros y más angosto se cortan en una
  sílaba, nunca en cualquier letra.
- **Sin desplazarse en el computador** (1366×657, 1536×730, 1280×600 y 1024×640, `JS_BARRAS`). Hasta 900 px de
  ancho del Inicio, una columna que se desplaza sin barra; hasta 600 px, los botones de a tres.
  `test_las_herramientas_caben_en_el_inicio` lo mide.
- **Historia del mismo día**: antes se probaron un «centro de trabajo» (las seis etapas, «Requiere atención»,
  «Continuar» y la lista de herramientas: «mucha información y algo confusa») y «Tres áreas» (una franja negra
  «Hoy» con lo urgente y una tarjeta por área con su acción, su cifra y un gráfico). Lo que cada proyecto espera
  sigue en el Recorrido de proyectos; Buscar, Ayuda, Conexiones y Reportar, en el menú ☰, Ctrl K y el clic derecho.
  Maquetas y plan: `docs/plans/2026-11-10-inicio-tres-areas/`.

**Cambios del 2026-10-16** (pedido del usuario):
- **Cuatro grupos y la ayuda** (desde el 2026-11-10 son los de la etapa del
  trabajo, arriba; `test_los_grupos_por_etapa_del_trabajo` fija el orden).
- **Inicio minimalista**: todas las herramientas en cuatro columnas, una por
  grupo, con su línea `breve`; lo que se abre fuera (Excel, QUEMPIN.exe)
  lleva ↗. Cabe sin desplazarse desde 1024×640: con menos ancho van dos
  columnas y, si falta alto, se esconden las líneas breves (container
  queries sobre `.vista-inicio`). Se quitaron Mi día, atajos, las fichas de
  calculadora y los proyectos recientes.
- **Sin barras de desplazamiento** en el portal (clase `sin-barra`): el menú
  despliega un solo grupo a la vez (`quempin_portal_menu.abierto`; al
  cambiar de herramienta se abre su grupo) y las pestañas se encogen como
  las de un navegador, con su nombre `corto` (el completo va en el title) y
  la ✕ encima del nombre. Si una pantalla muy baja no alcanza, se desplaza
  con la rueda, sin barra. Las herramientas abiertas dentro conservan la
  suya. `test_el_inicio_y_el_menu_caben_sin_barras` mide 4 tamaños.
- **Cotizar y comprar abre QUEMPIN.exe** con `quempin://cotizacion`,
  `quempin://orden-compra` y `quempin://clientes` (campo `enlace`): el
  programa 1.3.8 se anota en Windows al abrirse y abre esa sección, o trae al
  frente la ventana abierta (Sistema QUEMPIN `app/protocolo.py`, CLAUDE.md
  §11). El portal muestra «Abriendo Sistema QUEMPIN… ¿No se abrió?», que
  explica cómo dejarlo listo en ese computador.
- **Segunda vuelta del 2026-10-16** (pedido: que no se repitan los logos ni los
nombres de QUEMPIN en cada herramienta, que no se abran demasiadas pestañas y
mejor navegación):
- **Herramientas sin su cabecera dentro del portal**: el portal marca el
  `<html>` de cada marco con `data-en-portal="tablero|calculadora|formulador|gantt"`
  (campo `incrustar` del registro) y le agrega `ESTILO_INCRUSTADO`. Tableros,
  calculadoras y la Carta Gantt pierden su `.viz-header` (logo, título, país,
  tableros, modo oscuro); el Formulador conserva su barra de secciones y Configuración, en
  una barra clara. Se aplica apenas existe cada página (un vigilante cada
  100 ms), sin tocar las herramientas: abiertas aparte se ven como siempre.
  `test_lo_que_esconde_el_portal_existe_en_cada_herramienta` revisa los
  selectores contra los templates, la Calculadora y el Formulador.
- **Lo que traía esa cabecera**: la fecha de los datos (`#vizGenerated`) va
  junto a las pestañas; el país, en un selector ahí mismo que solo aparece en
  los tableros con versión Perú; el modo claro/oscuro es uno solo (☾ en la
  cabecera), que fija también la clave de tema de cada herramienta (campo
  `tema`: `cc_viz_theme`, `quempin_h2_theme`, `quempin_fp_theme`…).
- **Una pestaña por herramienta**: las cuatro calculadoras son la familia
  `calculadora` (páginas hermanas con su propia ruta: elegir otra navega la
  misma pestaña). Con el Formulador (Gantt) y el Análisis
  (Ingresar avance, que desde el 2026-11-18 no tiene acceso propio en el Inicio ni en el menú: grupo `oculto`, se llega por la pestaña «Ingresar datos» del Análisis) quedan 8 pestañas como máximo.
- Pestañas con el ícono de su grupo e Inicio como casita; en el Inicio, un
  punto naranjo marca las herramientas que ya tienen pestaña.
- **Tercera vuelta del 2026-10-16** (pedido: quitar la franja de íconos, que el
menú aparezca solo con ☰; sacar «Índice anterior» de la Ayuda y agregar una
sección de configuración con todo lo que hay que conectar, bien referenciado):
- **Sin franja**: el menú con nombres se despliega encima de la herramienta
  solo con ☰ (clase `menu-abierto`, igual en el computador y el teléfono) y
  se cierra al elegir, con Esc o tocando fuera. La herramienta usa todo el
  ancho. `test_el_menu_solo_aparece_con_la_hamburguesa`.
- **Sin «Índice anterior»**: un enlace al índice viejo (`/finanzas-quempin/`)
  desde una herramienta lleva al Inicio del portal (`RUTA_INDICE`).
- **Configuración y conexiones** (Ayuda; herramienta `tipo: vista`, una
  pestaña sin marco con la sección `#vistaConexiones`): lo arma el bloque
  `<script type="application/json" id="portal-conexiones">`, una tarjeta por
  carpeta, programa o acceso con su ruta, su enlace a SharePoint, cómo dejarlo
  listo, quién lo usa y qué pasa si falta, más el computador del procesador y
  sus tres tareas. Arriba, «Preparar este computador» (2026-10-19): un paso por
  cosa que se conecta, en orden, con su estado y su botón (solo el primero
  pendiente va destacado) y «n de 6 pasos listos». Revisa solo si conecta
  carpetas, la biblioteca (IndexedDB `qpn-intercambio`, compartida con el
  Formulador por ser el mismo sitio), el pulso del procesador
  (`publicado/estado.json`, leído con el `js/pulso.js` del Formulador), la
  contraseña y el usuario. «Conectar biblioteca» la conecta aquí mismo y la guarda
  con las mismas claves que `js/intercambio.js` (nunca crea un Intercambio nuevo).
  «Elegir otra carpeta» (pedido del usuario, 2026-11-25) está siempre en ese paso, también mientras dice
  «Revisando…»; si la carpeta guardada no contesta en `CX_REVISAR_MAX_SEG` (15 s: OneDrive en pausa, o la carpeta
  salió del computador), el paso queda «No responde» con ese botón. Al elegirla, `rcCargar(true)` lee la nueva
  aunque la lectura anterior siga colgada (`rcTurno` descarta lo que esa traiga).
  OneDrive y QUEMPIN.exe no se pueden ver desde el navegador: se marcan a mano
  (`quempin_portal_conexiones`, solo en ese navegador). Las rutas se comprobaron en el disco y en
  SharePoint el 2026-10-16; `test_las_rutas_de_conexiones_son_las_del_intercambio`
  las compara con `Sistema Intercambio/ubicacion.py`. Si cambia una carpeta,
  una tarea o lo que necesita una herramienta, se corrige ese bloque.

**El registro** (`<script type="application/json" id="portal-registro">`):
grupos y herramientas. Cada herramienta lleva:
- `tipo`: marco, excel, programa, archivo, inicio o vista (una sección
  propia del portal, en su pestaña: `vista` es su id).
- `ruta` y `peru`.
- **Sin selector de proyecto** (quitado el 2026-11-06, pedido del usuario: «no aporta»;
  `quempin_portal_proyecto` se borra al abrir). Antes, `requiereProyecto`: sin proyecto elegido, abría el selector en vez de la
  herramienta.
- **Sin «Seguimiento» ni «Cómo usar el portal» en el menú** (2026-11-18, pedido del usuario): Seguimiento abría la
  misma lista del Formulador con otro nombre, y la ayuda la dan los ⓘ de cada pantalla. La página de seguimiento de
  cada proyecto sigue en el Formulador (`#/p/<uid>/seguimiento`): el buscador, el Recorrido y Ejecución la abren en
  la pestaña del Formulador.
- `familia` y `alias`: la misma página va en una sola pestaña. El
  Análisis incluye Ingresar datos. Una
  dirección `…/portal/#/<herramienta>` abre esa y no su pareja aunque la
  pestaña de la visita anterior mostrara la otra (2026-10-25: `#/ingresar`
  dejaba el Resumen). La
  Carta Gantt dejó de ser parte del Formulador el 2026-10-20 (pedido del
  usuario: «una herramienta aparte, no una extensión del formulador»): es su
  propia página, `/formulacion-proyectos-quempin/gantt/` (en el repositorio
  del Formulador, carpeta `gantt/`), con su pestaña, su tema
  (`quempin_gantt_theme`) y sus datos (`publicado/gantt/` en la carpeta de
  intercambio). Con un proyecto elegido abre `#/proyecto/<uid>`; sin él, su
  lista de cartas.
- `proyecto`: cómo se abre con el proyecto elegido.
- `pestanas` de cada calculadora (los `data-tab` de `Calculadora
  Técnica/assets/gases.js`).

Una herramienta nueva es una entrada ahí. Un tablero nuevo va además en
`publicar.py`: `tests/portal/` exige que los dos tengan los mismos.
- **Enlaces entre herramientas**: el portal engancha cada marco del mismo sitio.
- Un clic o un `window.open` hacia otra herramienta abre la pestaña de esa
  herramienta en el portal, no una ventana nueva. Esto vale también para los
  enlaces absolutos de los tableros.
- Dentro de la misma herramienta se navega normal.
- `window.open('')` (los reportes PDF del Análisis) no se toca.
- Si una herramienta se va a otra por su cuenta (el selector de
  calculadora), la pestaña la sigue.
- **Proyecto elegido** (histórico: el selector ya no existe; cada herramienta abre en su vista general y el buscador
  lleva al seguimiento de un proyecto, en la pestaña del Formulador): lee, nunca escribe, `qpn.formulacion.proyectos.v1` del
Formulador, con la última versión de cada código. Se abre así:

| Herramienta | Dirección |
|---|---|
| Formulador | `#/req/<N°>`, o `#/tag/` o `#/p/<uid>/ficha` |
| Carta Gantt | `#/p/<uid>/gantt` |
| Formulador, seguimiento del proyecto | `#/p/<uid>/seguimiento` |
| Centro de Costos (Chile) | `#tag=` |
| Análisis Financiero | `#proyecto=` |

Si el proyecto cambia, las pestañas abiertas se van a él.
- **Lo que no se abre dentro**:
- Planilla de Ingreso: Excel para la web en una pestaña nueva, con el campo
  `url` de su entrada en el registro.
- Control de Documentos: el portal dice dónde está, porque aún no tiene
  enlace web.
- QUEMPIN.exe (cotización, OC, clientes): se abre por `quempin://`, fuera
  del navegador.
- **Mover pestañas** (pedido del usuario, 2026-11-18): se arrastran con el mouse
  (desde 6 px; un clic corto solo activa) o con Ctrl+Shift+← → sobre la pestaña.
  Inicio queda siempre primera. El orden queda en `quempin_portal_pestanas`.
- **En el navegador**: guarda `quempin_portal_pestanas` (vuelven sin cargar,
solo la activa, en el orden en que se dejaron), `quempin_portal_proyecto`, `quempin_portal_menu` y
`quempin_portal_pais`. El tema usa `quempin_hub_theme`, el del índice. Cuando
una herramienta guarda la contraseña, las que esperaban con el candado se
recargan solas. Se mantienen 8 herramientas cargadas como máximo.

**Usuario** (2026-10-16, pedido del usuario: «un selector de usuario» con
NB, ES, LC, CM, MP; SV salió el 2026-11-18): botón `#btnUsuario` en la cabecera. Guarda las
iniciales **tal cual, sin JSON**, en `quempin_usuario`, la misma clave del
Formulador (`js/usuario.js`), que las usa como responsable de lo que se crea,
autor en el Control de Documentos y «Mis proyectos»; cada uno se entera del
cambio del otro por el evento `storage`. El buscador marca
«Tu proyecto» (el `responsable` del Formulador). Sin elección, adopta
las iniciales que el Formulador tenía antes (`qpn.formulacion.iniciales` o su
«Responsable por defecto»), solo leyéndolas. La lista va en el registro
(`"usuarios"`) y debe ser la misma del Formulador y de Sistema QUEMPIN
(`app/config.py`, `USUARIOS`): `tests/portal/` las compara. Dentro del portal
se oculta el botón de usuario del Formulador (`#usuarioBtn`). En el teléfono el
botón muestra solo las iniciales (o un ícono sin usuario) y su ventana va fija
a la pantalla; bajo 380 px la cabecera se junta un poco.

**Cuenta Microsoft 365 y accesos** (2026-11-26, pedido del usuario: «inicio de sesión por persona» con la cuenta de
QUEMPIN SPA, y que él cambie desde su usuario qué ve y qué edita cada uno; por ahora, acceso total como antes):
- `../cuenta.js` (una copia, igual en el Formulador; `tests/test_cuenta.py`) hace el flujo de código con PKCE contra la
  app «Portal QUEMPIN» de Entra (un inquilino; direcciones de vuelta: el Portal, el Formulador y
  `http://localhost:8000/`), sin librería ni secreto. Guarda `quempin_cuenta` (nombre, correo, 7 días) en el
  `localStorage` del sitio: las herramientas dentro del Portal la ven. Microsoft no se abre en un marco: el Formulador
  dentro del Portal no la pide.
- Sin cuenta, `#entrada` tapa el Portal («Entrar con Microsoft»; `html.sin-cuenta`). La cuenta fija las iniciales
  (`quempin_usuario`) si su nombre o su correo calza con `nombres` del registro, o si un administrador fijó su correo;
  entonces la ventana del usuario muestra la cuenta y «Salir de tu cuenta Microsoft» en vez de la lista.
- Accesos: `publicado/accesos.json` (esquema `accesos`), leído en `rcCargar` (`accLeer`, también del resumen del
  teléfono). Por herramienta: `editar`, `ver` (solo vistas: `soloLectura()` y `mvNoSe()` la suman mientras esa
  herramienta está a la vista) u `oculto` (`iniApagada` y `abrir` la saltan). Lo que no está es `editar`; quien
  administra (`administradores`, al empezar `"administradores"` del registro) ve todo y ve «Accesos del equipo» en
  Conexiones, que guarda con la carpeta conectada. Ordena el trabajo; no es seguridad (la cuenta está en el
  navegador y el código es público): los datos los protege la contraseña del equipo.
- Pendiente: el Formulador abierto aparte todavía no lee `accesos.json` (dentro del Portal, «oculto» ya lo esconde).
- Pruebas: `tests/portal/test_portal_accesos.py`; las demás traen una cuenta de mentira (`CUENTA`, `SEMBRAR_CUENTA`).

**Cerrar sesión en este equipo** (2026-11-18, pedido del usuario al revisar la seguridad): última opción de la
ventana del usuario, solo si el navegador recuerda la clave (`quempin_viz_clave`). Pregunta, borra esa clave y
recarga (`cerrarSesion` en `js/base.js`): los tableros, el Formulador, la Carta Gantt y el resumen del teléfono
vuelven a pedir la contraseña. El usuario elegido y la carpeta conectada quedan. Otra pestaña del Portal se recarga
sola por el evento `storage`, salvo que tenga algo sin guardar (`adPortalOcupado`): entonces avisa. Pruebas:
`test_cerrar_sesion_*` en `tests/portal/test_portal_basico.py`.

## Los años a la vista (2026-12-28)

Pedido del usuario: «un selector de año en el que se pueda elegir más de uno» y «que para el 2027 el portal esté bien
preparado para el cambio, con un inicio limpio». `js/anios.js` (`an*`, estado `anios`); botón `#btnAnio` en la cabecera,
lista `#anPanel`. Decisiones del usuario del mismo día:

- **Un selector, en la cabecera**, uno o varios años; cada navegador guarda lo suyo en `quempin_portal_anios`
  (`{ anios, hecho }`). **Inicio limpio**: lo elegido vale para el año en que se eligió (`hecho`); al empezar un año
  nuevo vuelve solo al año en curso. Desmarcar todos = «Todos los años» (nunca una vista vacía por no elegir nada).
- **Estricto**: con solo 2027 se ve solo lo de 2027; lo de 2026 que sigue vivo aparece si se marca 2026. En cada vista,
  una línea (`#rcAnios`, `#pqAnios`, `#ejAnios`, `anNota`) dice cuánto de otros años calza con los demás filtros y lo
  muestra con un clic.
- **El año de un requerimiento** (`anDeReq`): el de su N° si es un N° del año (27001 → 2027); si no, el de su apertura;
  sin apertura, el de su cierre. Una tarjeta (`anDeTarjeta`): su requerimiento, su N°, el año de su «0 Proyectos
  Entregados <año>» o la fecha de su formulación. Sin ninguna fecha: 2026 (`ANIO_SIN_FECHA`, lo de antes del selector).
- **Qué filtra**: lo que se ve en Requerimientos (`pqDelAnio`: tabla, estados y cuentas), el Recorrido (`rcAlcance`) y
  Proyectos en ejecución (sus dos pestañas). El buscador encuentra todo, con lo de otros años al final y su año
  adelante. No filtra `rc.tarjetas` ni lo que leen la Planificación, las notificaciones, las Rendiciones o los diálogos.
- **El N° por año** (desde 2027): `pqSiguienteN` usa `anSiguienteN`: año + correlativo de 3 cifras (27001, 27002…;
  2028 → 28001); un N° eliminado se reusa solo si es del año. El Excel aplica la misma regla
  (`Sistema Intercambio/planilla_escritura.py`, `siguiente_del_anio`; `test_portal_anios.py` compara los dos).
- **Dentro de cada herramienta** (2026-12-30, pedido del usuario): `anAplicar` y `alCargar` avisan a cada marco
  (`anAlMarco` → `QuempinAnio.cambiar`, `../filtro-anio.js`). Qué año usa cada una y qué no se filtra: «El año elegido» en
  `Visualizador Web/CLAUDE.md`.
- Pruebas: `tests/portal/test_portal_anios.py`. Las demás pruebas parten con «Todos los años» (`_todos_los_anios` de
  `portal_comun.py`): sus datos llevan fechas relativas a hoy y cruzan de año.

## El N° del proyecto como ficha (2026-12-09)

Pedido del usuario (eligió la maqueta A de 6, `Documentación/Planes y análisis/2026-12-09-numero-como-insignia-maquetas.html`):
el N° de la Planilla no es parte del nombre. Se ve como una ficha naranja suave antes del nombre («289» + «Piping
hidrógeno»); sin N°, una ficha gris con el TAG o el código del Formulador. En `base.js`: `fichaN(n, cod)`,
`ponerConFicha(el, n, nombre, cod)` (vacía `el`), `conFicha(...)` (un `<span>` nuevo), `nombreSinN` (saca del nombre
ese mismo N° si venía pegado: «289 Piping», «289 - Piping») y `nombreConN` («289 · Piping») para un title o un aviso.
Está en el buscador, el Recorrido, Ejecución, la Planificación y Meses, el Pañol, Exportar cotización y la columna N° de
Requerimientos. Lo que llega armado como «270 - Caldera» lo convierte `../fichas.js` (ver `Visualizador Web/CLAUDE.md`).
**Buscador**: un número busca primero por el N° («28» trae 280, 281, 289 adelante y les enciende la ficha, `.calza`);
si no, en el texto como siempre. Las palabras buscan en el nombre; se mezclan («28 hidr»).

## La explicación en un ícono ⓘ (2026-11-05)

Pedido del usuario: pantallas de gestión de proyectos mucho más limpias, sin texto explicativo a la vista; lo que
explica va en un ícono. Regla para lo que venga: **en la pantalla, el dato y la acción; el porqué y el cómo, en un ⓘ**.

- **Componente único**: `info(contenido, etiqueta)` devuelve el ⓘ (texto, nodo o lista); `lineaInfo(clase, corto, largo)`
  arma una línea de pocas palabras con su ⓘ (p. ej. «Sin carpeta en el Centro de Costos ⓘ»). En el HTML se escribe
  `<span class="info" data-etiqueta="…">el texto</span>` y `infoPreparar()` lo convierte al arrancar. Un solo globo
  (`#infoPop`, `popover="manual"`, en la capa superior, también sobre los diálogos).
- **Cómo se abre**: al pasar el mouse (se cierra al salir) o al tocarlo (queda abierto hasta tocar fuera o Esc). El clic en
  el ⓘ no llega a la tarjeta, etiqueta o resumen donde está. El texto sigue en la página, escondido (`.info-txt`), como
  `aria-describedby` del botón: las pruebas lo leen con `text_content()`.
- **Dónde quedó**: el subtítulo de cada vista (Recorrido, Planificación, Planilla, En ejecución, Subir, Observaciones); en
  «Proyectos en ejecución», la explicación de cada panel (`ejPanel(titulo, extra, ayuda)`) y las carpetas que faltan; la
  sincronización con el Excel y el pie del diálogo de la Planilla; los envíos recientes de Subir; el usuario de la cabecera.
- **Lo que no se esconde**: avisos que piden algo (un cambio que lleva mucho sin llegar al Excel, un pedido esperando, lo
  que trae la Planificación), cifras y estados. Las cifras del Recorrido dejan su explicación en el `title` de la tarjeta.

## La ventana de cifras (2026-11-25)

Pedido del usuario: **toda ventana de información con montos o porcentajes, la de hoy y las que vengan, sigue el formato
del desglose del precio neto del Formulador**: filas etiqueta–valor, montos alineados a la derecha con cifras tabulares,
subtotales en negrita con una raya encima, indicadores (margen, avance) en negrita al final. Nunca un `title` con montos.

- **Componente único**: `cifras(el, filas, titulo)` en `base.js`. `filas`: `[etiqueta, valor, clase]` con clase `sub`
  (subtotal), `ind` (indicador), `sep` (raya sin negrita), `neg` (valor en rojo), combinables (`'ind neg'`); un texto
  suelto es una nota; `null` se salta. Quita el `title` del elemento y deja el texto en `aria-description`.
- **Cómo se abre**: al pasar el mouse, con el foco (`tabIndex = 0` si debe llegar por teclado) o con un toque en lo que no
  es botón, enlace ni menú. Una sola ventana (`#cifrasPop`, `popover="manual"`), centrada bajo el elemento o encima si no
  cabe; Esc la cierra.
- **Dónde está**: En ejecución: lo que le queda a QUEMPIN, la barra del dinero, la tarjeta de cada proyecto, la barra de
  cada partida, «a este ritmo», las compras por estado, el precio por proveedor, el detalle de una factura, trabajo y
  viáticos por persona y el costo de cada día de mano de obra. Lo prueba `test_viaticos_dias_sin_fecha_y_margen_en_pesos`.
- El ⓘ sigue para explicar con palabras; la ventana de cifras, para desglosar números.

## Uso del Portal (2026-11-09)

`usoAnotar` (llamado desde `activar` y `abrir`) cuenta por día cuántas veces se abre cada herramienta en este
navegador, en `quempin_portal_uso` (90 días). Volver a la misma pestaña sin pasar por otra no cuenta; el Inicio no
cuenta. Se guarda en `publicado/uso-portal/<dispositivo>.json` como mucho cada 2 minutos y al ocultar la pestaña,
**sin usuario**. Lo suma `Sistema Intercambio/uso_portal.py`.

## Notificaciones: la campana (2026-12-28)

Pedido del usuario (2026-12-18): un botón de notificaciones por usuario, con avisos generales y lo de los proyectos que
cada uno tiene a cargo. Eligió la maqueta B (una lista, el equipo arriba, lo tuyo por día) con la franja y lo urgente
en rojo de D (`Documentación/Planes y análisis/2026-12-18-notificaciones-portal-maquetas.html`). `js/notificaciones.js`.

- **Las notificaciones no se guardan**: `ntArmar()` las arma cada vez con lo que el Portal ya leyó. De los proyectos a
  cargo de quien trabaja (`rcMia`, sin los antiguos ni los cerrados):
  - fechas de hoy a 2 días (`NT_DIAS_FECHA`): cierre y visita antes de ofertar (o con la cotización emitida y sin enviar,
    `t.porEnviar`), término en ejecución (`t.fin`). Van arriba, en «Urgente», y ponen la cuenta en rojo;
  - los datos por revisar del Recorrido (`t.avisos`, id con la huella del texto);
  - «Quedaste a cargo». La primera vez que una persona ve la campana, lo que ya tenía queda leído sin avisar (`ntBase`);
    leído, no se muestra;
  - lo asignado por otro: un pendiente de Ejecución con «Lo hace» suyo, un día de la Planificación (de las semanas
    leídas) o un mes;
  - lo que otro cambió en Ejecución y la Planificación en los últimos 7 días, junto por proyecto, persona y día.
- **Avisos al equipo**: los dan `REG.avisan` (CM, NB y ES) y los administradores de accesos. Se escriben en
  «+ Aviso al equipo» del panel: mensaje, para todos o para algunos, hasta qué día se ven (máximo 90) e «Importante»
  (además, la franja `#ntFranja` bajo la cabecera, hasta que cada uno toca «Entendido»). Quien puede darlos los
  cambia o los quita desde el panel. Van en `publicado/avisos/<dispositivo>.json` (esquema `avisos-equipo`).
- **Leídas por persona**, en `publicado/notificaciones/<dispositivo>.json` (esquema `notificaciones-leidas`): la unión
  de todos los navegadores. Tocar una la marca y abre su proyecto (`rcIr`). Lo que no trae su hora (una fecha, un dato
  por revisar) cuenta desde que este navegador lo vio (`quempin_portal_notif_visto`). Lo leído se ve en gris 14 días.
- **Al día**: los avisos y las leídas se releen cada minuto con la página a la vista (`ntVigilar`); el resto se repinta
  cuando el Recorrido, Ejecución o la Planificación terminan de leer.
- **Teléfono**: las dos carpetas van en el resumen (`resumen_movil.py`, parte `base`) y en `GX.subcarpetas`: se ven,
  pero no se marcan ni se dan avisos.
- Pruebas: `tests/portal/test_portal_notificaciones.py` y la del teléfono en `test_portal_movil.py`.

## Al día sin F5 (2026-11-18)

Pedido del usuario: el equipo no veía lo publicado porque no recargaba. Sección `ad*` de `js/base.js`.

- Cada 5 minutos (y al volver a la pestaña, si pasó más de 1 minuto) el Portal pide al sitio su propia página y la de
  cada herramienta abierta, con sus scripts y hojas de estilo del mismo sitio (`fetch` con `cache: 'no-cache'`).
- GitHub Pages cambia el ETag y el Last-Modified de **todos** los archivos en cada publicación. Por eso el ETag
  solo decide si bajar el archivo; lo que cuenta es el SHA-256 del contenido, contra la base tomada al cargar.
- Lo nuevo se carga solo si no se pierde nada: herramienta escondida o ventana en otra pestaña, al tiro; lo que se
  ve, después de 10 minutos sin tocarlo. Nunca con un diálogo abierto, un campo con el foco o algo por guardar
  (`planif`/`ej` y sus `_pendiente`). Mientras tanto, un aviso con «Actualizar».
- Los datos del equipo ya llegaban solos en Planificación, Ejecución y Requerimientos; el Inicio y el Recorrido se
  releen cada 2 minutos mientras se miran.
- El Portal mismo son `index.html`, `portal.css` y cada `js/*.js` (desde la fase B, 2026-11-18): un cambio en
  cualquiera lo recarga. Publicado, cada parte lleva `?v=<huella>` (`publicar.py`), así un `index.html` nuevo nunca
  corre con un `.js` viejo del caché del navegador.
- Pruebas: `test_lo_publicado_de_nuevo_se_carga_sin_f5` (reloj de Playwright con `fast_forward`; `run_for` corre
  cada temporizador de 100 ms y tarda 100 s) y `test_un_cambio_en_un_solo_js_del_portal_se_carga_sin_f5`. Esperan a
  que `ad.portal` y el `p.ad` de cada pestaña estén leídos, no un tiempo fijo.
