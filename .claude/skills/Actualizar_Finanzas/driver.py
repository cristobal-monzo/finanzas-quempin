# -*- coding: utf-8 -*-
"""
driver.py -- orquestador unico de Finanzas QUEMPIN.

Un solo punto de entrada que deja TODOS los modulos y TODOS los tableros al
dia, en el orden correcto de dependencias:

    Centro de Costos  (registra documentos nuevos)
        -> Analisis Financiero      (lee CC, recalcula KPIs)   [ya encadenado]
        -> Visualizador CC          (lee CC)                   [ya encadenado]
        -> Visualizador AF          (lee AF)                   [ya encadenado]
        -> Visualizador Cotizador   (lee CC)                   <-- LO AGREGA ESTE
        -> Reportes PDF pendientes  (lee AF)                   <-- LO REPORTA ESTE
        -> Carpeta de intercambio   (procesar.py --forzar)     [2026-10-01]
        -> Flujo de Caja            (lee CC + intercambio)     [2026-10-02]
        -> Oportunidades MP         (API de Mercado Público)   [2026-10-13]

Por que existe (auditoria 2026-07-28): 'run' de Centro de Costos ya encadena
Analisis Financiero y dos de los tres visualizadores (PASO 12b/12c/12d), pero
el visualizador de Cotizador Historico no lo invocaba NADIE -- pese a leer el
mismo Centro de Costos.xlsx, su tablero quedaba congelado en la ultima vez que
alguien corrio su driver a mano. Los reportes PDF, ademas, solo se avisaban.

Por que SUBPROCESOS y no imports: los tres modulos tienen archivos que se
llaman igual ("build_visualizador.py", "driver.py"). sys.modules cachea por
nombre, asi que importarlos en el mismo proceso entrega el equivocado -- el
codigo existente lo esquiva con sys.modules.pop(), un parche fragil que
depende del orden. Un proceso por modulo elimina la clase de problema entera,
y de paso hace que un modulo que falle no pueda voltear a los demas.

Por que NO se removio el encadenamiento de PASO 12c/12d de Centro de Costos:
sacarlo obligaria a pasar SIEMPRE por este orquestador para que los tableros
queden consistentes. Correr '/Registro_Centro_de_Costos' directo -- que es lo
que documentan sus skills -- dejaria el Excel actualizado y los tableros
viejos: se cambiaria un hueco conocido por uno nuevo. El encadenamiento se
mantiene y este orquestador cubre lo que faltaba.

Bandeja de pendientes (2026-10-13): 'status' y 'run' cierran con todo lo que
espera a una persona, junto (Sistema Intercambio/bandeja.py).

Publicacion automatica (2026-10-13, autorizada por el usuario): 'run' termina
publicando en GitHub Pages los tableros que regenero -- con publicar.py, que
verifica con el candado que cada uno abre antes de tocar gh-pages, y despues
commit de solo esas subrutas y push. Los tableros van cifrados. Antes lo hacia
el agente a mano, y la corrida programada de los lunes dejaba los tableros
regenerados en disco sin publicar. '--sin-publicar' lo omite.

Tablero de Oportunidades a diario (2026-10-13, pedido del usuario): 'oportunidades'
arma y publica solo ese tablero; lo corre su propia tarea programada todos
los dias (tarea_oportunidades.cmd). 'run' lo sigue incluyendo.

Facturas por registrar primero, siempre (2026-11-05, pedido del usuario):
'run' empieza con el 'status' del Centro de Costos, antes de escribir nada.
Si hay facturas sin datos en datos_extraidos.json se DETIENE (codigo 3) y las
lista: el 'run' del CC corre como subproceso y no puede leerlas, asi que antes
se registraba lo demas y ellas quedaban pendientes sin que nadie lo notara (el
lunes 02-11 la bandeja no las mostro: solo leia el formato de 'status'). El
agente las completa con el Paso 2 de /Registro_Centro_de_Costos y vuelve a
correr. '--con-pendientes' sigue igual, dejandolas en la bandeja: para las que
no se pudieron completar y para la corrida programada, que no puede leerlas.

Uso:
  python driver.py status               # solo lectura: que haria cada modulo, sin tocar nada
  python driver.py run                  # facturas del CC primero; cadena completa y publica
  python driver.py run --sin-publicar   # cadena completa, sin publicar
  python driver.py run --con-pendientes # sigue aunque haya facturas sin datos (quedan en la bandeja)
  python driver.py oportunidades        # solo el tablero de Oportunidades, y lo publica si quedo al dia
"""

import importlib.util
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.append(str(RAIZ / "Relevo entre PC"))
import relevo  # noqa: E402  (dos PC, nunca a la vez; sin configurar no hace nada)

ESPERA_TURNO_SEG = 20 * 60
CODIGO_SIN_TURNO = 4   # el otro PC está actualizando: no se escribió nada

