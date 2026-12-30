# -*- coding: utf-8 -*-
"""
instalar.py -- Prepara y revisa el PC de apoyo (2026-12-30). Guía: GUIA-PC-APOYO.md.

  py -3.14 instalar.py              busca las carpetas de SharePoint, las une a este repositorio y crea el acceso directo
  py -3.14 instalar.py claves       pide y comprueba las claves de este PC
  py -3.14 instalar.py revisar      dice qué falta; no cambia nada
  Si no encuentra una carpeta: --onedrive, --facturas y --analisis con la ruta completa.
"""
from __future__ import annotations

import argparse
import getpass
import importlib.metadata
import os
import shutil
import subprocess
import sys
from pathlib import Path

import relevo

RAIZ = relevo.RAIZ
FORMULACION = "Formulación de proyectos - Documentos"
LIBRO_AF = "Análisis de Proyectos 2026.xlsx"
ENLACES = {   # carpeta del repositorio: cómo se reconoce la de SharePoint
    "facturas": (Path("Centro de Costos") / "Sitio de comunicación - Centro de Costos 1", "Facturas y Boletas"),
    "analisis": (Path("Análisis Financiero"), LIBRO_AF),
}
PROFUNDIDAD = 5


def buscar(inicio: Path) -> dict[str, list[Path]]:
    """Las carpetas de SharePoint sincronizadas bajo el usuario: por lo que tienen dentro, no por su nombre, porque
    con otra cuenta OneDrive las puede dejar en otro lugar."""
    halladas = {"onedrive": [], "facturas": [], "analisis": []}
    raices = [p for p in inicio.iterdir() if p.is_dir() and "quempin" in p.name.casefold()]
    for raiz in raices:
        for carpeta, subs, archivos in os.walk(raiz):
            aqui = Path(carpeta)
            subs[:] = [s for s in subs if s not in (".git", ".worktrees", "node_modules", "Respaldos")]
            if FORMULACION in subs:
                halladas["onedrive"].append(aqui)
            if "Facturas y Boletas" in subs and "Centro de Costos.xlsx" in archivos:
                halladas["facturas"].append(aqui)
            if LIBRO_AF in archivos:
                halladas["analisis"].append(aqui)
            if len(aqui.relative_to(raiz).parts) >= PROFUNDIDAD:
                subs.clear()                      # al final: lo que hay dentro ya se miró
    return halladas


def unir(destino: Path, origen: Path) -> str:
    """Una unión de Windows (junction): la carpeta del repositorio es la de SharePoint. No pide administrador."""
    if destino.exists():
        if os.path.samefile(destino, origen):
            return "ya estaba"
        raise RuntimeError(f"{destino} ya existe y es otra carpeta: revísala y sácala de ahí antes de seguir")
    destino.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(destino), str(origen)], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise RuntimeError(f"no se pudo unir {destino}: {r.stdout}{r.stderr}")
    return "unida"


def instalar(args) -> int:
    if "onedrive" in str(RAIZ).casefold():
        print("[ERROR] Este repositorio está dentro de OneDrive. Clónalo fuera (GUIA-PC-APOYO.md, paso 3).")
        return 1
    print("Busco las carpetas de SharePoint en este PC…")
    halladas = buscar(Path.home())
    elegidas = {}
    for cual, rutas in halladas.items():
        dada = getattr(args, cual)
        rutas = [Path(dada)] if dada else rutas
        if len(rutas) != 1 or not rutas[0].is_dir():
            print(f"[FALTA] {cual}: " + ("no encontré la carpeta" if not rutas else "hay más de una: " + "; ".join(map(str, rutas)))
                  + f". Indícala con --{cual} \"ruta\".")
            continue
        elegidas[cual] = rutas[0]
        print(f"  {cual}: {rutas[0]}")
    if len(elegidas) < 3:
        return 1
    for cual, (destino, _) in ENLACES.items():
        print(f"  {destino}: {unir(RAIZ / destino, elegidas[cual])}")
    c = relevo._leer(relevo._ruta_config(), {})
    relevo._escribir(relevo._ruta_config(), {**c, "rol": "apoyo", "onedrive": str(elegidas["onedrive"])})
    acceso_directo()
    print("[OK] Carpetas listas. Sigue: py -3.14 instalar.py claves")
    return 0


def acceso_directo() -> None:
    orden = ("$w=New-Object -ComObject WScript.Shell;$a=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),"
             "'Actualizar todo QUEMPIN.lnk'));$a.TargetPath=$env:RELEVO_CMD;$a.WorkingDirectory=$env:RELEVO_DIR;$a.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", orden], check=True, env={
        **os.environ, "RELEVO_CMD": str(relevo.AQUI / "Actualizar todo.cmd"), "RELEVO_DIR": str(relevo.AQUI)})


def _intercambio():
    """Los módulos de Sistema Intercambio, con la ubicación de OneDrive de este PC."""
    c = relevo._leer(relevo._ruta_config(), {})
    if c.get("onedrive"):
        os.environ["QUEMPIN_ONEDRIVE"] = c["onedrive"]
    if str(RAIZ / "Sistema Intercambio") not in sys.path:
        sys.path.append(str(RAIZ / "Sistema Intercambio"))
    import planilla_escritura
    import ubicacion
    return planilla_escritura, ubicacion


