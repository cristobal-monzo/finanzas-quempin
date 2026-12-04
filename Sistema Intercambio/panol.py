"""Espejo del Pañol QUEMPIN en el Intercambio (2026-12-04, pedido del usuario).

El Pañol (herramientas y materiales del taller) vive en Cloudflare, en su propio repo («Pañol QUEMPIN»), porque los
maestros entran desde su celular sin cuenta M365. Este paso del procesador:

1. lee su ``GET /api/export`` y publica ``publicado/panol.json`` (esquema ``panol``), que el Portal muestra en el área
   «Pañol», solo para ver;
2. baja las fotos de cada ficha a ``publicado/panol-fotos/<código>-<n>-<huella>.jpg`` (2026-12-04, pedido del
   usuario: verlas en el Portal). Solo las nuevas o cambiadas (la huella va en el nombre), como máximo
   ``FOTOS_POR_VUELTA`` por vuelta; las que ya no están en el Pañol se borran. No van al respaldo diario: viven en el
   Pañol;
3. le sube los N° de los proyectos adjudicados (``PUT /api/proyectos``), para que el celular los ofrezca al sacar
   herramientas. Solo cuando la lista cambia.

La clave (``CLAVE_SYNC``) vive solo en este PC: ``%LOCALAPPDATA%\\QUEMPIN\\panol-secretos.json`` (fuera de OneDrive y
de git). Sin ella el paso no hace nada y lo dice. ``QUEMPIN_PANOL_URL`` cambia la dirección (pruebas).

    py -3.14 panol.py        dice qué publicaría y qué proyectos subiría, sin escribir nada
"""
from __future__ import annotations

import hashlib
import json
import os
import re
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
CARPETA_FOTOS = "panol-fotos"
FOTOS_POR_VUELTA = 40
JPEG = bytes((0xFF, 0xD8, 0xFF))
_FOTO = re.compile(r"^[HM]-\d{4,5}-\d-[0-9a-f]{6,16}\.jpg$")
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


def _pedir(ruta: str, clave_sync: str, cuerpo=None, metodo: str = "GET", *, binario: bool = False):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(_url() + "api/" + ruta, data=datos, method=metodo, headers={
        "x-clave-sync": clave_sync, "content-type": "application/json", "user-agent": "QUEMPIN-procesador"})
    try:
        with urllib.request.urlopen(req, timeout=LIMITE_SEG) as r:
            contenido = r.read()
            return contenido if binario else json.loads(contenido.decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read().decode("utf-8")).get("error") or ""
        except (ValueError, OSError):
            detalle = ""
        raise RuntimeError(f"el Pañol respondió {e.code} {detalle}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ConnectionError(f"sin conexión con el Pañol ({e})") from None


def archivo_foto(codigo: str, foto: dict) -> str:
    """Nombre del archivo de una foto: H-0001-1-<huella>.jpg (n desde 1)."""
    return f"{codigo}-{int(foto.get('n') or 0) + 1}-{foto.get('huella')}.jpg"


def fotos_esperadas(export: dict) -> dict[str, tuple[str, int]]:
    """{archivo: (código, n)} de todas las fotos del Pañol."""
    salida = {}
    for i in export.get("items") or []:
        for f in i.get("fotos") or []:
            nombre = archivo_foto(str(i.get("codigo") or ""), f)
            if _FOTO.match(nombre):
                salida[nombre] = (str(i.get("codigo")), int(f.get("n") or 0))
    return salida


def sincronizar_fotos(raiz: Path, export: dict, clave_sync: str, pedir) -> dict:
    """Deja en publicado/panol-fotos/ las fotos del Pañol: baja las que faltan (hasta FOTOS_POR_VUELTA) y borra las que
    ya no están. Devuelve {bajadas, borradas, faltan, presentes: set de archivos}."""
    carpeta = Path(raiz) / "publicado" / CARPETA_FOTOS
    esperadas = fotos_esperadas(export)
    hay = {f.name for f in carpeta.glob("*.jpg")} if carpeta.is_dir() else set()
    bajadas = borradas = 0
    for nombre in sorted(set(esperadas) - hay):
        if bajadas >= FOTOS_POR_VUELTA:
            break
        codigo, n = esperadas[nombre]
        contenido = pedir(f"sync/foto/{codigo}/{n}", clave_sync, binario=True)
        if not contenido.startswith(JPEG):
            continue                              # no es un JPEG: se intenta en la vuelta siguiente
        carpeta.mkdir(parents=True, exist_ok=True)
        temporal = carpeta / f".{nombre}.tmp"
        temporal.write_bytes(contenido)
        os.replace(temporal, carpeta / nombre)
        hay.add(nombre)
        bajadas += 1
    for nombre in sorted(hay - set(esperadas)):
        if _FOTO.match(nombre):
            try:
                (carpeta / nombre).unlink()
                hay.discard(nombre)
                borradas += 1
            except OSError:
                pass                              # OneDrive la tiene tomada: en la vuelta siguiente
    return {"bajadas": bajadas, "borradas": borradas, "faltan": len(set(esperadas) - hay), "presentes": hay}


def datos_de(export: dict, presentes: set | None = None) -> dict:
    """Lo que se publica: sin ids internos ni lo que cambia solo con el día (días fuera, «atrasada»).
    ``presentes``: los archivos de foto ya bajados; cada ítem lista solo esos (en orden)."""
    def t(v) -> str:
        return "" if v is None else str(v)
    items = [{
        "codigo": t(i.get("codigo")), "tipo": i.get("tipo"), "nombre": t(i.get("nombre")),
        "marca": t(i.get("marca")), "modelo": t(i.get("modelo")), "serie": t(i.get("serie")),
        "caracteristicas": t(i.get("caracteristicas")), "unidad": t(i.get("unidad")) or "Un.",
        "stock": float(i.get("stock") or 0), "baja": bool(i.get("baja")), "creado": t(i.get("creado")),
        "fotos": [a for a in (archivo_foto(t(i.get("codigo")), f) for f in i.get("fotos") or [])
                  if presentes is not None and a in presentes],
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
    fotos = sincronizar_fotos(raiz, export, c, pedir) if escribir else {"bajadas": 0, "presentes": set(), "faltan": 0}
    datos = datos_de(export, fotos["presentes"])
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
            "fotos": fotos["bajadas"], "fotosFaltan": fotos["faltan"],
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
