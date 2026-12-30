# -*- coding: utf-8 -*-
"""
build_visualizador.py -- genera el visualizador web de Análisis Financiero,
para Chile y para Perú (un solo build y un solo template.html, parametrizados
por país -- unificado el 2026-09-21; antes Perú tenía una copia completa de
los dos archivos y ya había divergido una vez, 2026-08-31).

Las hojas "Indicadores"/"Clientes" de Análisis de Proyectos.xlsx son 100%
formulas que analisis_financiero.py reescribe en cada corrida -- openpyxl
nunca las calcula, asi que su valor cacheado queda obsoleto justo despues de
guardar. Este script NUNCA lee esas celdas: toma las columnas manuales de
"Proyectos" y la hoja "Detalle Costos Reales" (100% valores) y le pide cada
KPI a analisis_financiero.calcular_kpis_proyecto() / calcular_clientes() --
la misma implementación que usan los reportes PDF. Aquí solo se traduce el
resultado a las claves cortas del snapshot y se agrega lo que depende de
toda la cartera (peso en cartera, cobertura, totales).

Ver docs/specs/2026-07-23-analisis-financiero-visualizador-web-
design.md para el diseno original.
"""

import importlib.util
import io
import json
import re
import sys
from datetime import date, datetime
from itertools import combinations
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Sistema"))
import analisis_financiero as af  # noqa: E402

import esquemas  # noqa: E402  (Sistema Intercambio, en sys.path desde analisis_financiero)

RAIZ = Path(__file__).resolve().parent  # Sistema Analisis Financiero/Visualizador Web/

# Candado (2026-10-05): los datos van cifrados con la contraseña de los tableros.
sys.path.insert(0, str(RAIZ.parents[1] / "Visualizador Web"))
import candado  # noqa: E402
RUTA_TEMPLATE = RAIZ / "template.html"
# Pestaña «Ingresar datos» (2026-10-02): su lógica vive en ingreso.js (probada
# con Node) y valida cada envío con el mismo esquemas.js del catálogo del
# Intercambio -- el original, no una copia. Los dos se insertan en el tablero.
RUTA_INGRESO_JS = RAIZ / "ingreso.js"
RUTA_ESQUEMAS_JS = af.pf.RAIZ_SISTEMA_INTERCAMBIO / "esquemas.js"
# El pulso del procesador del intercambio (2026-10-08): la misma regla que usa el
# Formulador para avisar que está detenido, en un solo archivo.
RUTA_PULSO_JS = af.pf.RAIZ_SISTEMA_INTERCAMBIO / "pulso.js"

# Rutas de Chile como constantes de módulo (los tests las reemplazan con
# monkeypatch); las de Perú viven en PAISES_VIZ["PE"].
RUTA_EXCEL = af.RUTA_EXCEL
RUTA_DATA_JSON = RAIZ / "data" / "analisis-financiero.json"
RUTA_BUILD_HTML = RAIZ / "build" / "index.html"
RAIZ_REPORTES = af.RAIZ_DATOS / "Reportes"

URL_PLANILLA_PENDIENTE = (
    "https://quempinspa2020.sharepoint.com/:x:/r/_layouts/15/Doc.aspx"
    "?sourcedoc=%7BB2E1D086-F77F-4668-9CC8-39E0836CD0F5%7D"
    "&file=An%C3%A1lisis%20de%20Proyectos%202026.xlsx"
    "&action=default&mobileredirect=true"
)

_RAIZ_VIZ_PERU = af.PAISES["PE"]["raiz_visualizador_web"]
# Lo único que cambia entre países. "nav_activo" es la subruta publicada del
# tablero (la pestaña que se marca activa en la navegación entre tableros).
PAISES_VIZ = {
    "CL": {
        "titulo": "Análisis Financiero",
        "moneda": {"simbolo": "$", "locale": "es-CL"},
        "nav_activo": "analisis-financiero",
        "url_planilla": URL_PLANILLA_PENDIENTE,
        # Solo Chile: el buzón del Intercambio lo atiende el Análisis
        # Financiero de Chile (Perú no tiene intercambio).
        "ingreso": True,
    },
    "PE": {
        "titulo": "Análisis Financiero Perú",
        "moneda": {"simbolo": "S/", "locale": "es-PE"},
        "nav_activo": "analisis-financiero-peru",
        # Perú no tiene todavía un link de SharePoint para su planilla.
        "url_planilla": None,
        "ruta_excel": af.PAISES["PE"]["ruta_excel_af"],
        "ruta_data_json": _RAIZ_VIZ_PERU / "data" / "analisis-financiero-peru.json",
        "ruta_build_html": _RAIZ_VIZ_PERU / "build" / "index.html",
        "raiz_reportes": _RAIZ_VIZ_PERU.parent / "Reportes",
    },
}


def _rutas(pais: str) -> dict:
    """Rutas de entrada/salida del país -- las de Chile se leen en el momento
    de las constantes de módulo, para que el monkeypatch de los tests valga."""
    if pais == "CL":
        return {
            "ruta_excel": RUTA_EXCEL, "ruta_data_json": RUTA_DATA_JSON,
            "ruta_build_html": RUTA_BUILD_HTML, "raiz_reportes": RAIZ_REPORTES,
        }
    cfg = PAISES_VIZ[pais]
    return {k: cfg[k] for k in ("ruta_excel", "ruta_data_json", "ruta_build_html", "raiz_reportes")}