def claves() -> int:
    planilla, _ = _intercambio()
    if relevo.cmd_configurar("apoyo"):
        return 1
    if not planilla.RUTA_CLAVE.is_file():
        from mercado_publico import _dpapi
        dada = getpass.getpass("Contraseña de la Planilla (en el principal: py -3.14 planilla_escritura.py clave): ").strip()
        if not dada:
            print("[ERROR] Vacía: no se guardó.")
            return 1
        planilla.RUTA_CLAVE.parent.mkdir(parents=True, exist_ok=True)
        planilla.RUTA_CLAVE.write_bytes(_dpapi(dada.encode("utf-8"), proteger=True))
        print("[OK] guardada cifrada para este usuario de Windows. Se comprueba en la primera actualización que escriba la Planilla.")
    tableros = RAIZ / ".contrasena_tableros"
    if not tableros.is_file():
        dada = getpass.getpass("Contraseña de los tableros (la del Portal): ").strip()
        if not dada:
            print("[ERROR] Vacía: no se guardó.")
            return 1
        tableros.write_text(dada + "\n", encoding="utf-8")
        print("[OK] guardada.")
    return 0 if revisar() else 1


def _excel_instalado() -> bool:
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Excel.Application"))
        return True
    except OSError:
        return False


def _versiones_malas() -> list[str]:
    malas = []
    for linea in (RAIZ / "requirements.lock").read_text(encoding="utf-8").splitlines():
        if "==" in linea and not linea.startswith("#"):
            nombre, version = linea.strip().split("==")
            try:
                if importlib.metadata.version(nombre) != version:
                    malas.append(nombre)
            except importlib.metadata.PackageNotFoundError:
                malas.append(nombre)
    return malas


def _corre(*orden) -> bool:
    try:
        return subprocess.run(orden, capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def revisiones():
    """(qué, está bien, cómo se arregla, es obligatorio)"""
    planilla, ubicacion = _intercambio()
    yield "Repositorio fuera de OneDrive", "onedrive" not in str(RAIZ).casefold(), "clónalo en C:\\QUEMPIN (guía, paso 3)", True
    yield "Python 3.14", sys.version_info[:2] == (3, 14), "instala Python 3.14 y usa «py -3.14»", True
    malas = _versiones_malas()
    yield "Librerías de Python", not malas, "py -3.14 -m pip install -r requirements.lock" + (f" ({', '.join(malas[:5])})" if malas else ""), True
    yield "Copia de gh-pages", (RAIZ / ".worktrees" / "gh-pages" / ".git").exists(), "git worktree add .worktrees/gh-pages gh-pages", True
    yield "GitHub con permiso para publicar", _corre("git", "-C", str(RAIZ), "push", "--dry-run", "origin", "HEAD:refs/heads/relevo-prueba"), "gh auth login && gh auth setup-git", True
    yield "Excel de escritorio", _excel_instalado(), "instala Office con Excel", True
    yield "Biblioteca de Formulación (Intercambio)", bool(ubicacion.ubicar_intercambio() and Path(ubicacion.ubicar_intercambio()).is_dir()), "sincronízala en SharePoint y corre instalar.py", True
    yield "Planilla de Ingreso", bool(ubicacion.ubicar_planilla()), "tiene que estar en la biblioteca de Formulación", True
    for cual, (destino, dentro) in ENLACES.items():
        yield f"Carpeta de SharePoint: {destino.name}", (RAIZ / destino / dentro).exists(), f"sincronízala y corre instalar.py (--{cual})", True
    yield "Contraseña de la Planilla", planilla.RUTA_CLAVE.is_file(), "py -3.14 instalar.py claves", True
    yield "Contraseña de los tableros", (RAIZ / ".contrasena_tableros").is_file(), "py -3.14 instalar.py claves", True
    try:
        c = relevo.config()
        relevo.pedir(c, "/estado")
        turno = c["rol"] == "apoyo"
    except Exception:  # noqa: BLE001 -- sin configurar, sin red o con la clave mala: lo mismo para quien instala
        turno = False
    yield "Turno entre los PC", turno, "revisa internet; luego py -3.14 instalar.py claves", True
    yield "Claude Code (lee las facturas nuevas)", bool(shutil.which("claude")), "sin él, las facturas nuevas quedan pendientes", False


def revisar() -> bool:
    listo = True
    for que, bien, arreglo, obligatorio in revisiones():
        print(f"  {'[OK]   ' if bien else '[FALTA]' if obligatorio else '[AVISO]'} {que}" + ("" if bien else f" -> {arreglo}"))
        listo = listo and (bien or not obligatorio)
    return listo


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description="Prepara y revisa el PC de apoyo.")
    ap.add_argument("accion", nargs="?", choices=["carpetas", "claves", "revisar"], default="carpetas")
    for cual in ("onedrive", "facturas", "analisis"):
        ap.add_argument(f"--{cual}")
    args = ap.parse_args(argv)
    try:
        if args.accion == "carpetas":
            return instalar(args)
        return claves() if args.accion == "claves" else (0 if revisar() else 1)
    except RuntimeError as e:
        print(f"[ERROR] {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
