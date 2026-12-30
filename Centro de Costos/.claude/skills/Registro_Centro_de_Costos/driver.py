# -*- coding: utf-8 -*-
"""
driver.py — arnés de ejecución para la skill Registro_Centro_de_Costos.

No reimplementa el registrador: importa auditor_centro_costos.py desde la raíz
del proyecto y expone dos comandos seguros de invocar desde un agente:

  status  → SOLO LECTURA. Inventaria Facturas y Boletas/, dice qué
            se registraría (pendientes/omitidos), qué archivos no tienen
            datos (con items) en datos_extraidos.json, y corre la
            verificación aritmética sobre ese JSON. No crea backup ni
            escribe el Excel.

  run     → Ejecución real: equivalente a `python auditor_centro_costos.py`
            (backup + escritura). Idempotente: correrlo varias veces no
            duplica filas (las filas de datos ya escritas nunca se tocan;
            solo se regeneran los pies de tabla y las hojas de proyecto,
            que son 100% derivadas). También detecta ediciones manuales
            hechas en celdas que el script había marcado en rojo y las deja
            "Pendiente" en correcciones_manuales.json/ERRORES.md -- no las
            aplica todavía.

  confirmar → Sin argumentos: preview de solo lectura de las correcciones
            manuales pendientes (detectadas por 'run'). Con '--todos' o una
            lista de N° Ref: las aplica -- recolorea azul marino oscuro y
            propaga el valor a Detalle donde corresponda. Requiere que el
            usuario confirme antes de correr la variante que aplica.

  visualizador → Regenera el visualizador web (Visualizador Web/build/index.html)
            a partir del Excel actual: exporta un snapshot saneado a
            Visualizador Web/data/centro-de-costos.json y lo incrusta en
            Visualizador Web/template.html (versionado, sin datos). No
            modifica el Excel. Ver Visualizador Web/CLAUDE.md.

  vista     → PNG de cada pagina de un archivo con una cuadricula 0.0-1.0,
            para leer donde empieza y termina cada factura antes de 'separar'.

  separar   → Para un archivo PENDIENTE (sin registrar todavia) que trae mas
            de 1 documento tributario distinto (ej. 2-3 boletas fotografiadas
            juntas, o un PDF con varias facturas): con un '--recorte' por
            factura (pedido del usuario, 2026-11-25) genera
            '<nombre>_1.<ext>', '<nombre>_2.<ext>', ... cada uno SOLO con su
            factura ('pagina:x0,y0,x1,y1' en fracciones; 'pagina' sola = la
            pagina entera). '--cantidad N' queda para lo que no se puede
            encuadrar: N copias completas. En ambos casos respalda el original
            en Excel/Respaldos/<Mes Año>/ y lo borra de la carpeta compartida. No toca el Excel ni
            datos_extraidos.json -- despues de correrlo hay que agregar una
            entrada propia al JSON por cada copia nueva (paso 2 del skill),
            tratando cada una como un pendiente independiente.

  eliminar  → Saca del libro un documento registrado por error -- tipicamente
            el mismo documento tributario registrado dos veces desde dos
            escaneos distintos, que suma su costo dos veces en el proyecto,
            en los KPIs de Analisis Financiero y en el indice de precios.
            Borra sus items de Detalle y su fila de Master, regenera pies y
            hojas de proyecto, y ARCHIVA el archivo fuente en
            Excel/Respaldos/<Mes Año>/ sacandolo de la carpeta compartida
            (si no, el proximo 'run' lo volveria a registrar). No renumera
            los N Ref que quedan: el numero es historico y queda un hueco,
            que es lo correcto. Sin '--aplicar' solo muestra que sacaria.

  separar-registrado → Para un documento YA registrado que junta varias
            facturas/boletas en un solo N Ref (lo que 'separar' evita antes
            de registrar). Lee un pedido JSON {N_REF: [documento, ...]}: el
            primer documento conserva el N Ref y los demas reciben uno nuevo;
            los items se mueven (no se reescriben), cada documento lleva su
            propio N°, fecha, proveedor e impuesto, y queda una copia del
            archivo fisico por documento. Sin '--aplicar' solo valida y
            muestra el resultado.

Uso:
  python driver.py status
  python driver.py run
  python driver.py confirmar
  python driver.py confirmar --todos
  python driver.py confirmar UMAG-014 CFLI-002
  python driver.py visualizador
  python driver.py vista --proyecto "UMAG" --archivo "Facturas.pdf"
  python driver.py separar --proyecto "UMAG" --archivo "Facturas.pdf" --recorte 1:0,0,1,0.5 --recorte 1:0,0.5,1,1
  python driver.py separar --proyecto "UMAG" --archivo "IMG_1234.jpg" --cantidad 3
  python driver.py eliminar UMAG-042
  python driver.py eliminar UMAG-042 --aplicar
  python driver.py separar-registrado --plan pedido.json
  python driver.py separar-registrado --plan pedido.json --aplicar
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Sistema"))

sys.dont_write_bytecode = True
import auditor_centro_costos as acc  # noqa: E402


def _extraer_pais(argv):
    """Busca '--pais VALOR' en cualquier posicion de argv y lo separa del
    resto -- devuelve (pais, argv_sin_ese_flag). Default 'CL' si no aparece."""
    argv = list(argv)
    if "--pais" in argv:
        idx = argv.index("--pais")
        pais = argv[idx + 1]
        del argv[idx:idx + 2]
        return pais, argv
    return "CL", argv


def _imprimir_lista_truncada(items, formatear, limite=15):
    """Imprime como maximo 'limite' items formateados; si hay mas, resume el
    resto en 1 linea. No cambia ningun dato, solo cuanto texto se imprime."""
    for item in items[:limite]:
        print(formatear(item))
    restantes = len(items) - limite
    if restantes > 0:
        print(f"  ... y {restantes} más.")


def rendiciones_publicadas():
    """Las rendiciones del Portal que el procesador dejó en las carpetas (publicado/rendiciones.json, 2026-11-18),
    o [] si el intercambio no está sincronizado. Solo lee."""
    import json
    try:
        with acc._modulo_hermano_fresco(acc.RAIZ_MODULO.parent / "Sistema Intercambio", "ubicacion") as ubicacion:
            raiz = ubicacion.ubicar_intercambio(acc.RAIZ_MODULO)
        with open(Path(raiz) / "publicado" / "rendiciones.json", encoding="utf-8") as f:
            lista = ((json.load(f).get("datos") or {}).get("rendiciones")) or []
        # Una rendición reemplazada por una versión corregida (2026-12-09) ya no vale: sus datos son los de la nueva
        return [r for r in lista if not r.get("reemplazada")]
    except (Exception, SystemExit):
        return []


def _clave_nombre(s):
    import unicodedata
    return unicodedata.normalize("NFC", str(s or "")).strip().casefold()


def dato_de_rendicion(rendiciones, pais, proyecto, archivo):
    """Lo que una persona revisó en el Portal de un documento pendiente que llegó en una rendición: el documento
    (tipo, numero, fecha DD-MM-AAAA, proveedor, rut, detalle, valor con impuestos) con 'rendicion' = número, deudor
    y tipo de la rendición. None si el archivo no vino de una. Se busca por país, carpeta y nombre del archivo."""
    p, a = _clave_nombre(proyecto), _clave_nombre(archivo)
    for r in rendiciones or []:
        for d in r.get("documentos") or []:
            if d.get("pais") == pais and _clave_nombre(d.get("carpeta")) == p and _clave_nombre(d.get("archivo")) == a:
                return dict(d, rendicion={c: r.get(c) for c in ("numero", "deudor", "tipo")})
    return None


def describir_dato_rendicion(d):
    partes = [f"{d.get('tipo')} N° {d.get('numero')}", d.get("fecha"), d.get("detalle"), f"${int(d.get('valor') or 0):,}".replace(",", ".")]
    if d.get("proveedor") or d.get("rut"):
        partes.append(" ".join(x for x in (d.get("proveedor"), f"(RUT {d['rut']})" if d.get("rut") else "") if x))
    r = d.get("rendicion") or {}
    partes.append(f"rendición {r.get('numero')}" + (f" de {r['deudor']}" if r.get("deudor") else ""))
    return " · ".join(str(x) for x in partes if x)


def mostrar_datos_de_rendiciones(sin_datos, pais):
    """Status: de los pendientes sin datos, los que llegaron en una rendición del Portal traen lo revisado allá."""
    rendiciones = rendiciones_publicadas()
    con_dato = []
    for info in sin_datos:
        d = dato_de_rendicion(rendiciones, pais, info["proyecto"], info["archivo"])
        if d:
            con_dato.append((info, d))
    if con_dato:
        print(f"\nDe esos, llegaron en una rendición del Portal (datos revisados por una persona): {len(con_dato)}")
        _imprimir_lista_truncada(con_dato, lambda par: f"  - [{par[0]['proyecto']}] {par[0]['archivo']}: {describir_dato_rendicion(par[1])}",
                                 limite=40)
        print("  Usa estos datos en el Paso 2 (N°, fecha, tipo, proveedor, RUT, categoría y total); lee la foto solo para los ítems.")
    return con_dato


def cmd_rendiciones(pais="CL"):
    """SOLO LECTURA: las rendiciones del Portal que llegaron a las carpetas, con sus documentos."""
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    rendiciones = rendiciones_publicadas()
    if not rendiciones:
        print("No hay rendiciones publicadas (o la carpeta de intercambio no está sincronizada en este equipo).")
        return 0
    for r in rendiciones[:20]:
        print(f"\nRendición {r.get('numero')} · {r.get('deudor') or 'sin deudor'} · {r.get('cantidad')} documento(s) · "
              f"${int(r.get('total') or 0):,}".replace(",", ".") + f" · enviada {str(r.get('enviado') or '')[:10]}")
        for d in r.get("documentos") or []:
            if d.get("pais") != pais:
                continue
            print(f"  - [{d.get('carpeta')}] {d.get('archivo')}: {describir_dato_rendicion(dict(d, rendicion={}))}")
    return 0


def mostrar_preview_renombrados(filas_master, reconciliacion):
    """Preview de status (solo lectura): que archivos se renombrarian/
    convertirian si se corriera 'run', sin tocar disco."""
    reconciliacion_inversa = acc.construir_reconciliacion_inversa(reconciliacion)
    planes = acc.planificar_renombrados(filas_master, reconciliacion_inversa)
    a_renombrar = [p for p in planes if p["accion"] in ("renombrar", "convertir_heic")]
    no_encontrados = [p for p in planes if p["accion"] == "archivo_no_encontrado"]

    print(f"\nArchivos que se renombrarian/convertirian si corres 'run': {len(a_renombrar)}")
    _imprimir_lista_truncada(
        a_renombrar,
        lambda p: f"  - {p['n_ref']}: {p['ruta_actual'].name} -> {p['nombre_nuevo']} ({p['accion']})",
    )

    if no_encontrados:
        print(f"\n[WARN] {len(no_encontrados)} fila(s) sin archivo fisico encontrado para renombrar:")
        _imprimir_lista_truncada(no_encontrados, lambda p: f"  - {p['n_ref']}")


def cmd_status(pais="CL"):
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    acc.configurar_pais(pais)

    print("=" * 70)
    print(f"  ESTADO CENTRO DE COSTOS - {pais} (solo lectura, no escribe nada)")
    print("=" * 70)

    print(f"\nRaíz documentos: {acc.RAIZ_DOCS}")
    print(f"  Existe: {acc.RAIZ_DOCS.exists()}")
    print(f"Excel: {acc.RUTA_EXCEL.name}")
    print(f"  Existe: {acc.RUTA_EXCEL.exists()}")
    print(f"JSON datos: {acc.RUTA_JSON.name}")
    print(f"  Existe: {acc.RUTA_JSON.exists()}")
    print(f"Reconciliación (bootstrap de documentos preexistentes): {acc.RUTA_RECONCILIACION.name}")
    print(f"  Existe: {acc.RUTA_RECONCILIACION.exists()}")

    if not acc.RAIZ_DOCS.exists() or not acc.RUTA_JSON.exists():
        print("\n[ERROR] Falta la carpeta de documentos o el JSON. Abortando status.")
        return 1

    import openpyxl

    ws_master = None
    if acc.RUTA_EXCEL.exists():
        wb = openpyxl.load_workbook(str(acc.RUTA_EXCEL), data_only=False)
        print(f"\nHojas existentes: {wb.sheetnames}")
        if "Master" in wb.sheetnames:
            ws_master = wb["Master"]
    else:
        print("\n[INFO] El Excel aún no existe, se crearía desde cero en un 'run'.")

    if ws_master is not None:
        filas_master, max_seq, docs_registrados = acc.leer_master(ws_master)
    else:
        filas_master, max_seq, docs_registrados = [], {}, set()

    reconciliacion = acc.cargar_reconciliacion()
    archivos_registrados = set(reconciliacion.keys())
    for fm in filas_master:
        if fm["archivo_origen"]:
            archivos_registrados.add(str(fm["archivo_origen"]))

    print(f"\nDocumentos ya en Master: {len(filas_master)}")
    print(f"N° Documento distintos ya registrados: {len(docs_registrados)}")
    print(f"Archivos ya cubiertos (Master + reconciliación): {len(archivos_registrados)}")

    pendientes, omitidos = acc.inventariar_archivos(acc.RAIZ_DOCS, archivos_registrados)
    print("\nInventario de Facturas y Boletas/:")
    print(f"  Pendientes (no registrados):            {len(pendientes)}")
    print(f"  Omitidos (ya registrados):               {len(omitidos)}")

    proyectos = sorted({p.name for p in acc.RAIZ_DOCS.iterdir() if p.is_dir()})
    print(f"\nProyectos detectados ({len(proyectos)}): {', '.join(proyectos)}")

    datos_json = acc.cargar_datos_json(acc.RUTA_JSON)
    print(f"\nEntradas en datos_extraidos.json: {len(datos_json)}")

    # Ordenes de compra (PASO 3B y 6B de 'run'): que traeria y que cerraria,
    # sin copiar ni anotar nada. Las que ya estan en el registro se suman al
    # JSON igual que en 'run', asi se validan y cuentan como cualquier otra.
    print("\nÓrdenes de compra de Sistema QUEMPIN:")
    registro_oc = acc.cargar_ordenes_compra()
    carpeta_quempin = acc.ubicar_carpeta_quempin()
    ocs_por_traer = []
    if carpeta_quempin is None:
        print("  La carpeta de Sistema QUEMPIN no está sincronizada: 'run' no traería ninguna.")
    else:
        traidas, avisos_oc = acc.traer_ordenes_compra(
            acc.RAIZ_DOCS, registro_oc, datos_json, carpeta_quempin, acc.proyectos_publicados(),
            aplicar=False)
        ocs_por_traer = [t for t in traidas if t["accion"] == "traer"]
        for t in traidas:
            if t["accion"] == "traer":
                print(f"  - Traería OC {t['folio']} a {t['carpeta']}"
                      f"{' (carpeta nueva)' if t['carpeta_nueva'] else ''}")
            else:
                print(f"  - OC {t['folio']}: su factura ya está registrada por el total; no entraría.")
        for aviso in avisos_oc:
            print(f"  [WARN] {aviso}")
    entradas_oc = acc.entradas_ordenes_compra(registro_oc)
    for entrada in entradas_oc:
        vinculadas, dudosas = acc.facturas_de_oc(entrada, datos_json)
        if vinculadas:
            facturado = sum(acc._neto_entrada(d) for d in vinculadas)
            completa = facturado >= acc._neto_entrada(entrada) * (1 - acc.TOLERANCIA_OC)
            print(f"  - OC {entrada['n_documento']}: "
                  f"{'su factura la reemplazaría' if completa else 'quedaría por el saldo'} "
                  f"({', '.join(d['archivo'] for d in vinculadas)})")
        elif dudosas:
            print(f"  - OC {entrada['n_documento']}: {len(dudosas)} documentos podrían ser su factura "
                  f"({', '.join(d['archivo'] for d in dudosas)}); anotar \"oc\": "
                  f"\"{entrada['n_documento']}\" en el que corresponda.")
    print(f"  En el libro o por escribir: {len(entradas_oc)} | nuevas por traer: {len(ocs_por_traer)}")
    datos_json = datos_json + entradas_oc

    # Las entradas cuyo documento ya esta en Master no se le dan a un archivo
    # nuevo con el mismo nombre (mismo criterio que 'run', PASO 5B).
    ya_registradas = (acc.entradas_ya_registradas(datos_json, ws_master, wb["Detalle"]
                                                  if "Detalle" in wb.sheetnames else None)
                      if ws_master is not None else {})
    sin_datos = []
    for info in pendientes:
        dato = acc.buscar_dato_por_archivo(datos_json, info["proyecto"], info["archivo"],
                                           ya_registradas)
        if not dato or not dato.get("items"):
            sin_datos.append(info)

    print(f"\nPendientes SIN datos (o sin items) en el JSON (bloquean el registro): {len(sin_datos)}")
    _imprimir_lista_truncada(sin_datos, lambda info: f"  - [{info['proyecto']}] {info['archivo']}")
    if sin_datos:
        mostrar_datos_de_rendiciones(sin_datos, pais)

    usados = acc.nombres_ya_usados(pendientes, datos_json, ya_registradas)
    if usados:
        print(f"\nDe ellos, archivos NUEVOS con el nombre de un documento ya registrado: {len(usados)}")
        _imprimir_lista_truncada(
            usados,
            lambda par: f"  - [{par[0]['proyecto']}] {par[0]['archivo']}: el nombre ya es de "
                        f"{', '.join(par[1])}")
        print("  Sus datos no se reusan. Renombra cada archivo, léelo y agrega su entrada con el "
              "nombre nuevo (Paso 2); si es una copia del ya registrado, muévelo a Duplicados/.")

    mezclados = []
    for info in pendientes:
        dato = acc.buscar_dato_por_archivo(datos_json, info["proyecto"], info["archivo"],
                                           ya_registradas)
        if dato and dato.get("items") and acc.numeros_documento_combinados(dato.get("n_documento")):
            mezclados.append((info, dato))
    if mezclados:
        print(f"\nPendientes cuya entrada junta VARIOS documentos (run no los registra): "
              f"{len(mezclados)}")
        _imprimir_lista_truncada(
            mezclados,
            lambda par: f"  - [{par[0]['proyecto']}] {par[0]['archivo']}: {par[1]['n_documento']}")
        print("  Separar cada archivo con 'driver.py separar' y dar una entrada por documento.")

    escribibles = len(pendientes) - len(sin_datos) - len(mezclados) + len(ocs_por_traer)
    print(f"\nSi corres 'run' ahora se registrarían: {escribibles} documento(s)"
          f"{f' (incluye {len(ocs_por_traer)} OC nueva(s))' if ocs_por_traer else ''}.")

    # 'status' corre EXACTAMENTE la misma validacion que 'run' (PASO 5B), no
    # una version reducida: hasta la auditoria del 2026-09-10 'status' solo
    # mostraba el cuadre de impuesto, asi que un documento con fecha ilegible,
    # proveedor en blanco o tipo de documento desconocido pasaba el 'status'
    # sin una sola senal y recien aparecia despues de escribirlo. Es el mismo
    # tipo de hueco que la divergencia del KPI "Nota del Proyecto" (2026-07-28)
    # y el de la taxonomia duplicada en JavaScript (2026-09-08): dos caminos
    # calculando lo mismo terminan divergiendo.
    print(f"\nValidacion sobre TODO datos_extraidos.json "
          f"(lo mismo que hara 'run'; cuadre contra {acc.NOMBRE_IMPUESTO_PCT}):")
    hallazgos, copias_exactas = acc.validar_corpus(datos_json, archivos_sin_datos=sin_datos)
    # Lo que el registro ya tiene cerrado contra este mismo dato no se cuenta
    # como pendiente: 'run' tampoco lo reabre (separar_ya_revisados).
    hallazgos, ya_revisados = acc.separar_ya_revisados(hallazgos, acc.cargar_registro_errores())
    # 'run' resuelve solas solo las copias exactas que todavia no se registran
    # (PASO 5B, claves_pendientes): las ya registradas tienen su hallazgo.
    claves_pendientes = {acc.clave_documento(i["proyecto"], i["archivo"]) for i in pendientes}
    copias_exactas = {k: v for k, v in copias_exactas.items() if k in claves_pendientes}
    if ya_revisados:
        print(f"  [YA REVISADOS] {len(ya_revisados)} hallazgo(s) cerrados antes (corregidos en el "
              f"Excel o descartados con motivo): no se cuentan de nuevo.")
    if not hallazgos:
        print("  Sin hallazgos por revisar.")
    else:
        for severidad in ("error", "revisar", "estimado"):
            grupo = [h for h in hallazgos if h["severidad"] == severidad]
            if not grupo:
                continue
            print(f"\n  [{severidad.upper()}] {len(grupo)} hallazgo(s) -- "
                  f"{acc.ETIQUETA_SEVERIDAD_HALLAZGO[severidad]}")
            por_codigo = {}
            for h in grupo:
                por_codigo.setdefault(h["codigo"], []).append(h)
            for codigo, hs in sorted(por_codigo.items(), key=lambda kv: -len(kv[1])):
                print(f"    * {codigo}: {len(hs)} documento(s) -- {hs[0]['accion']}")
    if copias_exactas:
        print(f"\n  [AUTO] {len(copias_exactas)} copia(s) exacta(s) que 'run' resolveria sola(s) "
              f"(no las registraria dos veces).")
    print("\n  Detalle hallazgo por hallazgo (con su id para resolverlo): "
          "'Revision_de_Errores/driver.py hallazgos'.")

    mostrar_preview_renombrados(filas_master, reconciliacion)

    print("\nCambios manuales detectados (preview, no se escribe nada):")
    ruta_backup_anterior = acc.backup_mas_reciente(ruta_backups=acc.RUTA_BACKUPS)
    if ruta_backup_anterior is not None and ws_master is not None:
        wb_anterior = openpyxl.load_workbook(str(ruta_backup_anterior), data_only=False)
        detectadas = acc.detectar_correcciones_manuales(wb_anterior, wb)
        pendientes = acc.registrar_correcciones_pendientes(detectadas, escribir=False)
        if pendientes:
            _imprimir_lista_truncada(
                pendientes,
                lambda c: f"  - {c['n_ref']} / {c['campo']}: '{c['valor_anterior']}' -> '{c['valor_corregido']}'",
            )
        else:
            print("  Ninguno.")
    else:
        print("  No hay backup anterior contra el cual comparar (primera corrida).")

    print("\n" + "=" * 70)
    print("  Nada fue escrito. Para ejecutar de verdad: python driver.py run")
    print("=" * 70)
    return 0


def cmd_run(args=(), pais="CL"):
    """'--sin-intercambio' apaga el PASO 12e (la vuelta del procesador del
    Intercambio): lo usa Actualizar_Finanzas, que corre el procesador mas
    tarde, despues del Cotizador."""
    if "--sin-intercambio" in args:
        os.environ[acc.VARIABLE_SIN_INTERCAMBIO] = "1"
    acc.main(pais=pais)
    return 0


def cmd_confirmar(args, pais="CL"):
    acc.configurar_pais(pais)
    if not args:
        acc.confirmar_correcciones(None)
    elif args == ["--todos"]:
        acc.confirmar_correcciones("TODOS")
    else:
        acc.confirmar_correcciones(args)
    return 0


def _extraer_flag(argv, nombre):
    """Busca '--<nombre> VALOR' en argv y devuelve (valor, argv_sin_ese_flag).
    Lanza ValueError si el flag no aparece o le falta el valor."""
    argv = list(argv)
    if nombre not in argv:
        raise ValueError(f"Falta el flag --{nombre}")
    idx = argv.index(nombre)
    if idx + 1 >= len(argv):
        raise ValueError(f"El flag --{nombre} requiere un valor")
    valor = argv[idx + 1]
    del argv[idx:idx + 2]
    return valor, argv


def _extraer_flags_repetidos(argv, nombre):
    """Todos los valores de '--<nombre> V' (puede repetirse) y argv sin ellos."""
    argv, valores = list(argv), []
    while nombre in argv:
        valor, argv = _extraer_flag(argv, nombre)
        valores.append(valor)
    return valores, argv


USO_SEPARAR = ("Uso: python driver.py separar --proyecto <Proyecto> --archivo <archivo> "
               "--recorte 1:x0,y0,x1,y1 --recorte 1:x0,y0,x1,y1 [...]\n"
               "     (o --cantidad N: copias completas, solo si las facturas no se pueden encuadrar)")


def cmd_separar(args, pais="CL"):
    acc.configurar_pais(pais)
    try:
        proyecto, resto = _extraer_flag(args, "--proyecto")
        archivo, resto = _extraer_flag(resto, "--archivo")
        recortes, resto = _extraer_flags_repetidos(resto, "--recorte")
        cantidad = None
        if "--cantidad" in resto:
            cantidad_str, resto = _extraer_flag(resto, "--cantidad")
            cantidad = int(cantidad_str)
        if recortes and cantidad is not None:
            raise ValueError("Usa --recorte o --cantidad, no los dos")
        if not recortes and cantidad is None:
            raise ValueError("Falta --recorte (uno por factura) o --cantidad")
        recortes = [acc.interpretar_recorte(r) for r in recortes]
    except ValueError as e:
        print(f"[ERROR] {e}")
        print(USO_SEPARAR)
        return 2

    try:
        if recortes:
            destinos = acc.recortar_documento_combinado(proyecto, archivo, recortes)
        else:
            destinos = acc.separar_documento_combinado(proyecto, archivo, cantidad)
    except (ValueError, FileNotFoundError, FileExistsError) as e:
        print(f"[ERROR] {e}")
        return 1

    modo = "recortado" if recortes else "copiado completo"
    print(f"[OK] '{archivo}' separado en {len(destinos)} archivo(s) ({modo}); "
          "el original quedo respaldado y se borro de la carpeta:")
    for destino in destinos:
        print(f"  - {destino}")
    print("Abre cada archivo y revisa que traiga una sola factura completa. Despues agrega "
          "una entrada propia en datos_extraidos.json por cada uno (mismo 'proyecto', "
          "'archivo' = nombre nuevo) antes de correr 'run'.")
    return 0


def cmd_vista(args, pais="CL"):
    """PNG con cuadricula 0.0-1.0 de cada pagina, para elegir los recortes."""
    import tempfile
    acc.configurar_pais(pais)
    try:
        proyecto, resto = _extraer_flag(args, "--proyecto")
        archivo, resto = _extraer_flag(resto, "--archivo")
        salida = Path(tempfile.gettempdir()) / "cc-vista-recortes"
        if "--salida" in resto:
            salida_str, resto = _extraer_flag(resto, "--salida")
            salida = Path(salida_str)
    except ValueError as e:
        print(f"[ERROR] {e}")
        print("Uso: python driver.py vista --proyecto <Proyecto> --archivo <archivo> [--salida DIR]")
        return 2

    ruta = acc.RAIZ_DOCS / proyecto / archivo
    if not ruta.exists():
        print(f"[ERROR] No existe: {ruta}")
        return 1
    for png in acc.vista_con_cuadricula(ruta, salida):
        print(png)
    return 0


def cmd_eliminar(args, pais="CL"):
    """Saca del libro uno o varios documentos registrados por error. Sin
    '--aplicar' solo muestra que sacaria: es la unica operacion que borra una
    fila de datos ya escrita, asi que el default es no escribir."""
    acc.configurar_pais(pais)
    aplicar = "--aplicar" in args
    n_refs = [a for a in args if a != "--aplicar"]
    if not n_refs:
        print("Uso: python driver.py eliminar <N_REF> [<N_REF> ...] [--aplicar]")
        return 2

    try:
        previos, resultados = acc.ejecutar_eliminacion(n_refs, aplicar=aplicar)
    except ValueError as e:
        print(f"[ERROR] {e}")
        return 1

    print("=" * 70)
    print(f"  {'ELIMINACION APLICADA' if aplicar else 'PREVIEW -- no se escribio nada'}")
    print("=" * 70)
    total = 0
    for p in previos:
        impuesto = p["impuesto"] if isinstance(p["impuesto"], (int, float)) else 0
        total += p["neto"] + impuesto
        print(f"\n  {p['n_ref']}  ({p['proyecto']})")
        print(f"    Documento : {p['n_documento']} de {p['proveedor']}")
        print(f"    Fecha     : {str(p['fecha'])[:10]}")
        print(f"    Neto      : {p['neto']:,.0f}")
        print(f"    Impuesto  : {impuesto:,.0f}")
    print(f"\n  Total que sale del costo: {total:,.0f} {acc.MONEDA}")

    if aplicar:
        for r in resultados:
            print(f"\n  [OK] {r['n_ref']}: {r['items_borrados']} item(s) de Detalle borrado(s)")
            if r["archivo_archivado"]:
                print(f"       Archivo movido a: {r['archivo_archivado']}")
            elif r["archivo_origen"]:
                print(f"       [AVISO] No se encontro el archivo {r['archivo_origen']} "
                      f"-- si reaparece en la carpeta, el proximo 'run' lo registrara de nuevo.")
        print("\n  Falta correr 'run' para propagar a Analisis Financiero y los tableros.")
    else:
        print("\n  Para aplicarlo de verdad, agrega --aplicar")
    return 0


def cmd_separar_registrado(args, pais="CL"):
    """Separa documentos YA registrados que juntan varias facturas/boletas en
    un solo N Ref. El pedido va en un JSON {n_ref: [documento, ...]} (formato
    en acc.planificar_separacion_registrado). Sin '--aplicar' solo valida y
    muestra el resultado."""
    import json

    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    acc.configurar_pais(pais)
    aplicar = "--aplicar" in args
    resto = [a for a in args if a != "--aplicar"]
    try:
        ruta_plan, resto = _extraer_flag(resto, "--plan")
    except ValueError as e:
        print(f"[ERROR] {e}")
        print("Uso: python driver.py separar-registrado --plan <pedido.json> [--aplicar]")
        return 2
    try:
        pedidos = json.loads(Path(ruta_plan).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"[ERROR] No se pudo leer el pedido {ruta_plan}: {e}")
        return 2

    try:
        planes, _resultados = acc.ejecutar_separacion_registrados(pedidos, aplicar=aplicar)
    except (ValueError, FileExistsError, PermissionError) as e:
        print(f"[ERROR] {e}")
        return 1

    print("=" * 70)
    print(f"  {'SEPARACION APLICADA' if aplicar else 'PREVIEW -- no se escribio nada'}")
    print("=" * 70)
    for plan in planes:
        print(f"\n  {plan['n_ref']}  ({plan['proyecto']})  era: {plan['n_documento_original']}"
              f"  | neto {plan['neto_original']:,.0f}  impuesto {plan['iva_original']:,.0f}")
        for d in plan["documentos"]:
            print(f"    -> {d['n_ref']:<10} {d['tipo_documento']:<8} {d['n_documento']:<12} "
                  f"{d['fecha']:%d-%m-%Y}  {d['proveedor'][:40]:<40} "
                  f"neto {d['neto']:>10,.0f}  impuesto {d['iva']:>8,.0f}  ({len(d['items'])} item(s))")
        if plan["diferencia_iva"]:
            print(f"    [OJO] El impuesto separado suma {plan['diferencia_iva']:+,.0f} respecto del "
                  f"registro combinado.")
    if aplicar:
        print("\n  Falta correr 'run' para propagar a Analisis Financiero y los tableros.")
    else:
        print("\n  Para aplicarlo de verdad, agrega --aplicar")
    return 0


def cmd_visualizador(pais="CL"):
    acc.configurar_pais(pais)
    visualizador_dir = acc.RAIZ_VISUALIZADOR_WEB
    ruta_build_script = visualizador_dir / "build_visualizador.py"
    if not ruta_build_script.exists():
        print(f"[INFO] Visualizador Web de {pais} aún no implementado -- nada que regenerar.")
        return 0
    sys.path.insert(0, str(visualizador_dir))
    sys.dont_write_bytecode = True
    import build_visualizador as bv  # noqa: E402
    return bv.build()


def main():
    comandos = ("status", "run", "confirmar", "visualizador", "separar", "eliminar",
                "separar-registrado", "rendiciones", "vista")
    if len(sys.argv) < 2 or sys.argv[1] not in comandos:
        print("Uso: python driver.py [status|rendiciones|run|confirmar [--todos|N_REF ...]|visualizador|"
              "vista --proyecto P --archivo A|separar --proyecto P --archivo A --recorte R [--recorte R ...]|eliminar N_REF ... [--aplicar]|"
              "separar-registrado --plan pedido.json [--aplicar]|run [--sin-intercambio]] [--pais CL|PE]")
        return 2

    comando = sys.argv[1]
    pais, resto = _extraer_pais(sys.argv[2:])

    if comando == "status":
        return cmd_status(pais=pais)
    if comando == "vista":
        return cmd_vista(resto, pais=pais)
    if comando == "rendiciones":
        return cmd_rendiciones(pais=pais)
    # Lo demas escribe: con el turno, si hay otro PC que tambien actualiza (Relevo entre PC/; sin configurar, no hace nada)
    sys.path.append(str(Path(__file__).resolve().parents[4] / "Relevo entre PC"))
    import relevo
    return relevo.con_turno("centro de costos", lambda: _escribir(comando, pais, resto), 20 * 60, 4)


def _escribir(comando, pais, resto):
    if comando == "confirmar":
        return cmd_confirmar(resto, pais=pais)
    if comando == "visualizador":
        return cmd_visualizador(pais=pais)
    if comando == "separar":
        return cmd_separar(resto, pais=pais)
    if comando == "eliminar":
        return cmd_eliminar(resto, pais=pais)
    if comando == "separar-registrado":
        return cmd_separar_registrado(resto, pais=pais)
    return cmd_run(resto, pais=pais)


if __name__ == "__main__":
    raise SystemExit(main())
