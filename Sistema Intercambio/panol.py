"""Espejo del Pañol QUEMPIN en el Intercambio (2026-12-04, pedido del usuario).

El Pañol (herramientas y materiales del taller) vive en Cloudflare, en su propio repo («Pañol QUEMPIN»), porque los
maestros entran desde su celular sin cuenta M365. Este paso del procesador:

1. lee su ``GET /api/export`` y publica ``publicado/panol.json`` (esquema ``panol``), que el Portal muestra en el área
   «Pañol», solo para ver;
2. le sube los N° de los proyectos adjudicados (``PUT /api/proyectos``), para que el celular los ofrezca al sacar
   herramientas. Solo cuando la lista cambia.

La clave (``CLAVE_SYNC``) vive solo en este PC: ``%LOCALAPPDATA%\\QUEMPIN\\panol-secretos.json`` (fuera de OneDrive y
de git). Sin ella el paso no hace nada y lo dice. ``QUEMPIN_PANOL_URL`` cambia la dirección (pruebas).

    py -3.14 panol.py        dice qué publicaría y qué proyectos subiría, sin escribir nada
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import intercambio  # noqa: E402
import requerimientos  # noqa: E402

URL = "https://panol-quempin.panol-quempin.workers.dev/"
NOMBRE = "panol"
HERRAMIENTA = "procesador"
MOVIMIENTOS_MAX = 300
LIMITE_SEG = 20
# Los proyectos donde se llevan herramientas: los adjudicados (un «Cerrado» ya se entregó)
ESTADOS_OBRA = tuple(e for e in requerimientos.ESTADOS_GANADOS if e != "Cerrado")


def _url() -> str:
    u = os.environ.get("QUEMPIN_PANOL_URL") or URL
    return u if u.endswith("/") else u + "/"


def clave() -> str | None:
    """La CLAVE_SYNC del Pañol, o None si este PC no la tiene."""
    if os.environ.get("QUEMPIN_PANOL_CLAVE"):
        return os.environ["QUEMPIN_PANOL_CLAVE"]
    ruta = Path(os.environ.get("LOCALAPPDATA", "")) / "QUEMPIN" / "panol-secretos.json"
    try:
        return json.loads(ruta.read_text(encoding="utf-8")).get("CLAVE_SYNC") or None
    except (OSError, ValueError):
        return None


def _pedir(ruta: str, clave_sync: str, cuerpo=None, metodo: str = "GET"):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(_url() + "api/" + ruta, data=datos, method=metodo, headers={
        "x-clave-sync": clave_sync, "content-type": "application/json", "user-agent": "QUEMPIN-procesador"})
    try:
        with urllib.request.urlopen(req, timeout=LIMITE_SEG) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read().decode("utf-8")).get("error") or ""
        except (ValueError, OSError):
            detalle = ""
        raise RuntimeError(f"el Pañol respondió {e.code} {detalle}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ConnectionError(f"sin conexión con el Pañol ({e})") from None


def datos_de(export: dict) -> dict:
    """Lo que se publica: sin ids internos ni lo que cambia solo con el día (días fuera, «atrasada»)."""
    def t(v) -> str:
        return "" if v is None else str(v)
    items = [{
        "codigo": t(i.get("codigo")), "tipo": i.get("tipo"), "nombre": t(i.get("nombre")),
        "marca": t(i.get("marca")), "modelo": t(i.get("modelo")), "serie": t(i.get("serie")),
        "caracteristicas": t(i.get("caracteristicas")), "unidad": t(i.get("unidad")) or "Un.",
        "stock": float(i.get("stock") or 0), "baja": bool(i.get("baja")),
    } for i in export.get("items") or []]
    fuera = [{
        "codigo": t(p.get("codigo")), "nombre": t(p.get("nombre")), "persona": t(p.get("persona")),
        "proyecto": t(p.get("proyecto")), "proyectoNombre": t(p.get("proyecto_nombre")),
        "salida": t(p.get("salida")), "vence": t(p.get("vence")),
    } for p in export.get("fuera") or []]
    movimientos = [{
        "fecha": t(m.get("fecha")), "tipo": m.get("tipo"), "codigo": t(m.get("codigo")), "nombre": t(m.get("nombre")),
        "cantidad": float(m.get("cantidad") or 0), "persona": t(m.get("persona")), "proyecto": t(m.get("proyecto")),
        "nota": t(m.get("nota")),
    } for m in (export.get("movimientos") or [])[:MOVIMIENTOS_MAX]]
    datos = {"url": _url(), "plazoDias": int(export.get("plazo_dias") or 7), "items": items, "fuera": fuera,
             "movimientos": movimientos}
    if isinstance(export.get("buzon_pendientes"), int):
        datos["buzonPendientes"] = export["buzon_pendientes"]
    return datos


def proyectos_en_obra(raiz: Path) -> list[dict]:
    """Los N° adjudicados de la Planilla publicada, con su título: [{n, nombre}]."""
    sobre = intercambio.leer_publicacion(raiz, "requerimientos") or {}
    filas = (sobre.get("datos") or {}).get("requerimientos") or []
    salida = {}
    for f in filas:
        n = str(f.get("numero") or "").strip()
        if n.isdigit() and len(n) <= 4 and f.get("estado") in ESTADOS_OBRA:
            salida[n] = {"n": n, "nombre": str(f.get("titulo") or "")[:120]}
    return [salida[n] for n in sorted(salida, key=int, reverse=True)]


def firma_proyectos(lista: list[dict]) -> str:
    return hashlib.sha256(json.dumps(lista, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def ejecutar(raiz: Path, firma_previa: str | None = None, *, escribir: bool = True, pedir=None) -> dict:
    """Una vuelta. Devuelve {estado: 'ok'|'sin-clave', publicado, cambio, items, fuera, proyectos, firma}.
    Lanza ConnectionError si no hay red o el Pañol no contesta, y RuntimeError si contesta con error."""
    pedir = pedir or _pedir      # se busca al llamar: las pruebas reemplazan panol._pedir
    c = clave()
    if not c:
        return {"estado": "sin-clave", "firma": firma_previa}
    export = pedir("export", c)
    datos = datos_de(export)
    antes = intercambio.leer_publicacion(raiz, NOMBRE)
    cambio = not antes or antes.get("datos") != json.loads(json.dumps(datos))
    if escribir:
        intercambio.publicar(raiz, NOMBRE, HERRAMIENTA, datos)
    lista = proyectos_en_obra(raiz)
    firma = firma_proyectos(lista)
    subidos = None
    if lista and firma != firma_previa and escribir:
        subidos = pedir("proyectos", c, lista, "PUT").get("n")
    return {"estado": "ok", "cambio": cambio, "items": len(datos["items"]), "fuera": len(datos["fuera"]),
            "proyectos": subidos, "firma": firma if (subidos is not None or firma == firma_previa) else firma_previa}


if __name__ == "__main__":
    import ubicacion
    raiz = ubicacion.ubicar_intercambio(AQUI)
    if raiz is None:
        print("No encuentro la carpeta de Intercambio.")
        sys.exit(1)
    r = ejecutar(raiz, escribir=False)
    if r["estado"] == "sin-clave":
        print("Este PC no tiene la clave del Pañol (%LOCALAPPDATA%\\QUEMPIN\\panol-secretos.json).")
    else:
        print(f"Publicaría {r['items']} productos y {r['fuera']} fuera ({'cambió' if r['cambio'] else 'sin cambios'}); "
              f"{len(proyectos_en_obra(raiz))} proyectos adjudicados para el celular.")