# Clave corta del snapshot -> encabezado real de la hoja "Proyectos".
CLAVE_POR_ENCABEZADO = {
    "TAG proyecto": "tag",
    "Nombre del proyecto": "nombre",
    "Cliente": "cliente",
    "Categoría": "categoria",
    "% Avance": "avance",
    "Fecha de inicio": "fecha_inicio",
    "Fecha de cierre": "fecha_cierre",
    "Monto de Venta (sin IVA)": "monto_venta",
    "Costos Materiales Proyectados": "materiales_proy",
    "Costos Equipos Proyectados": "equipos_proy",
    "Mano de Obra Proyectada": "mo_proy",
    "Otros Costos Proyectados": "otros_proy",
    "Mano de Obra Real": "mo_real",
}
# Sufijo de categoría en 'Indicadores' -> clave corta del snapshot.
CLAVE_CATEGORIA = {"Materiales": "materiales", "Equipos": "equipos", "MO": "mo", "Otros": "otros"}


def _valores_por_encabezado(p: dict) -> dict:
    """El dict de claves cortas de leer_proyectos, keyed por encabezado --
    la entrada que espera af.calcular_kpis_proyecto."""
    return {encabezado: p.get(clave) for encabezado, clave in CLAVE_POR_ENCABEZADO.items()}


def _req(valor) -> str | None:
    """N° de requerimiento como texto de dígitos («280»), o None: la celda
    puede traer 280, 280.0 o «280»."""
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        return str(int(valor)) if float(valor).is_integer() and valor > 0 else None
    texto = str(valor).strip()
    if re.fullmatch(r"\d{3,4}t", texto, re.IGNORECASE):     # N° temporal «001t» (2026-11-09)
        return texto.lower()
    return texto if texto.isdigit() else None


def leer_proyectos(ws_proyectos) -> list[dict]:
    """Lee todas las filas validas (TAG y Nombre no vacios) de 'Proyectos'
    con sus columnas manuales crudas -- solo lectura, nunca toca el Excel.
    También el N° de requerimiento (2026-10-06): con él la ficha enlaza al
    proyecto en el Formulador."""
    col_req = (af.HEADERS_PROYECTOS.index(af.pf.COLUMNA_REQ) + 1) if af.pf.COLUMNA_REQ in af.HEADERS_PROYECTOS else None
    proyectos = []
    for fila in range(2, ws_proyectos.max_row + 1):
        valores = af.valores_fila_proyectos(ws_proyectos, fila)
        if not valores["TAG proyecto"] or not valores["Nombre del proyecto"]:
            continue
        p = {"fila": fila}
        p.update({clave: valores[encabezado] for encabezado, clave in CLAVE_POR_ENCABEZADO.items()})
        p["req"] = _req(ws_proyectos.cell(row=fila, column=col_req).value) if col_req else None
        # Pedido del usuario (2026-11-05): el tablero muestra «270 - Caldera
        # Valdivia» (TAG + apodo) en gráficos, tablas y menús; el nombre del
        # Excel queda en 'nombre_proyecto'.
        col_apodo = af.HEADERS_PROYECTOS.index("Apodo") + 1
        p["apodo"] = ws_proyectos.cell(row=fila, column=col_apodo).value
        p["nombre_proyecto"] = p["nombre"]
        p["nombre"] = af.etiqueta_proyecto(p["tag"], p["nombre"], p["apodo"])
        proyectos.append(p)
    return proyectos


def es_proyecto_completo(p: dict) -> bool:
    """Aplica la regla unica de completitud (af.CAMPOS_MANUALES_REQUERIDOS),
    la misma que decide si un proyecto genera reporte PDF. Ver la nota en
    analisis_financiero.py, seccion "COMPLETITUD DE UN PROYECTO"."""
    return af.tiene_datos_completos(_valores_por_encabezado(p).get)


def campos_faltantes(p: dict) -> list[str]:
    """Que le falta a un proyecto pendiente, con los nombres de columna de la
    planilla -- misma regla que es_proyecto_completo (af.campos_faltantes)."""
    return af.campos_faltantes(_valores_por_encabezado(p).get)


def es_gastos_generales(p: dict) -> bool:
    """El bucket de gastos internos nunca tiene venta (ver
    af.CATEGORIA_GASTOS_GENERALES): no es un proyecto 'pendiente de
    completar' ni cuenta en la cobertura del analisis."""
    return p["categoria"] == af.CATEGORIA_GASTOS_GENERALES


def _orden_pendiente(p: dict):
    """Primero lo que mas venta deja fuera del analisis; los que ni siquiera
    tienen venta cargada, al final. A igual venta, el que menos le falta."""
    venta = p["monto_venta"]
    return (venta is None, -(venta or 0), len(p["campos_faltantes"]), p["nombre"])


def sumar_costos_reales_por_bucket(ws_detalle, tag: str) -> dict:
    """Recomputa las 3 sumas que en 'Proyectos' son SUMIFS hacia 'Detalle
    Costos Reales' -- lee esa hoja directo (100% valores) en vez de confiar
    en el cache de la formula."""
    sumas = {"Materiales": 0.0, "Equipos": 0.0, "Otros": 0.0}
    for fila in range(2, ws_detalle.max_row + 1):
        fila_tag = af.tag_de_celda(ws_detalle.cell(row=fila, column=1).value)
        bucket = ws_detalle.cell(row=fila, column=3).value
        total = ws_detalle.cell(row=fila, column=4).value
        if fila_tag == tag and bucket in sumas and total is not None:
            sumas[bucket] += total
    return sumas