DRIVER_CENTRO_COSTOS = (
    RAIZ / "Centro de Costos" / ".claude" / "skills"
    / "Registro_Centro_de_Costos" / "driver.py"
)
DRIVER_ANALISIS_FINANCIERO = (
    RAIZ / "Sistema Analisis Financiero" / ".claude" / "skills"
    / "Registro_Analisis_Financiero" / "driver.py"
)
DRIVER_REPORTES = (
    RAIZ / "Sistema Analisis Financiero" / ".claude" / "skills"
    / "Reportes_Analisis_Financiero" / "driver.py"
)
DRIVER_COTIZADOR = (
    RAIZ / "Cotizador Historico" / ".claude" / "skills"
    / "Cotizador_Historico" / "driver.py"
)
# Procesador de la carpeta de intercambio (plan de integracion, 2026-10-01).
# Corre solo cada 5 minutos con su propia tarea; al final de este run se le
# fuerza una vuelta completa para que todo lo publicado salga de los datos
# recien actualizados.
PROCESADOR_INTERCAMBIO = RAIZ / "Sistema Intercambio" / "procesar.py"
# Flujo de Caja (2026-10-02): se arma con lo que publican CC, Sistema QUEMPIN,
# la Planilla y AF, asi que va despues del procesador.
DRIVER_FLUJO_CAJA = (
    RAIZ / "Flujo de Caja" / ".claude" / "skills"
    / "Registro_Flujo_de_Caja" / "driver.py"
)
# Oportunidades en Mercado Público (2026-10-13): consulta la API (unos 3
# minutos, con el tope de consultas de oportunidades_config.json) y arma su
# tablero con la Planilla que el procesador acaba de publicar. Sin respuesta de
# Mercado Público usa la última evaluación guardada: nunca frena la cadena.
BUILD_OPORTUNIDADES = RAIZ / "Sistema Intercambio" / "Visualizador Web" / "build_visualizador.py"
# Correo cuando aparece una oportunidad con nota 85 o más (2026-10-14, pedido
# del usuario: máximo 3 correos en 7 días, nunca la misma dos veces). Corre
# solo si el tablero quedó al día, y después de publicarlo: el correo enlaza
# al tablero.
ALERTAS_OPORTUNIDADES = RAIZ / "Sistema Intercambio" / "alertas_oportunidades.py"

# Los tableros de Chile que regenera 'run' (los de Perú tienen su propio
# camino): (nombre, build/index.html regenerado, subruta fija dentro
# de la rama gh-pages). Desde 2026-08-05 (migracion de Claude Artifacts a
# GitHub Pages) la URL de cada uno es estructural -- ya no hay un link opaco
# que leer de un MEMORY.md ni que cuidar de "no regenerar por error".
RAIZ_GH_PAGES = RAIZ / ".worktrees" / "gh-pages"
# (nombre, build, subruta, clave de "Visualizador Web/publicar.py")
TABLEROS = (
    (
        "Centro de Costos",
        RAIZ / "Centro de Costos" / "Visualizador Web" / "build" / "index.html",
        "centro-de-costos", "cc",
    ),
    (
        "Análisis Financiero",
        RAIZ / "Sistema Analisis Financiero" / "Visualizador Web" / "build" / "index.html",
        "analisis-financiero", "af",
    ),
    (
        "Cotizador Histórico",
        RAIZ / "Cotizador Historico" / "Visualizador Web" / "build" / "index.html",
        "cotizador-historico", "cot",
    ),
    (
        "Flujo de Caja",
        RAIZ / "Flujo de Caja" / "Visualizador Web" / "build" / "index.html",
        "flujo-de-caja", "fc",
    ),
    (
        "Oportunidades en Mercado Público",
        RAIZ / "Sistema Intercambio" / "Visualizador Web" / "build" / "index.html",
        "oportunidades", "op",
    ),
)

URL_BASE_PAGES = "https://cristobal-monzo.github.io/finanzas-quempin"
SISTEMA_INTERCAMBIO = RAIZ / "Sistema Intercambio"
PUBLICAR = RAIZ / "Visualizador Web" / "publicar.py"


def _cargar(nombre, ruta):
    """Carga un modulo por ruta (sin depender de sys.path ni chocar por nombre)."""
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo   # @dataclass busca su modulo en sys.modules
    spec.loader.exec_module(modulo)
    return modulo


_RE_REPORTES = re.compile(r"(\d+) reporte\(s\) pendiente\(s\)/desactualizado\(s\)")
_RE_CC_STATUS = re.compile(r"\[(ERROR|REVISAR|ESTIMADO)\] (\d+) hallazgo\(s\)")
_RE_CC_RUN = re.compile(r"Hallazgos abiertos \(error/revisar/estimado\):\s+(\d+)")
_RE_CC_SIN_DATOS = re.compile(r"Pendientes SIN datos .*?: (\d+)")
# Lo mismo en la salida de 'run' del CC: una linea por archivo, sin total.
_RE_CC_SIN_DATOS_RUN = re.compile(r"\[WARN\] Sin datos para: (.+)")
# Las lineas que 'status' del CC lista bajo el total: "  - [Proyecto] archivo".
_RE_CC_ITEM = re.compile(r"^  - \[(.+?)\] (.+)$")
CODIGO_FACTURAS_POR_REGISTRAR = 3


