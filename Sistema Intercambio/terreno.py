"""Los avances de la app «Pauta de terreno» en el Intercambio (2026-12-30, documento de Enzo Saavedra).

Los técnicos registran fotos y avances en una app en Cloudflare (repo ``ENLAFASE/pauta-terreno-quempin``, de Enzo), sin
cuenta M365, y la oficina los revisa ahí. Es el mismo caso que el Pañol (``panol.py``). Este paso del procesador:

1. lee su ``GET /api/export`` y publica la respuesta tal cual en ``publicado/terreno.json`` (esquema ``terreno``). La
   respuesta no lleva la hora y su orden es fijo: si no cambió, no se reescribe;
2. pide al Análisis Financiero el **% Avance** de los trabajos únicos (decisión del usuario, 2026-12-30), con un
   ``datos-proyecto`` al buzón. **Lo que escribió una persona manda**: solo se llena una celda vacía o se cambia lo que
   puso este mismo paso. Un contrato por ciclos no lo alimenta: un ciclo completo no es el contrato completo.

Ante cualquier error (sin red, 401, 503, un formato que no cumple u otra ``version``) no se toca lo publicado y el paso
queda con error. Nunca escribe en la app.

El token vive solo en este PC: ``%LOCALAPPDATA%\\QUEMPIN\\terreno-secretos.json`` (fuera de OneDrive y de git). Sin él, el
paso se salta. ``QUEMPIN_TERRENO_URL`` y ``QUEMPIN_TERRENO_TOKEN`` los cambian (pruebas).

    py -3.14 terreno.py               dice qué publicaría y qué avances pediría, sin escribir nada
    py -3.14 terreno.py configurar    pide el token, sin mostrarlo, y lo guarda
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import esquemas  # noqa: E402
import intercambio  # noqa: E402

URL = "https://terreno-quempin.pauta-terreno-quempin.workers.dev/"
NOMBRE = "terreno"
HERRAMIENTA = "procesador"
VERSION = 1
LIMITE_SEG = 20
MAX_BYTES = 8 * 1024 * 1024
TOKEN_MIN = 32
TIPO_DATOS = "datos-proyecto"
DESTINO_AF = "analisis-financiero"
AVANCE = "% Avance"
# Las etapas que no dicen cómo va la obra: en pausa, o cerrada sin informe
SIN_AVANCE = ("borrador", "cerrada")
_ERRORES = {
    "token": "el token no coincide con el del servicio",
    "sin-conexion": "el servicio todavía no tiene el token cargado",
    "sesion": "todavía está publicada la versión antigua del servicio, sin esta dirección",
}


class _SinRedirigir(urllib.request.HTTPRedirectHandler):
    """urllib repetiría la cabecera del token en la dirección nueva, aunque sea de otro sitio."""
    def redirect_request(self, *args, **kwargs):
        return None


def _url() -> str:
    u = os.environ.get("QUEMPIN_TERRENO_URL") or URL
    return u if u.endswith("/") else u + "/"


def ruta_secretos() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "QUEMPIN" / "terreno-secretos.json"


def token() -> str | None:
    """El EXPORT_TOKEN del servicio, o None si este PC no lo tiene."""
    if os.environ.get("QUEMPIN_TERRENO_TOKEN"):
        return os.environ["QUEMPIN_TERRENO_TOKEN"]
    try:
        return json.loads(ruta_secretos().read_text(encoding="utf-8")).get("EXPORT_TOKEN") or None
    except (OSError, ValueError, AttributeError):
        return None


def guardar_token(valor: str, ruta: Path | None = None) -> Path:
    valor = valor.strip()
    if len(valor) < TOKEN_MIN or not valor.isascii() or any(c.isspace() for c in valor):
        raise ValueError(f"el token debe tener {TOKEN_MIN} caracteres o más, sin espacios ni tildes")
    ruta = ruta or ruta_secretos()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(f".{ruta.name}.tmp")
    temporal.write_text(json.dumps({"EXPORT_TOKEN": valor}), encoding="utf-8")
    os.replace(temporal, ruta)
    return ruta


def _pedir(clave: str) -> dict:
    """La respuesta de /api/export. Los errores nunca llevan el token."""
    req = urllib.request.Request(_url() + "api/export", headers={
        "authorization": f"Bearer {clave}", "accept": "application/json", "user-agent": "QUEMPIN-procesador"})
    try:
        with urllib.request.build_opener(_SinRedirigir).open(req, timeout=LIMITE_SEG) as r:
            cuerpo = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        try:
            codigo = str(json.loads(e.read(4096).decode("utf-8")).get("error") or "")
        except (ValueError, OSError, AttributeError):
            codigo = ""
        detalle = _ERRORES.get(codigo, "")
        raise RuntimeError(f"la app de terreno respondió {e.code}" + (f": {detalle}" if detalle else "")) from None
    except (urllib.error.URLError, OSError) as e:
        raise ConnectionError(f"sin conexión con la app de terreno ({type(e).__name__})") from None
    if len(cuerpo) > MAX_BYTES:
        raise RuntimeError("la respuesta de la app de terreno es demasiado grande")
    try:
        return json.loads(cuerpo.decode("utf-8"))
    except ValueError:
        raise RuntimeError("la app de terreno no respondió un JSON") from None


def revisar(datos) -> None:
    """Levanta RuntimeError si la respuesta no es la que se espera."""
    if not isinstance(datos, dict):
        raise RuntimeError("la app de terreno respondió con otro formato")
    if datos.get("version") != VERSION:
        raise RuntimeError(f"cambió el formato de la app de terreno (versión {str(datos.get('version'))[:20]}, se espera {VERSION}): "
                           "se conserva lo último publicado")
    sobre = {"esquema": intercambio.ESQUEMA, "herramienta": HERRAMIENTA, "generado": intercambio.ahora_iso(), "datos": datos}
    errores = esquemas.validar_publicacion(NOMBRE, sobre)
    if errores:
        raise RuntimeError("la respuesta de la app de terreno no cumple su esquema: " + "; ".join(errores[:3])[:300])


# ── EL AVANCE AL ANÁLISIS FINANCIERO ─────────────────────────────────────────

def avances(datos: dict) -> dict[str, float]:
    """{N°: fracción de tareas realizadas} de los trabajos únicos. Sin los N° que tienen algún ciclo de contrato, lo que
    está en pausa o cerrado sin informe, ni lo que todavía no empieza."""
    suma: dict[str, list[int]] = {}
    con_ciclos = set()
    for p in datos.get("proyectos") or []:
        req = p["req"].strip()
        if not req:
            continue
        if p["contrato"]:
            con_ciclos.add(req)
        elif p["etapa"] not in SIN_AVANCE:
            s = suma.setdefault(req, [0, 0])
            s[0] += p["tareas"]["realizadas"]
            s[1] += p["tareas"]["total"]
    return {r: round(min(1.0, h / t), 2) for r, (h, t) in suma.items() if r not in con_ciclos and h and t}


def _igual(a, b) -> bool:
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) < 0.005


def plan_avances(raiz: Path, datos: dict, enviados: dict) -> list[dict]:
    """[{req, tag, nombre, antes, avance}] que hay que pedir. ``enviados``: {N°: lo último que pidió este paso}."""
    fichas: dict[str, list[dict]] = {}
    for f in ((intercambio.leer_publicacion(raiz, "analisis-financiero") or {}).get("datos") or {}).get("proyectos") or []:
        if f.get("tag") and str(f.get("req") or "").strip():
            fichas.setdefault(str(f["req"]).strip(), []).append(f)
    en_camino = {str((m.get("proyecto") or {}).get("tag") or "").upper()
                 for m in intercambio.leer_buzon(raiz, destino=DESTINO_AF, tipo=TIPO_DATOS)[0]
                 if AVANCE in (m.get("valores") or {})}
    plan = []
    for req, nuevo in sorted(avances(datos).items()):
        de_este = fichas.get(req) or []
        if len(de_este) != 1 or _igual(enviados.get(req), nuevo):
            continue                 # sin ficha, con dos (lo decide una persona) o ya pedido
        ficha = de_este[0]
        tag, actual = str(ficha["tag"]).upper(), ficha.get("avance")
        # Vacía (o en 0, si nunca se pidió) o con lo que puso este paso. Lo demás lo escribió una persona.
        libre = actual is None or (actual == 0 and req not in enviados) or _igual(actual, enviados.get(req))
        if tag in en_camino or not libre or _igual(actual, nuevo):
            continue
        plan.append({"req": req, "tag": tag, "nombre": str(ficha.get("nombre") or tag), "antes": actual, "avance": nuevo})
    return plan


def _mensaje_avance(x: dict) -> dict:
    return {
        "esquema": intercambio.ESQUEMA, "id": intercambio.nuevo_id(), "tipo": TIPO_DATOS, "destino": DESTINO_AF,
        "origen": {"herramienta": HERRAMIENTA, "enviado": intercambio.ahora_iso(), "usuario": "Pauta de terreno"},
        "proyecto": {"tag": x["tag"]}, "valores": {AVANCE: x["avance"]}, "reemplaza": {AVANCE: x["antes"]},
        "informativo": {"nombre": x["nombre"], "motivo": f"Tareas realizadas en la Pauta de terreno del N° {x['req']}"},
    }


# ── LA VUELTA ────────────────────────────────────────────────────────────────

def ejecutar(raiz: Path, previo=None, *, escribir: bool = True, pedir=None) -> dict:
    """Una vuelta. {estado: 'ok'|'sin-token', cambio, informes, avances, firma}. Levanta ConnectionError o RuntimeError,
    sin haber tocado lo publicado, si la respuesta no sirve."""
    clave = token()
    if not clave:
        return {"estado": "sin-token", "firma": previo}
    datos = (pedir or _pedir)(clave)      # se busca al llamar: las pruebas reemplazan terreno._pedir
    revisar(datos)
    antes = intercambio.leer_publicacion(raiz, NOMBRE)
    cambio = not antes or antes.get("datos") != datos
    if escribir and cambio:
        intercambio.publicar(raiz, NOMBRE, HERRAMIENTA, datos)
    enviados = dict((previo or {}).get("avances") or {}) if isinstance(previo, dict) else {}
    plan = plan_avances(raiz, datos, enviados)
    if escribir:
        for x in plan:
            intercambio.enviar(raiz, _mensaje_avance(x))
            enviados[x["req"]] = x["avance"]
    return {"estado": "ok", "cambio": cambio, "informes": len(datos["proyectos"]), "avances": plan,
            "firma": {"avances": enviados}}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["configurar"]:
        import getpass
        try:
            ruta = guardar_token(getpass.getpass("Token de la app de terreno (no se ve al escribir): "))
        except ValueError as e:
            print(f"No se guardó: {e}.")
            return 1
        print(f"Guardado en {ruta}.")
        return 0
    import ubicacion
    raiz = ubicacion.ubicar_intercambio(AQUI)
    if raiz is None:
        print("No encuentro la carpeta de Intercambio.")
        return 1
    try:
        firmas = json.loads((AQUI / "procesador_estado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        firmas = {}
    try:
        r = ejecutar(raiz, firmas.get(NOMBRE), escribir=False)
    except (ConnectionError, RuntimeError) as e:
        print(f"No se publicaría nada: {e}.")
        return 1
    if r["estado"] == "sin-token":
        print("Sin configurar: este PC no tiene el token. Cárgalo con: py -3.14 terreno.py configurar")
        return 0
    print(f"Publicaría {r['informes']} informes ({'cambió' if r['cambio'] else 'sin cambios'}).")
    for x in r["avances"]:
        print(f"  Avance del N° {x['req']} ({x['tag']}): {x['antes']} → {x['avance']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