def leer_detalle_subcategorias(ws_detalle) -> dict[str, list[dict]]:
    """Agrupa 'Detalle Costos Reales' por TAG con el detalle de subcategoria
    -- recomputa '% del Total Real del proyecto' en Python en vez de confiar
    en el valor ya escrito en la columna E, mismo principio que
    sumar_costos_reales_por_bucket (nunca fiarse de un valor cacheado del
    Excel, aunque acá sea un literal y no una fórmula)."""
    filas_por_tag: dict[str, list[dict]] = {}
    for fila in range(2, ws_detalle.max_row + 1):
        tag = af.tag_de_celda(ws_detalle.cell(row=fila, column=1).value)
        total = ws_detalle.cell(row=fila, column=4).value
        if not tag or total is None:
            continue
        filas_por_tag.setdefault(tag, []).append({
            "subcategoria": ws_detalle.cell(row=fila, column=2).value,
            "bucket": ws_detalle.cell(row=fila, column=3).value,
            "total": total,
        })

    resultado: dict[str, list[dict]] = {}
    for tag, filas in filas_por_tag.items():
        total_proyecto = sum(f["total"] for f in filas)
        resultado[tag] = [
            dict(f, pct=(f["total"] / total_proyecto) if total_proyecto else None)
            for f in filas
        ]
    return resultado


def calcular_peso_cartera(proyectos: list[dict]) -> dict[str, float | None]:
    """Peso del proyecto en la cartera de ventas (%) -- ver
    af.calcular_peso_cartera: el denominador son TODOS los proyectos con
    venta cargada, completos o no, igual que la fórmula de Excel."""
    return af.calcular_peso_cartera({p["tag"]: p["monto_venta"] for p in proyectos})


def _fecha_str(valor):
    """Convierte un valor de celda de fecha (datetime, o ya string, o None)
    a 'DD-MM-AAAA' (pedido del usuario 2026-07-28) o None -- nunca deja
    pasar un datetime crudo hacia el JSON del snapshot (json.dump explota con
    TypeError). Solo se muestran como texto, nunca se ordena por ellas."""
    if valor is None:
        return None
    if hasattr(valor, "strftime"):
        return valor.strftime("%d-%m-%Y")
    return str(valor)


def calcular_kpis_proyecto(p: dict, costos_reales: dict, hoy: date | None = None) -> dict:
    """KPIs del proyecto para el snapshot: pide cada valor a
    af.calcular_kpis_proyecto (única implementación, compartida con el Excel
    vía test de contrato y con los reportes PDF) y lo traduce a claves
    cortas. Agrega las alertas del proyecto."""
    valores = _valores_por_encabezado(p)
    k = af.calcular_kpis_proyecto(valores, costos_reales, hoy)

    def por_categoria(prefijo, sufijo=""):
        return {corta: k[f"{prefijo}{larga}{sufijo}"] for larga, corta in CLAVE_CATEGORIA.items()}

    avance = p["avance"]
    venta = k["Monto de Venta (sin IVA)"]
    return {
        "tag": p["tag"], "nombre": p["nombre"], "cliente": p["cliente"], "avance": avance,
        "req": p.get("req"),
        "en_curso": avance is not None and avance < 1,
        "fecha_inicio": _fecha_str(p["fecha_inicio"]), "fecha_cierre": _fecha_str(p["fecha_cierre"]),
        "categoria": p["categoria"],
        "monto_venta": p["monto_venta"],
        "total_proyectado": k["Total Proyectado"],
        "total_real": k["Total Real"],
        # A la fecha: lo gastado hasta hoy contra la venta completa.
        "margen_real": k["Margen Real"],
        "margen_neto_pct": k["Margen neto %"],
        "desviacion_pct": k["Desviación % (Real vs Proyectado)"],
        # Al cierre: lo que usa la Nota (igual al real si el avance es 100%).
        "costo_estimado_cierre": k["Costo estimado al cierre"],
        "margen_estimado_cierre": k["Margen estimado al cierre"],
        "margen_estimado_cierre_pct": k["Margen estimado al cierre %"],
        "desviacion_estimada_cierre_pct": k["Desviación estimada al cierre %"],
        "margen_cierre_pct_indice": k["Margen al cierre % (escenario índice de costo)"],
        "nota": k["Nota del Proyecto"],
        "evaluacion": k["Evaluación"],
        "costos_proyectados": {
            "materiales": p["materiales_proy"], "equipos": p["equipos_proy"],
            "mo": p["mo_proy"], "otros": p["otros_proy"],
        },
        "costos_reales": {
            "materiales": k["Costos Materiales Reales"], "equipos": k["Costos Equipos Reales"],
            "mo": k["Mano de Obra Real"], "otros": k["Otros Costos Reales"],
        },
        "costo_pct_venta": por_categoria("Costo ", " % de venta"),
        "estructura_pct": por_categoria("Estructura % "),
        "desviacion_pct_categoria": por_categoria("Desviación % "),
        "ahorro_sobrecosto": por_categoria("Ahorro/Sobrecosto "),
        "ahorro_sobrecosto_total": k["Ahorro/Sobrecosto Total"],
        "margen_por_dia": k["Margen por día de ejecución"],
        "error_presupuesto_pct": k["Error del presupuesto %"],
        # Ficha del proyecto (2026-10-05): contra qué se compara el cierre y de
        # dónde salen los puntos de la Nota. Todo sale de af; el JS solo lo dibuja.
        "margen_proyectado": k["Margen Proyectado"],
        "margen_proyectado_pct": (k["Margen Proyectado"] / venta)
        if venta and k["Margen Proyectado"] is not None else None,
        # Cuánto más (o menos) margen deja el cierre que el presupuesto.
        "margen_vs_presupuesto": (k["Margen estimado al cierre"] - k["Margen Proyectado"])
        if k["Margen estimado al cierre"] is not None and k["Margen Proyectado"] is not None else None,
        "presupuesto_gastado_pct": (k["Total Real"] / k["Total Proyectado"])
        if k["Total Proyectado"] and k["Total Real"] is not None else None,
        # Escenario pesimista en pesos (el % ya viaja en margen_cierre_pct_indice).
        "costo_cierre_pesimista": af.costo_al_cierre_indice(k["Total Real"], avance),
        "nota_puntos": af.componentes_nota(k["Margen estimado al cierre %"], k["Desviación estimada al cierre %"])
        if k["Nota del Proyecto"] is not None else None,
        "alertas": af.alertas_proyecto(valores, k, hoy),
        # Para calcular_clientes: la salida completa del módulo compartido.
        "_kpis_af": k,
    }