def _facturas_sin_datos(salida_cc):
    """(cantidad, ["Proyecto/archivo", ...]) de las facturas que el CC no
    puede registrar porque les faltan los datos. Lee la salida de 'status'
    (total + lista, que el CC trunca a 15) o la de 'run' (una linea cada una)."""
    salida = salida_cc or ""
    m = _RE_CC_SIN_DATOS.search(salida)
    if m:
        nombres = []
        for linea in salida[m.end():].splitlines()[1:]:
            item = _RE_CC_ITEM.match(linea)
            if not item:
                break
            nombres.append(f"{item.group(1)}/{item.group(2)}")
        return int(m.group(1)), nombres
    nombres = [n.strip().replace("\\", "/") for n in _RE_CC_SIN_DATOS_RUN.findall(salida)]
    return len(nombres), nombres


def _aviso_facturas(salida_cc, detenido):
    """Bloque visible con las facturas que faltan por registrar. Devuelve
    cuantas son."""
    cantidad, nombres = _facturas_sin_datos(salida_cc)
    if not cantidad:
        return 0
    print("\n" + "=" * 72)
    print(f"  CENTRO DE COSTOS -- {cantidad} FACTURA(S) QUE FALTAN POR REGISTRAR")
    print("=" * 72)
    for nombre in nombres:
        print(f"  - {nombre}")
    if len(nombres) < cantidad:
        print(f"  ... y {cantidad - len(nombres)} más (ver el status del Centro de Costos arriba).")
    print("\n  Completarlas ANTES de 'run': Paso 2 de /Registro_Centro_de_Costos (abrir cada")
    print("  archivo, extraer sus datos a Sistema/datos_extraidos.json, preguntar solo lo que")
    print("  el documento no resuelve).")
    if detenido:
        print("\n  [DETENIDO] No se escribió nada. Completarlas y volver a correr 'run'. Las que no")
        print("  se puedan completar: 'run --con-pendientes', y nombrarlas al reportar con su motivo.")
    return cantidad


def _extras_bandeja(bandeja, salida_cc="", salida_reportes="", salida_presupuestos=""):
    """Lo que los otros pasos ya contaron, como pendientes de la bandeja."""
    extras = []
    m = _RE_REPORTES.search(salida_reportes or "")
    if m and int(m.group(1)):
        extras.append(bandeja.Pendiente(
            "medio", f"{m.group(1)} reporte(s) PDF del Analisis Financiero desactualizados.",
            "generarlos con /Reportes_Analisis_Financiero run (llevan analisis redactado)"))
    presupuestos = salida_presupuestos or ""
    novedades = presupuestos.count("[NUEVO]") + presupuestos.count("[CAMBIÓ]")
    cargar = presupuestos.count("[CARGAR]") + presupuestos.count("[ELEGIR TAG]")
    if novedades:
        extras.append(bandeja.Pendiente(
            "medio", f"{novedades} presupuesto(s) del Formulador nuevos o cambiados sin revisar.",
            "resumirselos al usuario y marcar 'driver.py formulaciones revisadas'"))
    if cargar:
        extras.append(bandeja.Pendiente(
            "medio", f"{cargar} presupuesto(s) adjudicados sin cargar en el Analisis Financiero.",
            "confirmar el TAG con el usuario: 'driver.py formulaciones cargar <uid> <TAG>'"))
    abiertos = sum(int(n) for _, n in _RE_CC_STATUS.findall(salida_cc or ""))
    m = _RE_CC_RUN.search(salida_cc or "")
    if m:
        abiertos = int(m.group(1))
    if abiertos:
        extras.append(bandeja.Pendiente(
            "medio", f"{abiertos} hallazgo(s) del Centro de Costos por revisar.", "/Revision_de_Errores"))
    cantidad, nombres = _facturas_sin_datos(salida_cc)
    if cantidad:
        lista = ", ".join(nombres[:3]) + (" ..." if cantidad > 3 else "")
        extras.append(bandeja.Pendiente(
            "medio", f"{cantidad} factura(s) del Centro de Costos sin registrar (faltan sus datos): {lista}.",
            "completar datos_extraidos.json (Paso 2 de /Registro_Centro_de_Costos)"))
    return extras


def _bandeja(**salidas):
    """Imprime la bandeja de pendientes. Nunca frena la corrida."""
    try:
        bandeja = _cargar("bandeja_pendientes", SISTEMA_INTERCAMBIO / "bandeja.py")
        ubicacion = _cargar("ubicacion_intercambio", SISTEMA_INTERCAMBIO / "ubicacion.py")
        raiz = ubicacion.ubicar_intercambio(SISTEMA_INTERCAMBIO)
        bandeja.imprimir(bandeja.pendientes(raiz, _extras_bandeja(bandeja, **salidas)))
    except Exception as error:  # noqa: BLE001 -- la bandeja informa, nunca frena
        print(f"\n  [WARN] No se pudo armar la bandeja de pendientes: {error}")


