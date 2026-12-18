"""Las pruebas del Portal (tests/portal/): lo común está en portal_comun.py. El repo corre pytest con
--import-mode=importlib, que no agrega esta carpeta a sys.path: se agrega aquí, antes de que se lean las pruebas."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from portal_comun import navegador, sitio  # noqa: E402,F401  (un sitio de mentira y un Chromium por archivo)


def pytest_runtest_logreport(report):
    """En el CI (PORTAL_REINTENTOS = ruta de un archivo) guarda el error de cada prueba que se repitió.
    `-rR` solo da el nombre; con esto se ve la causa y se pueden quitar los --reruns (2026-12-18)."""
    import os
    destino = os.environ.get("PORTAL_REINTENTOS")
    if not destino or report.outcome != "rerun":
        return
    with open(destino, "a", encoding="utf-8") as f:
        f.write(f"===== {report.nodeid} ({report.when}) =====\n{report.longreprtext}\n\n")
