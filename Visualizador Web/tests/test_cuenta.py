# -*- coding: utf-8 -*-
"""La cuenta Microsoft 365 (2026-11-26): una sola copia de `cuenta.js`.

El Portal la enlaza (../cuenta.js, que publicar.py copia a gh-pages) y el Formulador lleva una copia idéntica en
js/cuenta.js, con los nombres del equipo del registro del Portal para reconocer a cada persona."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "Visualizador Web"))
import candado  # noqa: E402
import publicar  # noqa: E402

CUENTA = RAIZ / "Visualizador Web" / "cuenta.js"
PORTAL = RAIZ / "Visualizador Web" / "portal" / "index.html"
# QUEMPIN_FORMULADOR: otra copia del Formulador (un worktree) en vez de la carpeta principal
FORMULADOR = Path(os.environ["QUEMPIN_FORMULADOR"]) if os.environ.get("QUEMPIN_FORMULADOR") else candado.RUTA_INDEX_FORMULADOR.parent


def _registro():
    html = PORTAL.read_text(encoding="utf-8")
    return json.loads(re.search(r'<script type="application/json" id="portal-registro">(.*?)</script>', html, re.S).group(1))


def test_el_formulador_lleva_la_misma_copia():
    """Si cambias cuenta.js, cópialo tal cual a js/cuenta.js del Formulador (otro repositorio)."""
    copia = FORMULADOR / "js" / "cuenta.js"
    if not copia.exists():
        pytest.skip("el Formulador de esta máquina aún no tiene js/cuenta.js")
    assert copia.read_bytes().replace(b"\r\n", b"\n") == CUENTA.read_bytes().replace(b"\r\n", b"\n")


def test_el_formulador_conoce_los_mismos_nombres():
    index = FORMULADOR / "index.html"
    if not (FORMULADOR / "js" / "cuenta.js").exists():
        pytest.skip("el Formulador de esta máquina aún no tiene js/cuenta.js")
    m = re.search(r"var NOMBRES = (\{.*?\});", index.read_text(encoding="utf-8"))
    assert m, "falta NOMBRES en el index.html del Formulador"
    reg = _registro()
    assert json.loads(m.group(1)) == {u: reg["nombres"][u] for u in reg["usuarios"]}


def test_el_portal_enlaza_cuenta_js_y_se_publica_con_ella(tmp_path):
    assert '<script src="../cuenta.js"></script>' in PORTAL.read_text(encoding="utf-8")
    gh = tmp_path / "gh-pages"
    gh.mkdir()
    publicar.preparar_estatico("portal", raiz_gh_pages=gh)
    assert (gh / "cuenta.js").read_bytes() == CUENTA.read_bytes()


def test_los_administradores_son_del_equipo():
    reg = _registro()
    assert reg["administradores"] and set(reg["administradores"]) <= set(reg["usuarios"])


def test_cuenta_js_no_lleva_secretos():
    """Solo el identificador de la app y del inquilino, que no son secretos: nada de client_secret ni tokens."""
    texto = CUENTA.read_text(encoding="utf-8").lower()
    assert "client_secret" not in texto and "refresh_token" not in texto
