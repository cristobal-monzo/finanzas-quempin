"""Corre las pruebas del Worker de la nube (Visualizador Web/nube) con node --test.

Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md.
Se salta si no hay Node 20 o más nuevo.
"""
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
        mayor = int(version.lstrip("v").split(".")[0])
    except ValueError:
        return None
    return node if mayor >= 20 else None


def test_pruebas_del_worker_pasan():
    node = _node()
    if not node:
        pytest.skip("sin Node 20+")
    archivos = sorted(str(p.relative_to(NUBE)) for p in (NUBE / "pruebas").glob("*.test.mjs"))
    assert archivos, "no hay pruebas del Worker"
    r = subprocess.run([node, "--test", *archivos], cwd=NUBE, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]


def test_el_worker_no_lleva_secretos_en_wrangler_toml():
    texto = (NUBE / "wrangler.toml").read_text(encoding="utf-8")
    for nombre in ("POLICY_AUD", "TEAM_DOMAIN", "CLAVE_SYNC"):
        for linea in texto.splitlines():
            if linea.strip().startswith("#"):
                continue
            assert nombre not in linea, f"{nombre} va como secreto, no en wrangler.toml"
