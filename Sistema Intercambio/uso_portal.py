# -*- coding: utf-8 -*-
"""
uso_portal.py -- qué herramientas abre el equipo en el Portal (2026-11-09).

El Portal deja en `publicado/uso-portal/<dispositivo>.json` cuántas veces se
abrió cada herramienta o vista por día en ese navegador (anónimo: sin usuario).
Desde el 2026-12-18 cada navegador deja además 'eventos' (analítica de uso, opción B del usuario: contador
propio, sin servicios externos): clics por elemento, clics de rabia, clics sin respuesta, diálogos abiertos y
terminados, segundos activos y tiempo de carga. `resumen_semanal()` lo suma con los errores automáticos del buzón
y arma los «problemas para arreglar», ya escritos y ordenados; `publicar()` lo deja en
`publicado/uso-portal-resumen.json` (paso «uso-portal» del procesador, una vez por hora). Lo leen la vista «Uso del
Portal» y la revisión semanal (Visualizador Web/portal/docs/revision-semanal.md).

    py -3.14 uso_portal.py [--dias 30]       aperturas por herramienta (solo lee)
    py -3.14 uso_portal.py --problemas       los problemas para arreglar (solo lee)
    py -3.14 uso_portal.py --publicar        escribe publicado/uso-portal-resumen.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

CARPETA = "uso-portal"
PUBLICACION = "uso-portal-resumen"
SEP = "\u241f"                 # «ancla␟etiqueta» de un elemento o un diálogo
AQUI = Path(__file__).resolve().parent
PORTAL = AQUI.parent / "Visualizador Web" / "portal" / "index.html"

# Desde cuánto algo es un problema (con 5 personas, pocos casos ya dicen algo; menos que esto es ruido)
DIALOGO_MIN_ABIERTOS = 5        # un diálogo abierto menos veces no se juzga
DIALOGO_MAX_TERMINADOS = 0.6    # terminado en el 60 % de las veces o menos: problema
RABIA_MIN = 3
MUERTOS_MIN = 5
# Conexiones abierta en muchos días distintos (por navegador): la carpeta se desconecta. Se cuentan días y no
# aperturas (2026-12-28): un día de instalación o de pruebas (25-11: 37, 04-12: 38) disparaba solo el aviso.
CONEXIONES_DIAS_MIN = 8
CARGA_LENTA_MS = 5000
CARGA_MIN_MEDIDAS = 3
MAX_PROBLEMAS = 12
MAX_ELEMENTOS = 200


def leer(raiz: Path) -> list[dict]:
    """Los `datos` de cada navegador; un archivo a medio sincronizar se salta."""
    salida = []
    for f in sorted((Path(raiz) / "publicado" / CARPETA).glob("*.json")):
        try:
            sobre = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        datos = sobre.get("datos") if isinstance(sobre, dict) else None
        if isinstance(datos, dict) and isinstance(datos.get("dias"), list):
            salida.append(datos)
    return salida


def resumen(navegadores: list[dict], desde: date) -> dict:
    """{'aperturas': Counter(herramienta), 'navegadores': Counter(herramienta), 'total', 'activos'}."""
    aperturas, quienes = Counter(), Counter()
    activos = 0
    for nav in navegadores:
        vistas = set()
        for d in nav["dias"]:
            try:
                if date.fromisoformat(d["fecha"]) < desde:
                    continue
                n = int(d["aperturas"])
            except (KeyError, TypeError, ValueError):
                continue
            aperturas[d["herramienta"]] += n
            vistas.add(d["herramienta"])
        quienes.update(vistas)
        activos += bool(vistas)
    return {"aperturas": aperturas, "navegadores": quienes, "total": sum(aperturas.values()), "activos": activos}


# ---- Analítica de uso (2026-12-18) ------------------------------------------------------------------------------

def herramientas_del_registro(ruta: Path = PORTAL) -> dict:
    """{id: entrada} de las herramientas del registro del Portal. Sin el archivo (otro equipo, una prueba): {}."""
    try:
        html = Path(ruta).read_text(encoding="utf-8")
        m = re.search(r'<script type="application/json" id="portal-registro">(.*?)</script>', html, re.S)
        return {h["id"]: h for h in json.loads(m.group(1))["herramientas"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def nombres_del_registro(ruta: Path = PORTAL) -> dict:
    """{id: nombre}, para escribir frases que se entiendan. Sin el archivo, las frases usan el id."""
    return {i: h.get("nombre") or i for i, h in herramientas_del_registro(ruta).items()}


def etiqueta(elemento: str) -> str:
    """Lo que se lee de un elemento o un diálogo: lo que va después de «␟»."""
    return (elemento or "").split(SEP)[-1].strip() or (elemento or "")


def errores_automaticos(raiz: Path) -> list[dict]:
    """Los errores de JavaScript que el Portal envió solo y siguen en el buzón, agrupados por firma."""
    try:
        import observaciones
        mensajes = observaciones.pendientes(raiz)
    except Exception:  # noqa: BLE001 -- sin buzón legible, el resumen sale sin errores
        return []
    grupos: dict[str, dict] = {}
    for m in mensajes:
        if m.get("automatico") is not True:
            continue
        tec = m.get("tecnico") or {}
        firma = str(tec.get("firma") or m.get("id") or "")[:200]
        g = grupos.setdefault(firma, {"firma": firma, "herramienta": str((m.get("donde") or {}).get("herramienta") or "portal"),
                                      "mensaje": str(tec.get("mensaje") or m.get("nota") or "")[:300], "veces": 0,
                                      "_personas": set()})
        g["veces"] += 1
        usuario = (m.get("origen") or {}).get("usuario")
        if usuario:
            g["_personas"].add(usuario)
    salida = []
    for g in grupos.values():
        g["personas"] = len(g.pop("_personas"))
        salida.append(g)
    return sorted(salida, key=lambda g: (-g["veces"], g["firma"]))


def _pct(a: int, b: int) -> int:
    return round(100 * a / b) if b else 0


def resumen_semanal(navegadores: list[dict], hoy: date, errores: list[dict] | None = None,
                    nombres: dict | None = None, registro: dict | None = None) -> dict:
    """Los datos de publicado/uso-portal-resumen.json: uso por vista (7 y 28 días), diálogos, elementos, errores y
    los problemas para arreglar, el más grave primero. 'registro' ({id: entrada}) deja en «sin uso» solo lo que hoy
    es una herramienta con acceso propio (sin ids viejos ni alias como «Ingresar avance»)."""
    nombres = {"portal": "El Portal en general", **(nombres or {})}
    nombre = lambda h: nombres.get(h, h)                                     # noqa: E731
    d7, d28, d90 = (hoy - timedelta(days=n - 1) for n in (7, 28, 90))
    ap7, ap28, ap90, seg7, seg28, carga, carga_ms = (Counter() for _ in range(7))
    navs28: dict[str, set] = defaultdict(set)
    dias_cx: set = set()                                                     # (navegador, día) con Conexiones
    dialogos = defaultdict(lambda: [0, 0])
    elementos = defaultdict(lambda: [0, 0, 0])
    activos = 0
    for i, nav in enumerate(navegadores):
        visto = False
        for d in nav.get("dias") or []:
            try:
                f, h, n = date.fromisoformat(d["fecha"]), str(d["herramienta"]), int(d["aperturas"])
            except (KeyError, TypeError, ValueError):
                continue
            if f < d90 or f > hoy:
                continue
            ap90[h] += n
            if f >= d28:
                ap28[h] += n
                navs28[h].add(i)
                visto = True
                if h == "conexiones":
                    dias_cx.add((i, f))
            if f >= d7:
                ap7[h] += n
        for e in nav.get("eventos") or []:
            try:
                f, h, tipo, n = date.fromisoformat(e["fecha"]), str(e["herramienta"]), e["tipo"], int(e["n"])
            except (KeyError, TypeError, ValueError):
                continue
            if f < d28 or f > hoy or n < 1:
                continue
            el = str(e.get("elemento") or "")
            if tipo == "segundos":
                seg28[h] += n
                if f >= d7:
                    seg7[h] += n
            elif tipo == "carga":
                carga[h] += n
            elif tipo == "carga-ms":
                carga_ms[h] += n
            elif tipo in ("abre", "termina") and el:
                dialogos[(h, el)][0 if tipo == "abre" else 1] += n
            elif tipo in ("clic", "rabia", "muerto") and el:
                elementos[(h, el)][("clic", "rabia", "muerto").index(tipo)] += n
        activos += visto

    vistas = []
    for h in sorted(set(ap28) | set(seg28) | set(carga), key=lambda h: (-ap28[h], h)):
        ms = round(carga_ms[h] / carga[h]) if carga[h] else None
        vistas.append({"herramienta": h, "nombre": nombre(h), "aperturas7": ap7[h], "aperturas28": ap28[h],
                       "navegadores28": len(navs28[h]), "segundos7": seg7[h], "segundos28": seg28[h], "cargaMs": ms})
    vigente = (lambda h: h in registro and not registro[h].get("alias")) if registro else (lambda h: True)  # noqa: E731
    sin_uso = sorted(h for h in ap90 if not ap28[h] and h != "inicio" and vigente(h))
    lista_dialogos = [{"herramienta": h, "dialogo": el, "nombre": etiqueta(el), "abiertos": a, "terminados": min(t, a)}
                      for (h, el), (a, t) in dialogos.items() if a]
    lista_dialogos.sort(key=lambda d: (-(d["abiertos"] - d["terminados"]), d["dialogo"]))
    lista_elementos = [{"herramienta": h, "elemento": el, "nombre": etiqueta(el), "clics": c, "rabia": r, "muertos": m}
                       for (h, el), (c, r, m) in elementos.items()]
    lista_elementos.sort(key=lambda x: (-(x["clics"] + 10 * (x["rabia"] + x["muertos"])), x["herramienta"], x["elemento"]))
    lista_elementos = lista_elementos[:MAX_ELEMENTOS]
    errores = errores or []

    problemas = []
    for e in errores:
        problemas.append({"tipo": "error", "herramienta": e["herramienta"], "elemento": "",
                          "titulo": f"Error en «{nombre(e['herramienta'])}»: {e['mensaje'][:120]}",
                          "detalle": f"{e['veces']} {'vez' if e['veces'] == 1 else 'veces'}"
                                     + (f", {e['personas']} {'persona' if e.get('personas') == 1 else 'personas'}" if e.get("personas") else "")
                                     + ". Está en Errores y observaciones.",
                          "peso": 100 + 10 * e["veces"]})
    for d in lista_dialogos:
        a, t = d["abiertos"], d["terminados"]
        if a >= DIALOGO_MIN_ABIERTOS and t <= a * DIALOGO_MAX_TERMINADOS:
            problemas.append({"tipo": "dialogo", "herramienta": d["herramienta"], "elemento": d["dialogo"],
                              "titulo": f"{_pct(a - t, a)} % deja «{d['nombre']}» sin terminar",
                              "detalle": f"{a - t} de {a} veces en 28 días, en {nombre(d['herramienta'])}.",
                              "peso": 3 * (a - t)})
    for x in lista_elementos:
        if x["rabia"] >= RABIA_MIN:
            problemas.append({"tipo": "rabia", "herramienta": x["herramienta"], "elemento": x["elemento"],
                              "titulo": f"{x['rabia']} clics de rabia en «{x['nombre']}»",
                              "detalle": f"En {nombre(x['herramienta'])}. Se hace clic varias veces seguidas: "
                                         "responde lento o no muestra que funcionó.",
                              "peso": 5 * x["rabia"]})
        if x["muertos"] >= MUERTOS_MIN:
            problemas.append({"tipo": "muerto", "herramienta": x["herramienta"], "elemento": x["elemento"],
                              "titulo": f"{x['muertos']} clics sin respuesta en «{x['nombre']}»",
                              "detalle": f"En {nombre(x['herramienta'])}. Parece que se puede hacer clic y no pasa nada.",
                              "peso": 2 * x["muertos"]})
    cx, dias = ap28["conexiones"], len(dias_cx)
    if dias >= CONEXIONES_DIAS_MIN:
        problemas.append({"tipo": "conexiones", "herramienta": "conexiones", "elemento": "",
                          "titulo": f"Conexiones se abrió en {dias} días distintos",
                          "detalle": f"{cx} veces en 28 días, en {len(navs28['conexiones'])} navegadores. Puede ser que "
                                     "la carpeta del equipo se desconecte seguido.",
                          "peso": 3 * dias})
    for v in vistas:
        if v["cargaMs"] is not None and v["cargaMs"] >= CARGA_LENTA_MS and carga[v["herramienta"]] >= CARGA_MIN_MEDIDAS:
            problemas.append({"tipo": "carga", "herramienta": v["herramienta"], "elemento": "",
                              "titulo": f"«{v['nombre']}» tarda {v['cargaMs'] / 1000:.1f} s en abrir".replace(".", ","),
                              "detalle": f"Promedio de {carga[v['herramienta']]} aperturas en 28 días.",
                              "peso": v["cargaMs"] / 500})
    if sin_uso:
        problemas.append({"tipo": "sin-uso", "herramienta": "", "elemento": "",
                          "titulo": f"{len(sin_uso)} {'herramienta' if len(sin_uso) == 1 else 'herramientas'} sin uso en 28 días",
                          "detalle": ", ".join(nombre(h) for h in sin_uso) + ". ¿Se usan? ¿Se encuentran? Nunca se quitan sin preguntar.",
                          "peso": 5})
    problemas.sort(key=lambda p: (-p["peso"], p["titulo"]))
    return {"hasta": hoy.isoformat(), "navegadores": activos, "vistas": vistas, "sinUso": sin_uso,
            "dialogos": lista_dialogos, "elementos": lista_elementos, "errores": errores,
            "problemas": problemas[:MAX_PROBLEMAS]}


def publicar(raiz: Path, hoy: date | None = None) -> dict:
    """Escribe publicado/uso-portal-resumen.json (sin reescribirlo si no cambió). Devuelve lo publicado."""
    import intercambio
    registro = herramientas_del_registro()
    datos = resumen_semanal(leer(raiz), hoy or date.today(), errores_automaticos(raiz),
                            {i: h.get("nombre") or i for i, h in registro.items()}, registro)
    intercambio.publicar(raiz, PUBLICACION, "procesador", datos)
    return datos


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    ap.add_argument("--dias", type=int, default=30)
    ap.add_argument("--problemas", action="store_true", help="los problemas para arreglar")
    ap.add_argument("--publicar", action="store_true", help="escribe publicado/uso-portal-resumen.json")
    args = ap.parse_args(argv)
    import ubicacion
    raiz = ubicacion.ubicar_intercambio(Path(__file__).resolve().parent)
    if raiz is None:
        print("No se encontró la carpeta de intercambio.")
        return 1
    if args.problemas or args.publicar:
        registro = herramientas_del_registro()
        datos = publicar(raiz) if args.publicar else resumen_semanal(
            leer(raiz), date.today(), errores_automaticos(raiz), nombres_del_registro(), registro)
        print(f"Hasta {datos['hasta']}: {datos['navegadores']} navegador(es); {len(datos['problemas'])} problema(s).")
        for p in datos["problemas"]:
            print(f"  [{p['tipo']}] {p['titulo']} — {p.get('detalle', '')}")
        return 0
    r = resumen(leer(raiz), date.today() - timedelta(days=args.dias))
    print(f"Últimos {args.dias} días: {r['total']} aperturas en {r['activos']} navegador(es).")
    for herr, n in r["aperturas"].most_common():
        print(f"  {herr:<28} {n:>5}  ({r['navegadores'][herr]} navegador(es))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
