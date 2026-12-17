"""Respaldo diario de los registros del Portal (2026-11-09).

Lo que el Portal guarda vive solo en la carpeta de Intercambio (OneDrive):
``publicado/`` (Planificación, vehículos, ejecución, cierres, Gantt…),
``buzon/`` y ``procesado/``. OneDrive guarda versiones archivo por archivo, pero
no permite volver *todo* a como estaba un día. Este módulo deja un ``.zip``
por día con esas carpetas y la Planilla de Ingreso.

Destino (pedido del usuario, 2026-11-09): la carpeta «Copias de seguridad» dentro
de «Proyectos Claude», junto a las herramientas; ``QUEMPIN_RESPALDO_DESTINO`` lo cambia (p. ej. a un disco externo). Se guardan
los últimos ``DIAS_A_GUARDAR`` zips.

Restaurar: abrir el zip del día y copiar los archivos de vuelta a la carpeta de
Intercambio (cerrar antes el Portal y pausar el procesador).
"""
from __future__ import annotations

import os
import zipfile
from datetime import datetime
from pathlib import Path

CARPETAS = ("publicado", "buzon", "procesado")
# Lo que no se respalda: las fotos del Pañol viven en el Pañol (Cloudflare) y el procesador las vuelve a bajar
EXCLUIR = (("publicado", "panol-fotos"), ("publicado", "cc-revision"))   # imágenes que se rehacen desde el original
DIAS_A_GUARDAR = 30
PREFIJO = "intercambio-"


def destino() -> Path:
    propio = os.environ.get("QUEMPIN_RESPALDO_DESTINO")
    if propio:
        return Path(propio)
    # «Proyectos Claude» = la carpeta que contiene «Finanzas QUEMPIN» (vale también desde un worktree)
    for padre in Path(__file__).resolve().parents:
        if (padre / "Finanzas QUEMPIN").is_dir():
            return padre / "Copias de seguridad"
    return Path(__file__).resolve().parents[2] / "Copias de seguridad"


def nombre_del_dia(fecha: datetime | None = None) -> str:
    return f"{PREFIJO}{(fecha or datetime.now()):%Y-%m-%d}.zip"


def respaldar(raiz: Path, planilla: Path | None = None, carpeta: Path | None = None,
              fecha: datetime | None = None) -> tuple[Path, int]:
    """Escribe el zip del día (lo reemplaza si ya existe) y poda los viejos.
    Devuelve (ruta del zip, cantidad de archivos)."""
    carpeta = carpeta or destino()
    carpeta.mkdir(parents=True, exist_ok=True)
    final = carpeta / nombre_del_dia(fecha)
    temporal = final.with_suffix(".zip.tmp")
    n = 0
    with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED) as z:
        for sub in CARPETAS:
            base = Path(raiz) / sub
            if not base.is_dir():
                continue
            for archivo in sorted(base.rglob("*")):
                if archivo.is_file() and not any(sub == s and archivo.relative_to(base).parts[:1] == (d,) for s, d in EXCLUIR):
                    try:
                        z.write(archivo, Path(sub) / archivo.relative_to(base))
                        n += 1
                    except OSError:
                        pass   # archivo solo en la nube o bloqueado: se toma mañana
        if planilla and Path(planilla).is_file():
            try:
                z.write(planilla, Path("planilla") / Path(planilla).name)
                n += 1
            except OSError:
                pass
    os.replace(temporal, final)
    for viejo in sorted(carpeta.glob(f"{PREFIJO}*.zip"))[:-DIAS_A_GUARDAR]:
        viejo.unlink(missing_ok=True)
    return final, n