percentil_inclusivo = af.percentil_inclusivo


def calcular_clientes(kpis_proyectos_completos: list[dict]) -> list[dict]:
    """Clientes del snapshot: af.calcular_clientes (la misma que la hoja
    'Clientes' y los reportes) traducida a claves cortas. Solo cuentan los
    proyectos completos -- un proyecto incompleto de un cliente no
    contamina sus números, como si todavia no existiera."""
    filas = af.calcular_clientes([k["_kpis_af"] for k in kpis_proyectos_completos])
    return [{
        "cliente": f["Cliente"],
        "n_proyectos": f["N° de proyectos"],
        "venta_acumulada": f["Venta acumulada (sin IVA)"],
        "margen_acumulado": f["Margen acumulado"],
        "margen_pct": f["Margen %"],
        "recurrente": f["Cliente recurrente"] == "Sí",
        "clasificacion": f["Clasificación"],
    } for f in filas]


def calcular_categorias(kpis_proyectos_completos: list[dict]) -> list[dict]:
    """Agrupa los proyectos completos por 'categoria'. Un proyecto sin
    categoria asignada cae en "Sin categoría" en vez de excluirse. El margen
    es el estimado al cierre (el mismo que usa la Nota) y el margen % se
    pondera por venta, no se promedia."""
    por_categoria: dict[str, list[dict]] = {}
    for kpi in kpis_proyectos_completos:
        categoria = kpi["categoria"] or "Sin categoría"
        por_categoria.setdefault(categoria, []).append(kpi)

    filas = []
    for categoria, kpis in por_categoria.items():
        n = len(kpis)
        venta = sum(k["monto_venta"] for k in kpis)
        margen = sum(k["margen_estimado_cierre"] for k in kpis)
        notas = [k["nota"] for k in kpis if k["nota"] is not None]
        filas.append({
            "categoria": categoria,
            "n_proyectos": n,
            "venta_total": venta,
            "margen_estimado_total": margen,
            "margen_pct": (margen / venta) if venta else None,
            "nota_promedio": (sum(notas) / len(notas)) if notas else None,
            "tags_proyectos": [k["tag"] for k in kpis],
        })
    return filas


# ── PESTAÑA «INGRESAR DATOS» (2026-10-02) ───────────────────────────────────
# Qué campos se ingresan, de qué tipo y en qué orden lo decide
# presupuestos_formulador.CAMPOS_TABLERO (el mismo que aplica los envíos); aquí
# solo se agrega cómo se rotulan en la pestaña y cuáles no se muestran.
#
# N° Requerimiento sale de la pestaña (pedido del usuario, 2026-10-05: «no
# aporta»). El canal lo sigue aceptando: lo completan los envíos del
# Formulador (`proyecto.req`) y un `datos-proyecto` que lo traiga.
FUERA_DE_LA_PESTANA = {af.pf.COLUMNA_REQ, af.pf.COLUMNA_APODO}
ROTULOS_INGRESO = {
    "% Avance": ("Avance y plazos", "% Avance"),
    "Fecha de inicio": ("Avance y plazos", "Inicio"),
    "Fecha de cierre": ("Avance y plazos", "Cierre"),
    af.pf.CLAVE_VENTA: ("Venta", "Venta sin IVA"),
    "Materiales": ("Costos proyectados", "Materiales"),
    "Equipos": ("Costos proyectados", "Equipos"),
    "Mano de Obra": ("Costos proyectados", "Mano de obra"),
    "Otros": ("Costos proyectados", "Otros"),
    "Mano de Obra Real": ("Costo real", "Mano de obra real"),
}


