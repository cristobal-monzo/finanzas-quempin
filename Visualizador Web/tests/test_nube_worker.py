"""Corre las pruebas del Worker de la nube (Visualizador Web/nube) con node --test.

Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md.
Se salta si no hay Node 22.13 o más nuevo (node:sqlite, la D1 de mentira de pruebas/d1.mjs).
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

NUBE = Path(__file__).resolve().parents[1] / "nube"


def _node():
    node = shutil.which("node")
    if not node:
        return None
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    try:
        mayor, menor = (int(x) for x in version.lstrip("v").split(".")[:2])
    except ValueError:
        return None
    return node if (mayor, menor) >= (22, 13) else None


def test_pruebas_del_worker_pasan():
    node = _node()
    if not node:
        pytest.skip("sin Node 22.13+")
    archivos = sorted(str(p.relative_to(NUBE)) for p in (NUBE / "pruebas").glob("*.test.mjs"))
    assert archivos, "no hay pruebas del Worker"
    r = subprocess.run([node, "--test", *archivos], cwd=NUBE, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]


def test_los_workers_no_llevan_secretos_en_su_configuracion():
    for archivo in ("wrangler.toml", "wrangler.sync.toml"):
        texto = (NUBE / archivo).read_text(encoding="utf-8")
        for nombre in ("POLICY_AUD", "TEAM_DOMAIN", "CLAVE_SYNC"):
            for linea in texto.splitlines():
                if linea.strip().startswith("#"):
                    continue
                assert nombre not in linea, f"{nombre} va como secreto, no en {archivo}"


def test_los_dos_workers_usan_la_misma_base():
    ids = [re.search(r'database_id = "([^"]+)"', (NUBE / a).read_text(encoding="utf-8")).group(1)
           for a in ("wrangler.toml", "wrangler.sync.toml")]
    assert ids[0] == ids[1]
