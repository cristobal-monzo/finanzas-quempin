# -*- coding: utf-8 -*-
"""El Portal en la nube (migración en paralelo, etapas 2 y 3): sube a Cloudflare D1 lo que el Portal lee de la carpeta
y baja a la carpeta lo que el Portal escribió en la nube.

    py -3.14 nube.py               # dice qué bajaría y qué subiría, sin tocar nada
    py -3.14 nube.py subir         # baja la cola y sube lo que cambió (lo corre tarea_procesador.cmd después de cada vuelta)
    py -3.14 nube.py configurar    # crea la CLAVE_SYNC de este PC y la carga en el Worker (una vez)

Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md (carpeta Proyectos Claude).

Lleva **lo mismo que el resumen del teléfono** (`resumen_movil.PARTES` y `armar_parte`, una sola regla: dos
caminos que eligen archivos terminarían eligiendo distinto), pero archivo por archivo y sin cifrar: el Worker del
Portal está detrás de Cloudflare Access. Cada archivo va con la huella de su texto; solo se sube lo que cambió y se
borra lo que ya no está. Cada vuelta deja además la hora de revisión («Solo lectura · nube, datos de las HH:MM»),
como máximo cada LATIDO_SEG si nada cambió. Va también `esquemas.json`: el Portal valida con él antes de guardar, y
EXTRA: lo que el Portal lee y el teléfono no necesita (precios, uso, revisión, presencia).

**Bajar** (etapa 3, antes de subir): lo que el Portal en la nube escribió espera en una cola (tabla `escritos`). Se
baja en orden (los adjuntos antes que su mensaje) y se deja en la carpeta solo si la ruta está en ESCRIBIBLES (la
misma regla que `Visualizador Web/nube/src/rutas.js`; las dos se prueban con `pruebas/rutas-casos.json`): un mensaje
del buzón o un adjunto **nunca reemplaza** uno que ya está; un archivo de `publicado/` (el del navegador de la nube,
`accesos.json`) se reemplaza con escritura atómica. Lo que no cumple queda «rechazado» en la cola, con el motivo. Si
algo falla al escribir (OneDrive, permisos), se detiene ahí y lo demás espera la vuelta siguiente: un mensaje nunca
llega antes que sus adjuntos. Mientras algo espera en la cola, su fila en la nube lleva sha «nube-<id>» y la subida
no la pisa ni la borra; los archivos de `publicado/` que escribió la nube y que el resumen no lleva (presencia, uso)
tampoco se borran de allá.

Sube a la puerta del PC (`Visualizador Web/nube/src/sync.js`, Worker «portal-quempin-sync», sin Access), con la
CLAVE_SYNC de este PC: vive solo en `%LOCALAPPDATA%\\QUEMPIN\\nube-portal.json` (fuera de OneDrive y git). Sin clave
o sin red no falla la tarea: se anota y sigue en la vuelta siguiente. Cada subida o falla va a
`logs/nube_AAAA-MM.log`; una vuelta sin cambios no anota nada, y una falla que se repite igual se anota una vez.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ_REPO = AQUI.parent
URL = "https://portal-quempin-sync.panol-quempin.workers.dev"
LIMITE_SEG = 60
LATIDO_SEG = 15 * 60
MAX_ARCHIVO = 1900 * 1024          # D1: hasta 2 MB por fila (el Worker rechaza más)
CARPETA_NUBE = RAIZ_REPO / "Visualizador Web" / "nube"

# Qué puede escribir el Portal en la nube: copia de Visualizador Web/nube/src/rutas.js (los mismos casos prueban las dos).
_NOMBRE = r'[^\\/:*?"<>|\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff.][^\\/:*?"<>|\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]{0,150}'      # la misma que NOMBRE de rutas.js
ESCRIBIBLES = [
    re.compile(rf"^buzon/{_NOMBRE}\.json$"),
    re.compile(rf"^buzon/adjuntos/[A-Za-z0-9_\-]{{1,64}}/{_NOMBRE}$"),
    re.compile(r"^publicado/accesos\.json$"),
    re.compile(rf"^publicado/(presencia|uso-portal|ejecucion|avisos|notificaciones)/{_NOMBRE}\.json$"),
    re.compile(rf"^publicado/planificacion/[A-Za-z0-9_\-]{{1,32}}/{_NOMBRE}\.json$"),
]
BORRABLES = [
    re.compile(rf"^buzon/{_NOMBRE}\.json$"),
    re.compile(r"^buzon/adjuntos/[A-Za-z0-9_\-]{1,64}$"),
]


def _sin_trucos(ruta) -> bool:
    return isinstance(ruta, str) and len(ruta) <= 260 and not any(
        p in ("", ".", "..") or p.endswith(".") or p.endswith(" ") for p in ruta.split("/"))


def escribible(ruta) -> bool:
    return _sin_trucos(ruta) and any(r.fullmatch(ruta) for r in ESCRIBIBLES)


def borrable(ruta) -> bool:
    return _sin_trucos(ruta) and any(r.fullmatch(ruta) for r in BORRABLES)


def _ruta_secretos() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "QUEMPIN" / "nube-portal.json"


def clave() -> str | None:
    if os.environ.get("QUEMPIN_NUBE_CLAVE"):
        return os.environ["QUEMPIN_NUBE_CLAVE"]
    try:
        return json.loads(_ruta_secretos().read_text(encoding="utf-8")).get("CLAVE_SYNC") or None
    except (OSError, ValueError):
        return None


def _url() -> str:
    return (os.environ.get("QUEMPIN_NUBE_URL") or URL).rstrip("/")


def texto_de(datos) -> str:
    """El JSON tal como se guarda en D1: compacto, con tildes."""
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"))


def huella(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:32]


# Lo que el Portal lee y el resumen del teléfono no lleva (etapa 4, revisión de paridad del 2026-12-28): en el teléfono
# no se anota nada ni hay administradores, pero en la nube sí. Solo JSON: las fotos (cc-revision/, panol-fotos/) no van.
EXTRA = ("publicado/precios-referencia.json",     # sugerir precios al anotar una compra (Proyectos en ejecución)
         "publicado/uso-portal-resumen.json",     # «Uso del Portal», solo administradores
         "publicado/cc-revision.json")            # la lista de «Revisar documentos»
EXTRA_CARPETAS = ("publicado/presencia",)         # quién más está editando (Planificación y Ejecución)
# Lo que el procesador ya atendió (procesado/AAAA-MM/): Requerimientos, Rendiciones y Observaciones lo leen para decir
# «se guardó», «no se pudo» o la respuesta. Este mes y los 2 anteriores (Observaciones mira 3; las otras, 2), sin los
# mensajes grandes (un borrador de cotización entero), como el buzón del resumen. ~500 archivos, ~550 KB (2026-12-28).
PROCESADO_MESES = 3
MAX_PROCESADO = 64 * 1024


def _meses_procesado(hoy: datetime) -> list[str]:
    a, m = hoy.year, hoy.month
    meses = []
    for _ in range(PROCESADO_MESES):
        meses.append(f"{a:04d}-{m:02d}")
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return meses


def _extra(raiz: Path, hoy: datetime | None = None):
    for ruta in EXTRA:
        yield ruta, Path(raiz) / ruta
    for sub in EXTRA_CARPETAS:
        carpeta = Path(raiz) / sub
        if carpeta.is_dir():
            for p in sorted(carpeta.glob("*.json")):
                yield f"{sub}/{p.name}", p
    for mes in _meses_procesado(hoy or datetime.now()):
        carpeta = Path(raiz) / "procesado" / mes
        if carpeta.is_dir():
            for p in sorted(carpeta.glob("*.json")):
                try:
                    if p.stat().st_size <= MAX_PROCESADO:
                        yield f"procesado/{mes}/{p.name}", p
                except OSError:
                    continue


# Lo que acepta la puerta del PC (RUTA_VALIDA de Visualizador Web/nube/src/sync.js; test_nube.py compara las dos). Un
# archivo con otro nombre (un carácter invisible que da vuelta el texto) se salta: la puerta lo rechazaría.
SUBIBLE = re.compile(r'^((publicado|buzon)\/([A-Za-z0-9._\- ]{1,64}\/)*[^\\\/:*?"<>|\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]{1,200}\.json|procesado\/\d{4}-\d{2}\/[^\\\/:*?"<>|\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]{1,200}\.json|esquemas\.json)$')


def archivos_locales(raiz: Path, hoy: datetime | None = None) -> dict[str, dict]:
    """{ruta: {"m", "texto", "sha"}} de todo lo que lleva el resumen del teléfono, más esquemas.json y EXTRA, salvo lo
    que la puerta del PC no acepta (SUBIBLE)."""
    salida = _archivos_locales(raiz, hoy)
    return {r: e for r, e in salida.items() if SUBIBLE.match(r) and ".." not in r.split("/")}


def _archivos_locales(raiz: Path, hoy: datetime | None = None) -> dict[str, dict]:
    import resumen_movil
    salida = {}
    for ruta, p in _extra(raiz, hoy):
        try:
            t = texto_de(json.loads(p.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError):
            continue
        salida[ruta] = {"m": int(p.stat().st_mtime * 1000), "texto": t, "sha": huella(t)}
    esquemas = Path(raiz) / "esquemas.json"
    try:
        t = texto_de(json.loads(esquemas.read_text(encoding="utf-8-sig")))
        salida["esquemas.json"] = {"m": int(esquemas.stat().st_mtime * 1000), "texto": t, "sha": huella(t)}
    except (OSError, ValueError):
        pass
    for parte in resumen_movil.PARTES:
        for ruta, e in resumen_movil.armar_parte(raiz, parte)["archivos"].items():
            t = texto_de(e["d"])
            salida[ruta] = {"m": int(e["m"]), "texto": t, "sha": huella(t)}
    return salida


def plan(locales: dict[str, dict], remotos: dict[str, str], propias=()) -> tuple[list[str], list[str], list[str]]:
    """(poner, quitar, grandes): lo que cambió o falta allá, lo que allá sobra, y lo que no cabe en D1. Lo que espera
    en la cola de la nube (sha «nube-…») no se toca; lo de publicado/ que escribió la nube (propias) no se borra."""
    espera = {r for r, s in remotos.items() if str(s).startswith("nube-")}
    propias = set(propias)
    grandes = sorted(r for r, e in locales.items() if len(e["texto"].encode("utf-8")) > MAX_ARCHIVO)
    poner = sorted(r for r, e in locales.items() if remotos.get(r) != e["sha"] and r not in grandes and r not in espera)
    # Solo lo que la puerta acepta: un DELETE que respondiera 400 cortaría la vuelta en cada pasada
    quitar = sorted(r for r in remotos if r not in locales and r not in espera and r not in propias and SUBIBLE.match(r))
    return poner, quitar, grandes


def latido_toca(revisado_remoto: str | None, ahora: datetime) -> bool:
    if not revisado_remoto:
        return True
    try:
        return (ahora - datetime.fromisoformat(revisado_remoto)).total_seconds() >= LATIDO_SEG
    except (ValueError, TypeError):
        return True


class Puerta:
    """Lo que habla con portal-quempin-sync. Las pruebas la reemplazan por una de mentira."""

    def __init__(self, url: str, clave_sync: str):
        self.url, self.clave = url, clave_sync

    def _pedir(self, metodo: str, ruta: str, params: dict | None = None, cuerpo: bytes | None = None, crudo: bool = False):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        req = urllib.request.Request(self.url + ruta + q, data=cuerpo, method=metodo, headers={
            "x-clave-sync": self.clave, "content-type": "application/json; charset=utf-8", "user-agent": "QUEMPIN-procesador"})
        try:
            with urllib.request.urlopen(req, timeout=LIMITE_SEG) as r:
                contenido = r.read()
                return contenido if crudo else json.loads(contenido.decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                detalle = json.loads(e.read().decode("utf-8")).get("error") or ""
            except (ValueError, OSError):
                detalle = ""
            raise RuntimeError(f"la nube respondió {e.code} {detalle}".strip()) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ConnectionError(f"sin conexión con la nube ({e})") from None

    def indice(self) -> dict:
        return self._pedir("GET", "/sync/indice")

    def poner(self, ruta: str, e: dict) -> None:
        self._pedir("PUT", "/sync/archivo", {"ruta": ruta, "sha": e["sha"], "m": e["m"]}, e["texto"].encode("utf-8"))

    def quitar(self, ruta: str) -> None:
        self._pedir("DELETE", "/sync/archivo", {"ruta": ruta})

    def revisado(self, t: str) -> None:
        self._pedir("PUT", "/sync/revisado", {"t": t})

    def escritos(self) -> dict:
        return self._pedir("GET", "/sync/escritos")

    def escrito(self, id_: int) -> bytes:
        return self._pedir("GET", "/sync/escrito", {"id": id_}, crudo=True)

    def aplicados(self, lista: list[dict]) -> None:
        self._pedir("POST", "/sync/aplicados", cuerpo=json.dumps(lista).encode("utf-8"))


def _destino(raiz: Path, ruta: str) -> Path:
    """La ruta dentro de la carpeta; nunca fuera (la regla ya lo impide, esto es el segundo candado)."""
    base = Path(raiz).resolve()
    p = (base / ruta).resolve()
    if p == base or base not in p.parents:
        raise ValueError(f"fuera de la carpeta: {ruta}")
    return p


def _aplicar(raiz: Path, e: dict, puerta) -> str:
    """Deja un escrito en la carpeta. Devuelve el resultado; OSError si no se pudo (se reintenta)."""
    ruta, op = e.get("ruta"), e.get("op")
    if op == "borrar":
        if not borrable(ruta):
            return "rechazado: esa ruta no se borra"
        p = _destino(raiz, ruta)
        if not p.exists():
            return "aplicado (no estaba)"
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return "aplicado"
    if op != "poner":
        return f"rechazado: operación {op!r}"
    if not escribible(ruta):
        return "rechazado: esa ruta no se escribe"
    datos = puerta.escrito(e["id"])
    if ruta.lower().endswith(".json"):
        try:
            json.loads(datos.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError):
            return "rechazado: no es un JSON válido"
    p = _destino(raiz, ruta)
    if ruta.startswith("buzon/") and p.exists():
        return "aplicado (ya estaba)" if p.read_bytes() == datos else "rechazado: ya hay un archivo con ese nombre en el buzón"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".nube.tmp")
    tmp.write_bytes(datos)
    os.replace(tmp, p)
    return "aplicado"


def bajar(raiz: Path, puerta, aplicar: bool = True) -> dict:
    """Lo que el Portal en la nube escribió → la carpeta, en orden. {aplicados, rechazados, esperan, propias, error}."""
    cola = puerta.escritos()
    pendientes = sorted(cola.get("pendientes") or [], key=lambda x: x.get("id") or 0)
    hecho, error = [], None
    if aplicar:
        for e in pendientes:
            try:
                hecho.append({"id": e["id"], "resultado": _aplicar(raiz, e, puerta), "ruta": e.get("ruta")})
            except (OSError, ValueError, RuntimeError, ConnectionError) as x:
                error = f"no se pudo dejar {e.get('ruta')} en la carpeta: {x}"
                break
        if hecho:
            puerta.aplicados([{"id": h["id"], "resultado": h["resultado"]} for h in hecho])
    return {"aplicados": [h for h in hecho if h["resultado"].startswith("aplicado")],
            "rechazados": [h for h in hecho if not h["resultado"].startswith("aplicado")],
            "esperan": len(pendientes) - len(hecho), "propias": cola.get("propias") or [], "error": error}


def sincronizar(raiz: Path, puerta, ahora: datetime | None = None, subir: bool = True) -> dict:
    """Baja la cola y, con subir=True, la deja en la carpeta y sube lo que cambió.
    Devuelve {poner, quitar, grandes, latido, total, bajada}."""
    ahora = ahora or datetime.now().astimezone()
    bajada = bajar(raiz, puerta, aplicar=subir)
    locales = archivos_locales(raiz, ahora)
    remoto = puerta.indice()
    poner, quitar, grandes = plan(locales, remoto.get("archivos") or {}, bajada["propias"])
    latido = bool(poner or quitar) or latido_toca(remoto.get("revisado"), ahora)
    saltados = []
    if subir:
        # Un archivo que la puerta rechaza (400: una regla que cambió de un lado y no del otro) se anota y se salta: el
        # resto y el latido siguen. Sin conexión o con otra respuesta, la vuelta se corta como siempre.
        for accion, rutas in ((puerta.poner, poner), (puerta.quitar, quitar)):
            for r in rutas:
                try:
                    accion(r, locales[r]) if accion == puerta.poner else accion(r)
                except RuntimeError as error:
                    if " 400" not in str(error):
                        raise
                    saltados.append(f"{r} ({error})")
        if latido:
            puerta.revisado(ahora.isoformat(timespec="seconds"))
    return {"poner": poner, "quitar": quitar, "grandes": grandes, "latido": latido, "total": len(locales), "bajada": bajada,
            "saltados": saltados}


def _anotar(ahora: datetime, texto: str, falla: bool = False) -> None:
    """A la pantalla y al log. Una falla igual a la anterior no se vuelve a anotar (el 2026-12-21, sin red, se anotó
    la misma línea cada 5 minutos); lo que sale bien la olvida, así la próxima falla se anota."""
    print(texto)
    try:
        carpeta = RAIZ_REPO / "logs"
        carpeta.mkdir(exist_ok=True)
        ultima = carpeta / "nube_ultima_falla.txt"
        anterior = ultima.read_text(encoding="utf-8") if ultima.is_file() else ""
        if falla:
            if anterior == texto:
                return
            ultima.write_text(texto, encoding="utf-8")
        elif anterior:
            ultima.unlink()
        with open(carpeta / f"nube_{ahora:%Y-%m}.log", "a", encoding="utf-8") as f:
            f.write(f"{ahora:%Y-%m-%d %H:%M:%S} {texto}\n")
    except OSError:
        pass


def configurar() -> int:
    """Crea la CLAVE_SYNC (si este PC no tiene una) y la carga en el Worker con wrangler, sin imprimirla."""
    ruta = _ruta_secretos()
    actual = clave()
    if not actual:
        actual = secrets.token_urlsafe(48)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"CLAVE_SYNC": actual, "URL": URL}, indent=1) + "\n", encoding="utf-8")
        print(f"[OK] clave nueva guardada en {ruta}")
    r = subprocess.run(["npx.cmd" if os.name == "nt" else "npx", "wrangler", "secret", "put", "CLAVE_SYNC",
                        "--config", "wrangler.sync.toml"], cwd=CARPETA_NUBE, input=actual, text=True, encoding="utf-8", errors="replace",
                       capture_output=True)
    if r.returncode != 0:
        print("[ERROR] wrangler no cargó la clave:\n" + (r.stdout + r.stderr)[-1500:])
        return 1
    print("[OK] CLAVE_SYNC cargada en portal-quempin-sync.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("accion", nargs="?", choices=["ver", "subir", "configurar"], default="ver")
    args = ap.parse_args(argv)
    if args.accion == "configurar":
        return configurar()

    import ubicacion
    raiz = ubicacion.ubicar_intercambio()
    ahora = datetime.now().astimezone()
    if not raiz:
        print("[AVISO] no se encontró la carpeta de Intercambio: nada que subir.")
        return 0
    c = clave()
    if not c:
        print("[AVISO] este PC no tiene la clave de la nube: py -3.14 nube.py configurar")
        return 0
    try:
        r = sincronizar(Path(raiz), Puerta(_url(), c), ahora, subir=args.accion == "subir")
    except Exception as error:          # sin red, la nube caída: se reintenta en la vuelta siguiente
        _anotar(ahora, f"[ERROR] {error}", falla=True)
        return 1
    b = r["bajada"]
    resumen = f"{r['total']} archivos; subir {len(r['poner'])}, borrar {len(r['quitar'])}"
    if r["grandes"]:
        _anotar(ahora, f"[AVISO] no caben en D1 (más de {MAX_ARCHIVO // 1024} KB): {', '.join(r['grandes'])}", falla=True)
    if r.get("saltados"):
        _anotar(ahora, f"[AVISO] la puerta rechazó {len(r['saltados'])}: {'; '.join(r['saltados'][:5])}", falla=True)
    if args.accion != "subir":
        print(f"[OK] {resumen}; en la cola de la nube: {b['esperan']} (sin tocar nada)")
        return 0
    for h in b["rechazados"]:
        _anotar(ahora, f"[RECHAZADO] {h['ruta']}: {h['resultado']}")
    if b["aplicados"]:
        _anotar(ahora, f"[OK] de la nube a la carpeta: {len(b['aplicados'])} ({', '.join(h['ruta'] for h in b['aplicados'][:5])}"
                + (", …" if len(b["aplicados"]) > 5 else "") + ")")
    if b["error"]:
        _anotar(ahora, f"[ERROR] {b['error']} (quedan {b['esperan']} en la cola)", falla=True)
        return 1
    if r["poner"] or r["quitar"]:
        _anotar(ahora, f"[OK] {resumen}")
    try:
        (RAIZ_REPO / "logs" / "nube_ultima_falla.txt").unlink(missing_ok=True)      # salió bien: la próxima falla se anota
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