def _informe_tableros(momento_inicio):
    """Lista los 4 tableros con su ruta, si se regeneraron en esta corrida y
    su URL fija -- todo lo que el agente necesita para publicarlos. Publicar
    (Visualizador Web/publicar.py + commit + git push) es lo unico que este
    driver no hace solo: requiere git push, que el agente corre de forma
    visible/confirmable, no escondido dentro de este script."""
    print("\n" + "=" * 72)
    print("  TABLEROS PARA PUBLICAR")
    print("=" * 72)

    regenerados = []
    for nombre, ruta_build, subruta, clave in TABLEROS:
        print(f"\n  {nombre}")
        if not ruta_build.exists():
            print("    [SIN BUILD] No existe todavia -- nada que publicar.")
            print(f"    Esperado en: {ruta_build}")
            continue

        mtime = ruta_build.stat().st_mtime
        regenerado = mtime >= momento_inicio
        marca = datetime.fromtimestamp(mtime).strftime("%d-%m-%Y %H:%M:%S")
        estado = "REGENERADO en esta corrida" if regenerado else f"sin cambios (del {marca})"

        print(f"    Estado : {estado}")
        print(f"    Archivo: {ruta_build}")
        print(f"    URL    : {URL_BASE_PAGES}/{subruta}/")
        if regenerado:
            regenerados.append(clave)

    # No se copian a mano (2026-10-08): el tablero del AF lleva sus reportes PDF
    # cifrados aparte en build/reportes/, y publicar.py copia todo y lo verifica.
    print("\n  Publicar = dejarlos listos con publicar.py (copia cada uno con su carpeta")
    print("  reportes/, verifica con el candado y hace git add en gh-pages), y despues")
    print("  commit y push en gh-pages:")
    print(f'    py -3.14 "Visualizador Web/publicar.py" {" ".join(regenerados) or "<cc af cot fc>"}')
    print(f'    git -C "{RAIZ_GH_PAGES}" commit -m "..." && git -C "{RAIZ_GH_PAGES}" push')
    print("  ('run' lo hace solo al final, salvo con --sin-publicar.)")
    return regenerados