def _valor_para_mensaje(valor):
    """Una celda en la forma en que el tablero la muestra y la devuelve como
    'lo que se vio' (reemplaza): fechas AAAA-MM-DD, números tal cual, y un
    texto escrito a mano como texto. Nunca un datetime (no es JSON)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, bool):
        return str(valor)
    if isinstance(valor, (int, float)):
        return int(valor) if float(valor).is_integer() else valor
    return str(valor)


def datos_para_ingreso(ws_proyectos, proyectos: list[dict]) -> dict:
    """Lo que necesita la pestaña: los campos (desde CAMPOS_TABLERO), cada
    proyecto con sus valores actuales y lo que le falta para entrar al
    análisis, y lo necesario para armar y validar el mensaje sin copiar nada
    en el JavaScript."""
    columna = {nombre: idx for idx, nombre in enumerate(af.HEADERS_PROYECTOS, start=1)}
    requeridas = set(af.CAMPOS_MANUALES_REQUERIDOS)
    campos = [{
        "clave": clave, "columna": col, "tipo": tipo,
        "grupo": ROTULOS_INGRESO[clave][0], "etiqueta": ROTULOS_INGRESO[clave][1],
        "requerido": col in requeridas, "positivo": clave == af.pf.CLAVE_VENTA,
    } for clave, (col, tipo) in af.pf.CAMPOS_TABLERO.items() if clave not in FUERA_DE_LA_PESTANA]
    filas = []
    for p in proyectos:
        valores = {c["clave"]: _valor_para_mensaje(ws_proyectos.cell(row=p["fila"], column=columna[c["columna"]]).value)
                   for c in campos}
        gastos_generales = es_gastos_generales(p)
        filas.append({
            "tag": af.pf.normalizar_tag(p["tag"]), "nombre": p["nombre"], "cliente": p["cliente"],
            "categoria": p["categoria"], "gastos_generales": gastos_generales,
            "faltan": [] if gastos_generales else [c["clave"] for c in campos
                                                   if c["requerido"] and valores[c["clave"]] is None],
            "valores": valores,
        })
    paquete = esquemas.paquete()
    return {
        "generado": datetime.now().astimezone().isoformat(timespec="seconds"),
        "esquema": af.pf.intercambio.ESQUEMA, "tipo": af.pf.TIPO_DATOS, "destino": af.pf.DESTINO,
        "herramienta": af.pf.HERRAMIENTA_TABLERO, "patron_tag": af.pf.PATRON_TAG.pattern,
        "campos": campos,
        "proyectos": filas,
        "tags": [f["tag"] for f in filas],
        # Solo lo necesario para validar el envío en el navegador.
        "esquemas": {"sobreMensaje": paquete["sobreMensaje"],
                     "mensajes": {af.pf.TIPO_DATOS: paquete["mensajes"][af.pf.TIPO_DATOS]}},
    }


def ruta_pdf_reporte(clave: str, raiz_reportes: Path) -> Path:
    """Donde vive el PDF de 'proyecto:<TAG>' o 'categoria:<nombre>'."""
    tipo, identificador = clave.split(":", 1)
    return raiz_reportes / ("Proyectos" if tipo == "proyecto" else "Categorías") / f"{identificador}.pdf"


def reportes_pdf_publicables(proyectos: list[dict], categorias: list[dict], raiz_reportes: Path | None = None,
                             desactualizados: set[str] | None = None) -> dict[str, dict]:
    """Los reportes PDF que existen de estos proyectos y categorías:
    clave -> {archivo, fecha, desactualizado}.

    Hasta el 2026-10-08 cada PDF viajaba en base64 dentro de los datos: eran
    el 97 % del tablero (1,7 MB de 1,76) y se bajaban enteros aunque nadie
    abriera un reporte. Ahora build() deja cada uno cifrado en
    build/reportes/<huella>.json y el tablero lo baja al abrirlo. 'fecha' es
    la del archivo y 'desactualizado' dice si sus datos cambiaron después (None
    si no se sabe). La ausencia de una clave sigue siendo "sin reporte". Nunca
    escribe ni modifica ningún PDF, solo lee."""
    raiz = raiz_reportes if raiz_reportes is not None else RAIZ_REPORTES
    reportes: dict[str, dict] = {}
    if not raiz.exists():
        return reportes
    claves = [f"proyecto:{p['tag']}" for p in proyectos] + [f"categoria:{c['categoria']}" for c in categorias]
    for clave in claves:
        ruta = ruta_pdf_reporte(clave, raiz)
        if not ruta.exists():
            continue
        reportes[clave] = {
            "archivo": candado.nombre_archivo(ruta.read_bytes()),
            "fecha": datetime.fromtimestamp(ruta.stat().st_mtime).strftime("%d-%m-%Y"),
            "desactualizado": None if desactualizados is None else clave in desactualizados,
        }
    return reportes


def _reportes_desactualizados() -> set[str] | None:
    """Claves de los reportes PDF cuyos datos cambiaron desde que se
    generaron, según el manifiesto del skill Reportes_Analisis_Financiero
    (lo mismo que avisa el run de Centro de Costos). Best-effort: None si no
    se puede saber, y el tablero solo muestra la fecha. Se carga con un nombre
    propio para no chocar con los otros driver.py en sys.modules."""
    ruta = RAIZ.parent / ".claude" / "skills" / "Reportes_Analisis_Financiero" / "driver.py"
    try:
        spec = importlib.util.spec_from_file_location("_af_driver_reportes", ruta)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return set(modulo.calcular_reportes_pendientes())
    except Exception:  # noqa: BLE001 -- nunca frena el tablero
        return None


def escribir_reportes_cifrados(reportes: dict[str, dict], raiz_reportes: Path, carpeta_build: Path) -> int:
    """Deja cada reporte citado en <carpeta_build>/reportes/, cifrado con la
    contraseña de los tableros, y borra los que ya no cita nadie. Devuelve
    cuántos quedaron."""
    destino = carpeta_build / candado.CARPETA_ARCHIVOS
    destino.mkdir(parents=True, exist_ok=True)
    vigentes = set()
    for clave, meta in reportes.items():
        datos = ruta_pdf_reporte(clave, raiz_reportes).read_bytes()
        if candado.nombre_archivo(datos) != meta["archivo"]:
            raise RuntimeError(f"el PDF de {clave} cambió durante el build: vuelve a correrlo")
        ruta = carpeta_build / meta["archivo"]
        vigentes.add(ruta.name)
        if not ruta.exists():   # mismo nombre = mismo contenido: no se vuelve a cifrar
            ruta.write_text(candado.cifrar_bytes(datos), encoding="utf-8")
    for viejo in destino.glob("*.json"):
        if viejo.name not in vigentes:
            viejo.unlink()
    return len(vigentes)


# ── EL AÑO DE CADA PROYECTO (2026-12-30) ─────────────────────────────────────
# Dentro del Portal, el tablero muestra solo los proyectos del año elegido en su
# cabecera. Los totales de esos años se calculan aquí, con las mismas funciones
# que los de toda la cartera: el JavaScript solo elige cuál muestra.
ANIO_SIN_FECHA = 2026       # lo que no trae ninguna fecha (igual que filtro-anio.js)
ANIO_CORRELATIVO = 2027     # desde este año el N° lleva el año: 27001 -> 2027


def _anio_de_fecha(valor) -> int | None:
    if hasattr(valor, "year"):
        return valor.year
    texto = str(valor or "")
    m = re.match(r"(20\d\d)-\d\d", texto) or re.match(r"\d\d-\d\d-(20\d\d)", texto)
    return int(m.group(1)) if m else None


def anio_proyecto(p: dict, requerimientos: dict[str, dict] | None = None,
                  primer_costo: dict[str, int] | None = None) -> int:
    """El año de un proyecto, con la regla del Portal (js/anios.js): el de su N°
    si lo lleva (27001), el de la apertura de su requerimiento o, sin ella, el de
    su cierre. Si la Planilla no lo dice: su fecha de inicio, el año de su primer
    documento en el Centro de Costos o su fecha de cierre."""
    numero = p.get("req") or (str(p["tag"]) if str(p["tag"]).isdigit() else None)
    if numero and numero.isdigit() and 9999 < int(numero) < 100000 and 2000 + int(numero) // 1000 >= ANIO_CORRELATIVO:
        return 2000 + int(numero) // 1000
    r = (requerimientos or {}).get(numero) or {}
    return (_anio_de_fecha(r.get("apertura")) or _anio_de_fecha(r.get("cierre")) or _anio_de_fecha(p.get("fecha_inicio"))
            or (primer_costo or {}).get(str(p["tag"])) or _anio_de_fecha(p.get("fecha_cierre")) or ANIO_SIN_FECHA)


def fechas_del_intercambio(raiz: Path | None) -> tuple[dict[str, dict], dict[str, int]]:
    """(requerimientos por N°, año del primer documento por TAG) desde lo
    publicado en el Intercambio. Sin la carpeta, vacíos: el año sale del libro."""
    if raiz is None:
        return {}, {}
    def datos(nombre):
        return (af.pf.intercambio.leer_publicacion(raiz, nombre) or {}).get("datos") or {}
    reqs = {str(r.get("numero")): r for r in datos("requerimientos").get("requerimientos") or []}
    primer: dict[str, int] = {}
    for d in datos("documentos-proyecto").get("documentos") or []:
        anio = _anio_de_fecha(d.get("fecha"))
        if anio and d.get("tag"):
            primer[str(d["tag"])] = min(anio, primer.get(str(d["tag"]), anio))
    return reqs, primer


def resumen_cartera(proyectos: list[dict], completos: list[dict]) -> dict:
    """Los totales de una cartera (toda o la de unos años): clientes,
    categorías, KPI, cobertura, sesgo, concentración y peso de cada proyecto.
    `completos` todavía con su '_kpis_af'."""
    clientes = calcular_clientes(completos)
    pendientes_por_cliente: dict[str, int] = {}
    for p in proyectos:
        if not es_proyecto_completo(p) and p["cliente"] and not es_gastos_generales(p):
            pendientes_por_cliente[p["cliente"]] = pendientes_por_cliente.get(p["cliente"], 0) + 1
    for c in clientes:
        c["proyectos_pendientes"] = pendientes_por_cliente.get(c["cliente"], 0)

    n_completos = len(completos)
    venta_total = sum(k["monto_venta"] for k in completos)
    margen_estimado_total = sum(k["margen_estimado_cierre"] for k in completos)
    notas = [k["nota"] for k in completos if k["nota"] is not None]
    # Cuanto de la cartera real queda dentro del analisis: sin este dato el
    # tablero no deja ver que parte de la venta cargada puede estar afuera.
    proyectos_de_venta = [p for p in proyectos if not es_gastos_generales(p)]
    # Análisis de cartera (fase 2): en qué se equivoca el presupuesto y de
    # cuántos clientes depende el ingreso. El sesgo mira TODOS los proyectos
    # (la función se queda con los terminados y completos); la concentración,
    # toda la venta cargada, también la de proyectos que aún no entran.
    ventas_por_cliente: dict[str, float] = {}
    for p in proyectos_de_venta:
        if p["cliente"] and p["monto_venta"]:
            ventas_por_cliente[p["cliente"]] = ventas_por_cliente.get(p["cliente"], 0.0) + p["monto_venta"]
    n_recurrentes = sum(1 for c in clientes if c["recurrente"])
    pesos = calcular_peso_cartera(proyectos)
    return {
        "cobertura": {
            "n_proyectos": len(proyectos_de_venta),
            "n_completos": n_completos,
            "venta_cargada_total": sum(p["monto_venta"] or 0 for p in proyectos_de_venta),
            "venta_completos": venta_total,
        },
        "kpis_proyectos": {
            "n_completos": n_completos,
            "monto_venta_total": venta_total,
            "costo_estimado_total": sum(k["costo_estimado_cierre"] for k in completos),
            "margen_estimado_total": margen_estimado_total,
            "margen_ponderado_pct": (margen_estimado_total / venta_total) if venta_total else None,
            "n_en_curso": sum(1 for k in completos if k["en_curso"]),
            "nota_promedio": (sum(notas) / len(notas)) if notas else None,
            "n_requiere_atencion": sum(1 for k in completos if k["evaluacion"] == "Requiere atención"),
            "n_con_alertas": sum(1 for k in completos if k["alertas"]),
        },
        "presupuesto": {"sesgo_categorias": af.sesgo_por_categoria([k["_kpis_af"] for k in completos])},
        "concentracion": af.concentracion_cartera(ventas_por_cliente),
        "clientes_resumen": {
            "n_clientes": len(clientes),
            "n_recurrentes": n_recurrentes,
            "tasa_recompra": (n_recurrentes / len(clientes)) if clientes else None,
        },
        "clientes": clientes,
        "categorias": calcular_categorias(completos),
        "peso_cartera": {k["tag"]: pesos.get(k["tag"]) for k in completos},
    }


def resumenes_por_anio(proyectos: list[dict], completos: list[dict], anio_por_tag: dict[str, int]) -> dict[str, dict]:
    """El resumen de cada selección posible de años que no son todos: clave
    '2025' o '2025+2026', y '' para ninguno (un año sin proyectos todavía)."""
    anios = sorted({anio_por_tag[p["tag"]] for p in proyectos if not es_gastos_generales(p)})
    salida = {}
    for n in range(len(anios)):
        for elegidos in combinations(anios, n):
            salida["+".join(map(str, elegidos))] = resumen_cartera(
                [p for p in proyectos if anio_por_tag[p["tag"]] in elegidos],
                [k for k in completos if anio_por_tag[k["tag"]] in elegidos])
    return salida


def extraer_datos_saneados(ruta_excel=None, pais: str = "CL", hoy: date | None = None) -> dict:
    """Arma el snapshot saneado completo: proyectos completos + sus KPIs y
    alertas, clientes (excluyendo incompletos), categorías, y la lista de
    proyectos pendientes de completar con qué les falta. `ruta_excel` es
    parametrizable para testear contra un workbook temporal, nunca el Excel
    real de la empresa."""
    rutas = _rutas(pais)
    ruta_excel = ruta_excel if ruta_excel is not None else rutas["ruta_excel"]
    cfg = PAISES_VIZ[pais]

    wb = openpyxl.load_workbook(str(ruta_excel), data_only=True)
    ws_proyectos = wb[af.HOJA_PROYECTOS]
    ws_detalle = wb[af.HOJA_DETALLE_COSTOS_REALES]

    proyectos = leer_proyectos(ws_proyectos)
    detalle_subcategorias_por_tag = leer_detalle_subcategorias(ws_detalle)

    completos = []
    pendientes = []
    for p in proyectos:
        if es_proyecto_completo(p):
            costos_reales = sumar_costos_reales_por_bucket(ws_detalle, p["tag"])
            kpi = calcular_kpis_proyecto(p, costos_reales, hoy)
            kpi["detalle_subcategorias"] = detalle_subcategorias_por_tag.get(p["tag"], [])
            completos.append(kpi)
        elif not es_gastos_generales(p):
            pendientes.append({
                "tag": p["tag"],
                "req": p.get("req"),
                "nombre": p["nombre"],
                "mensaje": f"{p['nombre']} — Falta ingresar información en 'Análisis de Proyectos'",
                "link": cfg["url_planilla"],
                "campos_faltantes": campos_faltantes(p),
                "monto_venta": p["monto_venta"],
                # Las alertas de fechas/avance valen aunque falten datos.
                "alertas": af.alertas_proyecto(_valores_por_encabezado(p), None, hoy),
            })
    pendientes.sort(key=_orden_pendiente)

    cartera = resumen_cartera(proyectos, completos)
    pesos = cartera.pop("peso_cartera")
    for k in completos:
        k["peso_cartera_pct"] = pesos.get(k["tag"])
    # Solo contra el libro real de Chile se pregunta qué reportes quedaron
    # desactualizados: un test con un Excel temporal no debe leer el manifiesto real.
    es_real = pais == "CL" and Path(ruta_excel).resolve() == Path(af.RUTA_EXCEL).resolve()
    reportes_pdf = reportes_pdf_publicables(completos, cartera["categorias"], rutas["raiz_reportes"],
                                            _reportes_desactualizados() if es_real else None)

    # El año de cada proyecto, para el selector del Portal
    requerimientos, primer_costo = fechas_del_intercambio(af.PAISES[pais].get("raiz_intercambio") if es_real else None)
    anio_por_tag = {p["tag"]: anio_proyecto(p, requerimientos, primer_costo) for p in proyectos}
    por_anio = resumenes_por_anio(proyectos, completos, anio_por_tag)
    for k in completos + pendientes:
        k["anio"] = anio_por_tag[k["tag"]]
    for k in completos:
        del k["_kpis_af"]
    ingreso = datos_para_ingreso(ws_proyectos, proyectos) if cfg.get("ingreso") else None
    for fila, p in zip((ingreso or {}).get("proyectos", []), proyectos):
        fila["anio"] = anio_por_tag[p["tag"]]

    return {
        "generado": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "pais": pais,
        "titulo": cfg["titulo"],
        "moneda": cfg["moneda"],
        "umbrales": {
            "excelente": af.UMBRAL_EXCELENTE, "bueno": af.UMBRAL_BUENO, "aprobado": af.UMBRAL_APROBADO,
            "sobrecosto_nota_cero": af.SOBRECOSTO_NOTA_CERO,
            "margen_objetivo": af.MARGEN_OBJETIVO_NOTA,
            # Pesos de la Nota: la ficha muestra sus puntos sobre 70 y sobre 30.
            "peso_rentabilidad": af.PESO_RENTABILIDAD_NOTA,
            "peso_control": af.PESO_DESVIACION_NOTA,
            "alerta_sobrecosto": af.UMBRAL_ALERTA_SOBRECOSTO,
            "alerta_costo_incompleto": af.UMBRAL_ALERTA_COSTO_INCOMPLETO,
        },
        **cartera,      # cobertura, kpis_proyectos, presupuesto, concentracion, clientes y categorias
        "por_anio": por_anio,
        "proyectos": completos,
        "pendientes": pendientes,
        "reportes_pdf": reportes_pdf,
        # Pestaña «Ingresar datos»: None en Perú (la pestaña no aparece).
        "ingreso": ingreso,
    }


def build(pais: str = "CL") -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        pass
    rutas = _rutas(pais)
    cfg = PAISES_VIZ[pais]
    if not rutas["ruta_excel"].exists():
        print(f"[ERROR] No existe el Excel: {rutas['ruta_excel']}")
        return 1
    if not RUTA_TEMPLATE.exists():
        print(f"[ERROR] No existe la plantilla: {RUTA_TEMPLATE}")
        return 1

    data = extraer_datos_saneados(rutas["ruta_excel"], pais=pais)

    rutas["ruta_data_json"].parent.mkdir(parents=True, exist_ok=True)
    with io.open(rutas["ruta_data_json"], "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    data_json_text = json.dumps(data, ensure_ascii=False)

    with io.open(RUTA_TEMPLATE, "r", encoding="utf-8") as f:
        template = f.read()
    for marcador in ("__AF_DATA_B64__", "__AF_TITULO__", "__AF_NAV_ACTIVO__", "__AF_ESQUEMAS_JS__", "__AF_PULSO_JS__",
                     "__AF_INGRESO_JS__"):
        if marcador not in template:
            print(f"[ERROR] template.html no tiene el placeholder {marcador}")
            return 1
    with io.open(RUTA_ESQUEMAS_JS, "r", encoding="utf-8") as f:
        esquemas_js = f.read()
    with io.open(RUTA_INGRESO_JS, "r", encoding="utf-8") as f:
        ingreso_js = f.read()
    with io.open(RUTA_PULSO_JS, "r", encoding="utf-8") as f:
        pulso_js = f.read()
    # Los dos scripts van primero: el sobre cifrado (candado.incrustar) es lo
    # último que se reemplaza, así ningún texto suyo puede pasar por un marcador.
    html = (
        template.replace("__AF_ESQUEMAS_JS__", esquemas_js)
        .replace("__AF_PULSO_JS__", pulso_js)
        .replace("__AF_INGRESO_JS__", ingreso_js)
        .replace("__AF_TITULO__", cfg["titulo"])
        .replace("__AF_NAV_ACTIVO__", cfg["nav_activo"])
    )
    try:
        html = candado.incrustar(html, "__AF_DATA_B64__", data_json_text)
    except (ValueError, candado.SinContrasena) as e:
        print(f"[ERROR] {e}")
        return 1

    rutas["ruta_build_html"].parent.mkdir(parents=True, exist_ok=True)
    try:
        n_reportes = escribir_reportes_cifrados(data["reportes_pdf"], rutas["raiz_reportes"],
                                                rutas["ruta_build_html"].parent)
    except (OSError, RuntimeError, candado.SinContrasena) as e:
        print(f"[ERROR] reportes PDF: {e}")
        return 1
    with io.open(rutas["ruta_build_html"], "w", encoding="utf-8") as f:
        f.write(html)

    print(f"OK ({pais}) — {len(data['proyectos'])} proyecto(s) completo(s), "
          f"{len(data['pendientes'])} pendiente(s), {len(data['clientes'])} cliente(s)")
    print(f"Snapshot: {rutas['ruta_data_json']}")
    print(f"Visualizador: {rutas['ruta_build_html']}")
    print(f"Reportes PDF cifrados aparte: {n_reportes} en "
          f"{rutas['ruta_build_html'].parent / candado.CARPETA_ARCHIVOS} (se publican junto al index.html)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(build(sys.argv[1] if len(sys.argv) > 1 else "CL"))
