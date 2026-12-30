# -*- coding: utf-8 -*-
"""
actualizar_todo.py -- El PC de apoyo actualiza todo, a mano («Actualizar todo.cmd», 2026-12-30).

Toma el turno (el principal espera), trae los datos al día y corre lo mismo que las tareas del principal: lee las
facturas nuevas con Claude Code, registra en la Planilla, actualiza Finanzas, publica los tableros y el resumen del
teléfono. Al final deja su paquete para el principal. No manda correos ni mueve carpetas: eso sigue en el principal.

  py -3.14 actualizar_todo.py            actualiza todo
  py -3.14 actualizar_todo.py --prueba   solo revisa y muestra qué haría; no escribe nada
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import relevo

RAIZ = relevo.RAIZ
SKILL = RAIZ / ".claude" / "skills" / "Actualizar_Finanzas"
DRIVER = SKILL / "driver.py"
INTERCAMBIO = RAIZ / "Sistema Intercambio"
GH_PAGES = RAIZ / ".worktrees" / "gh-pages"
ESPERA_SEG = 20 * 60
# Lo reescribe cada corrida de los reportes; en el PC de apoyo no vale nada y frenaría la actualización del código.
DESCARTABLE = "Sistema Analisis Financiero/Reportes/estado_reportes.json"

_LOG = None


def decir(texto: str = "") -> None:
    print(texto, flush=True)
    if _LOG:
        _LOG.write(texto + "\n")
        _LOG.flush()


def correr(titulo: str, orden: list[str], cwd: Path = RAIZ) -> int:
    decir(f"\n=== {titulo} ===")
    p = subprocess.Popen(orden, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    for linea in p.stdout:
        decir(linea.rstrip())
    return p.wait()


def git(*args, repo: Path = RAIZ) -> tuple[int, str]:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    return r.returncode, (r.stdout + r.stderr).rstrip()


def poner_codigo_al_dia() -> str | None:
    """El código de este PC igual al publicado en GitHub. Devuelve el problema, o None."""
    git("checkout", "--", DESCARTABLE)
    for repo, rama in ((RAIZ, "master"), (GH_PAGES, "gh-pages")):
        _, actual = git("branch", "--show-current", repo=repo)
        if actual != rama:
            return f"{repo} está en la rama «{actual}», no en «{rama}»"
        _, sucio = git("status", "--porcelain", repo=repo)
        if sucio:
            return f"{repo} tiene cambios sin guardar:\n{sucio[:600]}"
        codigo, texto = git("pull", "--ff-only", repo=repo)
        if codigo:
            return f"no se pudo traer {rama} de GitHub:\n{texto[-600:]}"
    return None


def orden_claude() -> list[str] | None:
    """La misma lectura de facturas de tarea_programada.cmd: con las mismas reglas y los mismos permisos."""
    claude = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude:
        return None
    return [claude, "-p", "Corre /Actualizar_Finanzas como corrida programada.",
            "--append-system-prompt-file", str(SKILL / "corrida_programada.md"), "--model", "sonnet",
            "--permission-mode", "dontAsk", "--allowedTools", "Read", "Glob", "Grep", "Bash(py -3.14 *)", "Bash(cd *)",
            "Edit(./Centro de Costos/Sistema/datos_extraidos.json)",
            "--disallowedTools", "Bash(* run*)", "Bash(*publicar*)", "Bash(*separar*)", "Bash(*eliminar*)"]


def pasos() -> list[tuple[str, int]]:
    py = sys.executable
    hechos = []
    orden = orden_claude()
    if orden:
        codigo = correr("Facturas nuevas (Claude Code)", orden)
        if codigo:
            decir("[AVISO] Claude Code no pudo leer las facturas nuevas: quedan pendientes.")
        hechos.append(("Leer facturas nuevas", codigo))
    else:
        decir("[AVISO] Claude Code no está en este PC: las facturas nuevas quedan pendientes.")
        hechos.append(("Leer facturas nuevas", 1))
    hechos.append(("Planilla de Ingreso", correr("Planilla de Ingreso", [py, "planilla_escritura.py"], INTERCAMBIO)))
    hechos.append(("Finanzas y tableros", correr("Finanzas y tableros", [py, str(DRIVER), "run", "--con-pendientes"])))
    hechos.append(("Resumen del teléfono", correr("Resumen del teléfono", [py, "resumen_movil.py", "publicar"], INTERCAMBIO)))
    return hechos


def main(argv=None) -> int:
    global _LOG
    argv = list(sys.argv[1:] if argv is None else argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    c = relevo.config()
    if not c or c["rol"] != "apoyo":
        print("[ERROR] Esto es para el PC de apoyo. En el principal lo hacen las tareas programadas.")
        return 2
    if c.get("onedrive"):
        os.environ["QUEMPIN_ONEDRIVE"] = c["onedrive"]
    import instalar
    if not instalar.revisar():
        print("\nHay algo que arreglar antes de actualizar (los [FALTA] de arriba). No se tocó nada.")
        return 1
    if "--prueba" in argv:
        relevo.cmd_estado()
        return correr("Qué haría (solo lectura)", [sys.executable, str(DRIVER), "status"])
    logs = RAIZ / "logs"
    logs.mkdir(exist_ok=True)
    with open(logs / f"actualizar_todo_{datetime.now():%Y-%m-%d_%H%M}.log", "w", encoding="utf-8") as _LOG:
        problema = poner_codigo_al_dia()
        if problema:
            decir(f"[ERROR] {problema}\nNo se actualizó nada.")
            return 1
        try:
            with relevo.turno("actualizar todo", ESPERA_SEG):
                hechos = pasos()
        except (relevo.Espera, relevo.Conflicto) as e:
            decir(f"\n[NO SE PUDO] {e}\nNo se actualizó nada. Vuelve a intentarlo en unos minutos.")
            return 1
        decir("\n" + "=" * 60)
        for nombre, codigo in hechos:
            decir(f"  {'LISTO   ' if codigo == 0 else 'REVISAR '} {nombre}")
        malos = [n for n, codigo in hechos if codigo]
        decir("Todo quedó al día." if not malos else f"Quedó algo por revisar. El detalle está en {_LOG.name}")
        decir("Espera a que OneDrive diga «Actualizado» antes de apagar este PC.")
        return 1 if malos else 0


if __name__ == "__main__":
    sys.exit(main())
