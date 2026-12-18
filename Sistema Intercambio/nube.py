# -*- coding: utf-8 -*-
"""El Portal en la nube (migración en paralelo, etapa 2): sube a Cloudflare D1 lo que el Portal lee de la carpeta.

    py -3.14 nube.py               # dice qué subiría, sin subir
    py -3.14 nube.py subir         # sube lo que cambió (lo corre tarea_procesador.cmd después de cada vuelta)
    py -3.14 nube.py configurar    # crea la CLAVE_SYNC de este PC y la carga en el Worker (una vez)

Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md (carpeta Proyectos Claude).

Lleva **lo mismo que el resumen del teléfono** (`resumen_movil.PARTES` y `armar_parte`, una sola regla: dos
caminos que eligen archivos terminarían eligiendo distinto), pero archivo por archivo y sin cifrar: el Worker del
Portal está detrás de Cloudflare Access. Cada archivo va con la huella de su texto; solo se sube lo que cambió y se
borra lo que ya no está. Cada vuelta deja además la hora de revisión («Solo lectura · nube, datos de las HH:MM»),
como máximo cada LATIDO_SEG si nada cambió.

Sube a la puerta del PC (`Visualizador Web/nube/src/sync.js`, Worker «portal-quempin-sync», sin Access), con la
CLAVE_SYNC de este PC: vive solo en `%LOCALAPPDATA%\\QUEMPIN\\nube-portal.json` (fuera de OneDrive y git). Sin clave
o sin red no falla la tarea: se anota y sigue en la vuelta siguiente. Cada subida o falla va a
`logs/nube_AAAA-MM.log`; una vuelta sin cambios no anota nada.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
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


def archivos_locales(raiz: Path) -> dict[str, dict]:
    """{ruta: {"m", "texto", "sha"}} de todo lo que lleva el resumen del teléfono."""
    import resumen_movil
    salida = {}
    for parte in resumen_movil.PARTES:
        for ruta, e in resumen_movil.armar_parte(raiz, parte)["archivos"].items():
            t = texto_de(e["d"])
            salida[ruta] = {"m": int(e["m"]), "texto": t, "sha": huella(t)}
    return salida


def plan(locales: dict[str, dict], remotos: dict[str, str]) -> tuple[list[str], list[str], list[str]]:
    """(poner, quitar, grandes): lo que cambió o falta allá, lo que allá sobra, y lo que no cabe en D1."""
    grandes = sorted(r for r, e in locales.items() if len(e["texto"].encode("utf-8")) > MAX_ARCHIVO)
    poner = sorted(r for r, e in locales.items() if remotos.get(r) != e["sha"] and r not in grandes)
    quitar = sorted(r for r in remotos if r not in locales)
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

    def _pedir(self, metodo: str, ruta: str, params: dict | None = None, cuerpo: bytes | None = None):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        req = urllib.request.Request(self.url + ruta + q, data=cuerpo, method=metodo, headers={
            "x-clave-sync": self.clave, "content-type": "application/json; charset=utf-8", "user-agent": "QUEMPIN-procesador"})
        try:
            with urllib.request.urlopen(req, timeout=LIMITE_SEG) as r:
                return json.loads(r.read().decode("utf-8"))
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


def sincronizar(raiz: Path, puerta, ahora: datetime | None = None, subir: bool = True) -> dict:
    """Compara con la nube y, con subir=True, sube lo que cambió. Devuelve {poner, quitar, grandes, latido}."""
    ahora = ahora or datetime.now().astimezone()
    locales = archivos_locales(raiz)
    remoto = puerta.indice()
    poner, quitar, grandes = plan(locales, remoto.get("archivos") or {})
    latido = bool(poner or quitar) or latido_toca(remoto.get("revisado"), ahora)
    if subir:
        for r in poner:
            puerta.poner(r, locales[r])
        for r in quitar:
            puerta.quitar(r)
        if latido:
            puerta.revisado(ahora.isoformat(timespec="seconds"))
    return {"poner": poner, "quitar": quitar, "grandes": grandes, "latido": latido, "total": len(locales)}


def _anotar(ahora: datetime, texto: str) -> None:
    print(texto)
    try:
        carpeta = RAIZ_REPO / "logs"
        carpeta.mkdir(exist_ok=True)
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
        _anotar(ahora, f"[ERROR] {error}")
        return 1
    resumen = f"{r['total']} archivos; subir {len(r['poner'])}, borrar {len(r['quitar'])}"
    if r["grandes"]:
        _anotar(ahora, f"[AVISO] no caben en D1 (más de {MAX_ARCHIVO // 1024} KB): {', '.join(r['grandes'])}")
    if args.accion != "subir":
        print(f"[OK] {resumen} (sin subir)")
        return 0
    if r["poner"] or r["quitar"]:
        _anotar(ahora, f"[OK] {resumen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