def _git_gh_pages(*args):
    proceso = subprocess.run(["git", "-C", str(RAIZ_GH_PAGES), *args], capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
    return proceso.returncode, (proceso.stdout or "") + (proceso.stderr or "")


def _publicar(claves):
    """publicar.py (copia, verifica con el candado y hace git add) + commit de
    solo esas subrutas + push. Devuelve (ok, texto para el resumen). Nunca
    lanza: un tablero que no se pudo publicar no deshace lo demas."""
    print("\n" + "=" * 72)
    print("  PUBLICAR TABLEROS EN GITHUB PAGES")
    print("=" * 72)
    if not claves:
        print("  Ningun tablero se regenero en esta corrida: nada que publicar.")
        return True
    ok, _ = _ejecutar("publicar.py " + " ".join(claves), PUBLICAR, claves, obligatorio=False)
    if not ok:
        print("  [WARN] publicar.py no dejo los tableros listos: gh-pages queda sin tocar.")
        return False
    subrutas = [s for _, _, s, c in TABLEROS if c in claves]
    marca = datetime.now().strftime("%d-%m-%Y %H:%M")
    rc, texto = _git_gh_pages("commit", "-m", f"actualizar tableros: {', '.join(subrutas)} ({marca})",
                              "--", *subrutas)
    if rc != 0:
        if "nothing to commit" in texto or "nada para hacer commit" in texto or "no changes added" in texto:
            print("  Lo publicado ya era identico: no hubo commit.")
            return True
        print(texto.rstrip())
        print("  [WARN] No se pudo hacer commit en gh-pages.")
        return False
    rc, texto = _git_gh_pages("push")
    print(texto.rstrip() or "  (push sin salida)")
    if rc != 0:
        # 2026-12-09: el push choco con el resumen del telefono (sube a origin cada media hora) y el commit quedo
        # sin subir. Se pone encima de lo nuevo y se reintenta; si igual falla, el paso gh-pages del procesador lo
        # reintenta cada 5 minutos y lo deja en estado.json.
        try:
            sys.path.insert(0, str(PUBLICAR.parent))
            import publicar as _pub
            print("  " + _pub.subir_lo_atrasado(RAIZ_GH_PAGES, espera_seg=0))
        except Exception as error:  # noqa: BLE001 -- publicar nunca frena la corrida
            print(f"  [WARN] El commit quedo en gh-pages pero el push fallo ({error}). El procesador lo reintenta.")
            return False
    for _, _, subruta, clave in TABLEROS:
        if clave in claves:
            print(f"  [PUBLICADO] {URL_BASE_PAGES}/{subruta}/")
    return True


# Cronometro de la corrida: cada _ejecutar() deja aca cuanto tardo su modulo.
# Sin esto no habia forma de saber que paso domina el tiempo de una
# actualizacion -- la auditoria de 2026-09-09 descubrio recien perfilando a
# mano que el tablero del Cotizador se llevaba mas de un tercio del total.
_TIEMPOS = []


def _ejecutar(titulo, ruta_driver, args, obligatorio):
    """Corre un driver en su propio proceso. Devuelve (ok, salida).

    obligatorio=True  -> si falla, la cadena se detiene (no tiene sentido
                         actualizar tableros sobre datos que no se escribieron).
    obligatorio=False -> si falla, se reporta y la cadena sigue: un tablero
                         caido no debe impedir que los otros se actualicen.
    """
    print("\n" + "=" * 72)
    print(f"  {titulo}")
    print("=" * 72)

    if not ruta_driver.exists():
        print(f"  [OMITIDO] No existe {ruta_driver}")
        return (not obligatorio), ""

    inicio = time.perf_counter()
    proceso = subprocess.run(
        [sys.executable, str(ruta_driver), *args],
        cwd=str(ruta_driver.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    fin = time.perf_counter()
    duracion = fin - inicio
    _TIEMPOS.append((titulo, inicio, fin))
    salida = (proceso.stdout or "") + (proceso.stderr or "")
    print(salida.rstrip() or "  (sin salida)")
    print(f"\n  [TIEMPO] {titulo}: {duracion:.2f}s")

    if proceso.returncode != 0:
        etiqueta = "ERROR" if obligatorio else "WARN"
        print(f"  [{etiqueta}] '{ruta_driver.name} {' '.join(args)}' termino con codigo "
              f"{proceso.returncode}.")
        return False, salida
    return True, salida


def _ejecutar_varios(trabajos):
    """Corre varios drivers EN PARALELO y devuelve [(titulo, ok, salida)] en
    el mismo orden en que se pidieron.

    Solo se pasan por aca pasos que no comparten archivos: el tablero del
    Cotizador lee Centro de Costos.xlsx y escribe dentro de Cotizador
    Historico/, y el status de Reportes lee el Excel de Analisis Financiero y
    no escribe nada. Ninguno lee lo que el otro escribe, asi que el orden
    entre ellos es irrelevante y esperarlos en serie era tiempo regalado.

    La salida de cada uno se imprime junta al terminar todos, en orden fijo:
    intercalar stdout de procesos concurrentes haria el log ilegible.
    """
    if len(trabajos) == 1:
        titulo, driver, args, obligatorio = trabajos[0]
        ok, salida = _ejecutar(titulo, driver, args, obligatorio)
        return [(titulo, ok, salida)]

    inicio = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(trabajos)) as pool:
        futuros = [
            pool.submit(_correr_driver, driver, args)
            for _titulo, driver, args, _obligatorio in trabajos
        ]
        crudos = [f.result() for f in futuros]

    resultados = []
    for (titulo, driver, args, obligatorio), (rc, salida, ini, fin) in zip(trabajos, crudos):
        print("\n" + "=" * 72)
        print(f"  {titulo}")
        print("=" * 72)
        if rc is None:
            print(f"  [OMITIDO] No existe {driver}")
            resultados.append((titulo, not obligatorio, ""))
            continue
        _TIEMPOS.append((titulo, ini, fin))
        print(salida.rstrip() or "  (sin salida)")
        print(f"\n  [TIEMPO] {titulo}: {fin - ini:.2f}s")
        ok = rc == 0
        if not ok:
            print(f"  [{'ERROR' if obligatorio else 'WARN'}] '{driver.name} "
                  f"{' '.join(args)}' termino con codigo {rc}.")
        resultados.append((titulo, ok, salida))

    print(f"\n  [PARALELO] {len(trabajos)} pasos en {time.perf_counter() - inicio:.2f}s "
          f"(en serie habrian sido {sum(f - i for _, _, i, f in crudos):.2f}s)")
    return resultados


def _correr_driver(ruta_driver, args):
    """Ejecuta un driver y devuelve (returncode, salida, t_inicio, t_fin).
    Se devuelven los dos extremos y no la duracion porque el informe de
    tiempos necesita saber que pasos se solaparon. rc=None si no existe."""
    if not ruta_driver.exists():
        return None, "", 0.0, 0.0
    inicio = time.perf_counter()
    proceso = subprocess.run(
        [sys.executable, str(ruta_driver), *args],
        cwd=str(ruta_driver.parent),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return (proceso.returncode,
            (proceso.stdout or "") + (proceso.stderr or ""),
            inicio, time.perf_counter())


def _informe_tiempos(total):
    """Desglose de donde se fue el tiempo. Es la unica forma de detectar que
    un paso se degrado sin tener que perfilar a mano.

    Los pasos que corren en paralelo se solapan, asi que la suma de sus
    duraciones NO es el tiempo transcurrido: lo que se compara contra el
    total es la UNION de sus intervalos. El porcentaje de cada paso es sobre
    el total de pared, y por eso los porcentajes pueden sumar mas de 100 --
    se marca con (P) cual se solapo con otro.
    """
    if not _TIEMPOS:
        return
    print("\n" + "=" * 72)
    print("  TIEMPOS")
    print("=" * 72)

    # Union de intervalos: cuanto tiempo de pared estuvo corriendo ALGUN paso.
    intervalos = sorted((ini, fin) for _, ini, fin in _TIEMPOS)
    cubierto, tope = 0.0, None
    for ini, fin in intervalos:
        if tope is None or ini > tope:
            cubierto += fin - ini
            tope = fin
        elif fin > tope:
            cubierto += fin - tope
            tope = fin

    suma = sum(fin - ini for _, ini, fin in _TIEMPOS)
    for titulo, ini, fin in sorted(_TIEMPOS, key=lambda t: -(t[2] - t[1])):
        duracion = fin - ini
        solapa = any(o != titulo and ini < ofin and oini < fin
                     for o, oini, ofin in _TIEMPOS)
        marca = " (P)" if solapa else ""
        pct = 100 * duracion / total if total else 0
        print(f"  {duracion:7.2f}s  {pct:5.1f}%  {titulo}{marca}")
    print(f"  {'-' * 68}")
    if suma - cubierto > 0.01:
        print(f"  {cubierto:7.2f}s          en algun paso "
              f"(suma de pasos {suma:.2f}s; {suma - cubierto:.2f}s ganados en paralelo)")
    print(f"  {total:7.2f}s  100.0%  TOTAL (orquestacion: {total - cubierto:.2f}s)")


def _resumir(resultados, mensaje_ok):
    print("\n" + "=" * 72)
    print("  RESUMEN")
    print("=" * 72)
    for titulo, ok in resultados:
        print(f"  [{'OK ' if ok else 'FALLO'}] {titulo}")
    fallidos = [t for t, ok in resultados if not ok]
    if fallidos:
        print(f"\n  {len(fallidos)} paso(s) con problemas. El resto si se completo.")
        return 1
    print(f"\n  {mensaje_ok}")
    return 0


def cmd_status():
    """Solo lectura en los 3 modulos: nadie escribe Excel, archivos ni
    tableros."""
    momento_inicio = datetime.now().timestamp()
    inicio = time.perf_counter()
    # Los 6 son de solo lectura y no dependen entre si: van en paralelo.
    trabajos = [
        (titulo, driver, args, False)
        for titulo, driver, args in (
            ("Centro de Costos -- status", DRIVER_CENTRO_COSTOS, ["status"]),
            ("Analisis Financiero -- status", DRIVER_ANALISIS_FINANCIERO, ["status"]),
            ("Reportes PDF -- status", DRIVER_REPORTES, ["status"]),
            ("Cotizador Historico -- status", DRIVER_COTIZADOR, ["status"]),
            # Pedido del usuario (2026-09-30): los presupuestos nuevos del
            # Formulador y los adjudicados que faltan en Analisis Financiero.
            ("Presupuestos del Formulador", DRIVER_ANALISIS_FINANCIERO, ["formulaciones"]),
            ("Flujo de Caja -- status", DRIVER_FLUJO_CAJA, ["status"]),
        )
    ]
    salidas = _ejecutar_varios(trabajos)
    resultados = [(titulo, ok) for titulo, ok, _ in salidas]
    _aviso_facturas(salidas[0][2], detenido=False)
    _aviso_presupuestos(salidas[4][2])

    # En 'status' ningun build se regenera, asi que todos saldran como "sin
    # cambios" -- sirve igual para ver cual falta, cuando se genero cada uno y
    # si tiene link registrado.
    _informe_tableros(momento_inicio)
    _bandeja(salida_cc=salidas[0][2], salida_reportes=salidas[2][2], salida_presupuestos=salidas[4][2])
    _informe_tiempos(time.perf_counter() - inicio)

    print("\n  Nada fue escrito. Para ejecutar de verdad: python driver.py run")
    return _resumir(resultados, "Los 6 pasos respondieron. Nada fue escrito.")


def _aviso_presupuestos(salida):
    """Si hay presupuestos del Formulador que revisar o cargar, dejarlo dicho
    al final, donde el agente lo ve junto con lo demas pendiente."""
    salida = salida or ""
    cargar = salida.count("[CARGAR]") + salida.count("[ELEGIR TAG]")
    novedades = salida.count("[NUEVO]") + salida.count("[CAMBIÓ]")
    if not (cargar or novedades):
        return
    print("\n" + "=" * 72)
    print("  PRESUPUESTOS DEL FORMULADOR -- para revisar con el usuario")
    print("=" * 72)
    if novedades:
        print(f"  - {novedades} presupuesto(s) nuevos o cambiados: resumirselos al usuario y luego")
        print("    'Registro_Analisis_Financiero/driver.py formulaciones revisadas'.")
    if cargar:
        print(f"  - {cargar} adjudicado(s) sin cargar en Analisis Financiero: confirmar el TAG con el")
        print("    usuario y usar 'driver.py formulaciones cargar <uid> <TAG>' (se aplica en el run).")


def cmd_run(publicar=True, con_pendientes=False):
    # Marca de tiempo previa a todo: sirve para distinguir que build/index.html
    # se regenero de verdad en esta corrida y cual quedo igual que antes.
    momento_inicio = datetime.now().timestamp()
    inicio = time.perf_counter()
    resultados = []

    # Primero, SIEMPRE, las facturas del Centro de Costos que faltan por
    # registrar (pedido del usuario, 2026-11-05). Solo lee, unos 3 s. Si hay
    # alguna sin datos, nada se escribe hasta completarlas (ver el docstring).
    ok_rev, salida_rev = _ejecutar(
        "Centro de Costos -- facturas que faltan por registrar (status)",
        DRIVER_CENTRO_COSTOS, ["status"], obligatorio=not con_pendientes,
    )
    if not ok_rev and not con_pendientes:
        print("\n  [DETENIDO] No se pudo revisar qué facturas faltan por registrar: no se escribió nada.")
        return 1
    if _aviso_facturas(salida_rev, detenido=not con_pendientes) and not con_pendientes:
        return CODIGO_FACTURAS_POR_REGISTRAR
    resultados.append(("Revisión de facturas del Centro de Costos por registrar", ok_rev))

    # 0. Presupuestos entregados por archivo (navegadores sin acceso a la
    #    carpeta): al repositorio del Formulador. Solo escribe en
    #    publicado/formulador/ con las mismas reglas del Formulador; si falla,
    #    no frena lo demas.
    ok_inc, _ = _ejecutar(
        "Presupuestos del Formulador -- incorporar entregas por archivo",
        DRIVER_ANALISIS_FINANCIERO, ["formulaciones", "incorporar"], obligatorio=False,
    )
    resultados.append(("Entregas de presupuestos por archivo", ok_inc))

    # 1. Centro de Costos. Su propio 'run' ya encadena Analisis Financiero
    #    (PASO 12d), el visualizador de CC (12c) y, dentro de AF, el
    #    visualizador de AF. Si esto falla no tiene sentido seguir.
    ok_cc, salida_cc = _ejecutar(
        "Centro de Costos -- run (encadena Analisis Financiero y sus 2 tableros)",
        # '--sin-intercambio': el procesador corre en el paso 4, despues del
        # Cotizador; sin el flag el CC le daria una vuelta extra (PASO 12e).
        DRIVER_CENTRO_COSTOS, ["run", "--sin-intercambio"], obligatorio=True,
    )
    resultados.append(("Centro de Costos + Analisis Financiero + tableros CC/AF", ok_cc))
    if not ok_cc:
        print("\n  [ERROR] Centro de Costos fallo: no se actualiza nada aguas abajo "
              "para no publicar tableros sobre datos a medio escribir.")
        return _resumir(resultados, "")

    # 2 y 3, EN PARALELO -- ninguno lee lo que el otro escribe:
    #   - El tablero del Cotizador lee el mismo Centro de Costos.xlsx que
    #     acaba de cambiar (era el eslabon que nadie regeneraba) y escribe
    #     solo dentro de Cotizador Historico/.
    #   - Reportes PDF solo LISTA los que quedaron desactualizados, leyendo el
    #     Excel de Analisis Financiero. No se generan solos a proposito: cada
    #     PDF lleva analisis redactado, no es una salida mecanica (ver
    #     Reportes_Analisis_Financiero).
    salidas = _ejecutar_varios([
        ("Cotizador Historico -- visualizador (el que nadie regeneraba)",
         DRIVER_COTIZADOR, ["visualizador"], False),
        ("Reportes PDF -- que quedo pendiente",
         DRIVER_REPORTES, ["status"], False),
        # Solo lectura, despues del run de AF: asi ve lo que ese run ya aplico.
        ("Presupuestos del Formulador", DRIVER_ANALISIS_FINANCIERO, ["formulaciones"], False),
    ])
    resultados.append(("Tablero Cotizador Historico", salidas[0][1]))
    resultados.append(("Estado de reportes PDF", salidas[1][1]))
    resultados.append(("Presupuestos del Formulador", salidas[2][1]))
    salida_rep = salidas[1][2]
    _aviso_presupuestos(salidas[2][2])

    # 4. Carpeta de intercambio: todo lo publicado para las demas
    #    herramientas (requerimientos, lista de proyectos de AF con su sesgo,
    #    precios de referencia, Sistema QUEMPIN, registro de proyectos y
    #    estado.json) sale de lo que se acaba de actualizar. Nunca frena.
    ok_inter, _ = _ejecutar(
        "Carpeta de intercambio -- procesador (vuelta completa)",
        PROCESADOR_INTERCAMBIO, ["--forzar"], obligatorio=False,
    )
    resultados.append(("Carpeta de intercambio", ok_inter))

    # 5. Flujo de Caja: Excel y tablero, desde lo que el procesador acaba de
    #    publicar y la foto del Centro de Costos del paso 1. Nunca frena.
    ok_flujo, _ = _ejecutar(
        "Flujo de Caja -- run (Excel y tablero)",
        DRIVER_FLUJO_CAJA, ["run"], obligatorio=False,
    )
    resultados.append(("Flujo de Caja", ok_flujo))

    # 6. Oportunidades en Mercado Público: consulta la API y arma su tablero con
    #    la Planilla recién publicada por el procesador. Nunca frena.
    #    El PC de apoyo no tiene el ticket (es personal): lo suyo saldria de la cache, mas vieja que lo publicado.
    if relevo.es_apoyo():
        ok_op = False
        print("\n  Oportunidades: lo actualiza el PC principal (tiene el ticket de Mercado Público).")
    else:
        ok_op, _ = _ejecutar(
            "Oportunidades en Mercado Público -- tablero (consulta la API)",
            BUILD_OPORTUNIDADES, [], obligatorio=False,
        )
        resultados.append(("Tablero de Oportunidades", ok_op))

    regenerados = _informe_tableros(momento_inicio)
    if publicar:
        resultados.append(("Publicar tableros en GitHub Pages", _publicar(regenerados)))
    if ok_op:
        resultados.append(("Alertas de Oportunidades por correo", _alertas_oportunidades()))
    _bandeja(salida_cc=salida_cc, salida_reportes=salida_rep, salida_presupuestos=salidas[2][2])
    _informe_tiempos(time.perf_counter() - inicio)

    codigo = _resumir(resultados, "Todos los modulos y tableros quedaron al dia"
                      + (" y publicados." if publicar else " en disco (sin publicar, a pedido)."))

    print("\n  Falta para cerrar la actualizacion:")
    if not publicar and regenerados:
        print("   - PUBLICAR los tableros regenerados (se pidio --sin-publicar).")
    if "pendiente" in salida_rep.lower() or "desactualizad" in salida_rep.lower():
        print("   - Generar los reportes PDF pendientes: /Reportes_Analisis_Financiero run")
    return codigo


# El procesador del intercambio también consulta la API de Mercado Público (su
# monitor). Si las dos tareas arrancan juntas (al encender el equipo corren
# las que se perdieron), la API rechaza las consultas simultáneas: se espera a
# que el procesador suelte su candado, que vence a los 30 minutos. Desde el 2026-11-11 el candado está fuera de
# OneDrive (procesar.RUTA_CANDADO; test_el_driver_espera_el_mismo_candado), y mientras el tablero consulta, el
# procesador deja su turno de Mercado Público para después (mercado_publico.usando_api).
CANDADO_PROCESADOR = (Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
                      / "QUEMPIN" / "procesador.lock")
ESPERA_PROCESADOR_SEG = 15 * 60


def _esperar_procesador(dormir=time.sleep, reloj=time.monotonic):
    inicio = reloj()
    avisado = False
    while CANDADO_PROCESADOR.exists() and reloj() - inicio < ESPERA_PROCESADOR_SEG:
        try:
            if time.time() - CANDADO_PROCESADOR.stat().st_mtime > 30 * 60:
                break                          # candado vencido: el procesador no lo va a soltar
        except OSError:
            break
        if not avisado:
            print("  El procesador del intercambio está corriendo: se espera a que termine.")
            avisado = True
        dormir(15)


def _alertas_oportunidades():
    """Correo si hay oportunidades nuevas con nota 85 o más (las reglas y el
    tope semanal están en alertas_oportunidades.py). Un fallo no frena nada:
    lo no enviado se reintenta en la próxima vuelta."""
    if relevo.es_apoyo():
        print("  Los correos de alertas los manda el PC principal.")
        return True
    ok, _ = _ejecutar(
        "Oportunidades -- alertas por correo (nota 85 o más, con las bases revisadas)",
        ALERTAS_OPORTUNIDADES, ["enviar"], obligatorio=False,
    )
    return ok


def cmd_oportunidades(publicar=True):
    """Solo el tablero de Oportunidades en Mercado Público, a diario (pedido
    del usuario, 2026-10-13: las licitaciones cierran en días y la corrida
    completa es semanal). Lo corre la tarea «Oportunidades Mercado Publico
    QUEMPIN» (tarea_oportunidades.cmd). Si Mercado Público no respondió, el
    build arma el tablero con la caché (código 3) y aquí NO se publica: queda en
    línea el anterior, con su fecha a la vista."""
    inicio = time.perf_counter()
    _esperar_procesador()
    ok, salida = _ejecutar(
        "Oportunidades en Mercado Público -- tablero (consulta la API)",
        BUILD_OPORTUNIDADES, [], obligatorio=False,
    )
    resultados = [("Tablero de Oportunidades al día", ok)]
    if not ok:
        print("\n  [WARN] El tablero no quedó al día (ver arriba): no se publica ni se envían alertas; queda en línea el anterior.")
    else:
        if publicar:
            resultados.append(("Publicar en GitHub Pages", _publicar(["op"])))
        resultados.append(("Alertas por correo", _alertas_oportunidades()))
    _informe_tiempos(time.perf_counter() - inicio)
    return _resumir(resultados, "Tablero de Oportunidades al día" + (" y publicado." if publicar else " en disco (sin publicar)."))


def main():
    comandos = ("status", "run", "oportunidades")
    if len(sys.argv) < 2 or sys.argv[1] not in comandos:
        print("Uso: python driver.py [status|run [--sin-publicar] [--con-pendientes]|oportunidades [--sin-publicar]]")
        return 2
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    if sys.argv[1] == "status":
        return cmd_status()
    if sys.argv[1] == "oportunidades":
        return relevo.con_turno("oportunidades", lambda: cmd_oportunidades(publicar="--sin-publicar" not in sys.argv[2:]),
                                ESPERA_TURNO_SEG, CODIGO_SIN_TURNO)
    return relevo.con_turno("finanzas", lambda: cmd_run(publicar="--sin-publicar" not in sys.argv[2:],
                                                        con_pendientes="--con-pendientes" in sys.argv[2:]),
                            ESPERA_TURNO_SEG, CODIGO_SIN_TURNO)


if __name__ == "__main__":
    raise SystemExit(main())
