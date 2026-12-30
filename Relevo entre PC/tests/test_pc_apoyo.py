# -*- coding: utf-8 -*-
"""Lo que hace y no hace el PC de apoyo. Nada real: carpetas de prueba y órdenes de mentira."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "Relevo entre PC"), str(RAIZ / "Sistema Intercambio")]
import actualizar_todo  # noqa: E402
import instalar  # noqa: E402
import planilla_escritura  # noqa: E402
import procesar  # noqa: E402
import relevo  # noqa: E402


@pytest.fixture
def apoyo(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    relevo._escribir(relevo._ruta_config(), {"rol": "apoyo", "clave": "a" * 40})


def test_encuentra_las_carpetas_por_lo_que_tienen_dentro(tmp_path):
    base = tmp_path / "QUEMPIN SPA"
    (base / instalar.FORMULACION).mkdir(parents=True)
    fac = base / "Sitio" / "2" / "3" / "4" / "Centro de Costos"      # el último nivel que se revisa
    (fac / "Facturas y Boletas").mkdir(parents=True)
    (fac / "Centro de Costos.xlsx").touch()
    af = base / "Sitio - Documentos" / "AF"
    af.mkdir(parents=True)
    (af / instalar.LIBRO_AF).touch()
    (tmp_path / "Otra cosa").mkdir()
    assert instalar.buscar(tmp_path) == {"onedrive": [base], "facturas": [fac], "analisis": [af]}


@pytest.mark.skipif(os.name != "nt", reason="uniones de Windows")
def test_une_la_carpeta_y_no_pisa_otra(tmp_path):
    origen, destino = tmp_path / "sharepoint", tmp_path / "repo" / "Análisis Financiero"
    origen.mkdir()
    (origen / "libro.txt").write_text("x")
    assert instalar.unir(destino, origen) == "unida"
    assert (destino / "libro.txt").read_text() == "x"
    assert instalar.unir(destino, origen) == "ya estaba"
    otra = tmp_path / "otra"
    otra.mkdir()
    with pytest.raises(RuntimeError, match="ya existe"):
        instalar.unir(otra, origen)


def test_el_apoyo_no_inventa_la_clave_de_la_planilla(apoyo, tmp_path, monkeypatch):
    monkeypatch.delenv(planilla_escritura.VARIABLE_CLAVE, raising=False)
    with pytest.raises(RuntimeError, match="falta la contraseña"):
        planilla_escritura.clave_hoja(tmp_path / "planilla.clave")
    assert not (tmp_path / "planilla.clave").exists()


def test_el_apoyo_no_manda_correos_ni_mueve_carpetas(apoyo, tmp_path, monkeypatch):
    raiz = tmp_path / "Intercambio"
    for sub in ("buzon", "procesado", "publicado"):
        (raiz / sub).mkdir(parents=True)
    corridos = []
    pasos = tuple((n, lambda r, p, f, n=n: (corridos.append(n), ("ok", None))[1]) for n, _ in procesar.PASOS)
    monkeypatch.setattr(procesar.intercambio, "es_carpeta_de_intercambio", lambda r: True)
    monkeypatch.setattr(procesar, "publicar_estado", lambda *a, **k: "igual")
    monkeypatch.setattr(procesar, "RUTA_CANDADO", tmp_path / "p.lock")
    procesar.procesar(raiz, pasos=pasos, ruta_estado=tmp_path / "e.json")
    assert set(corridos) == {n for n, _ in procesar.PASOS} - set(procesar.PASOS_SOLO_PRINCIPAL)
    assert {"correo-rendiciones", "carpetas-oferta"} <= set(procesar.PASOS_SOLO_PRINCIPAL) <= {n for n, _ in procesar.PASOS}


def test_en_el_principal_corren_todos_los_pasos(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert not relevo.es_apoyo()


def test_lee_las_facturas_con_los_mismos_permisos_que_la_tarea(monkeypatch):
    monkeypatch.setattr(actualizar_todo.shutil, "which", lambda n: "claude")
    tarea = (RAIZ / ".claude/skills/Actualizar_Finanzas/tarea_programada.cmd").read_text(encoding="utf-8")
    for permiso in actualizar_todo.orden_claude():
        if "(" in permiso:
            assert permiso in tarea


def test_solo_corre_en_el_apoyo(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(actualizar_todo, "pasos", lambda: pytest.fail("no debía correr"))
    assert actualizar_todo.main([]) == 2


def test_no_actualiza_con_codigo_cambiado(tmp_path, monkeypatch):
    remoto, repo = tmp_path / "remoto.git", tmp_path / "repo"

    def git(*a, en=repo):
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=en, check=True, capture_output=True)
    git("init", "--bare", "-b", "master", str(remoto), en=tmp_path)
    git("clone", str(remoto), str(repo), en=tmp_path)
    git("checkout", "-B", "master")
    (repo / "a.txt").write_text("1")
    git("add", ".")
    git("commit", "-m", "x")
    git("push", "-u", "origin", "master")
    git("branch", "gh-pages")
    git("push", "-u", "origin", "gh-pages")
    git("worktree", "add", str(tmp_path / "gh"), "gh-pages")
    monkeypatch.setattr(actualizar_todo, "RAIZ", repo)
    monkeypatch.setattr(actualizar_todo, "GH_PAGES", tmp_path / "gh")
    monkeypatch.setattr(actualizar_todo.git, "__defaults__", None)
    monkeypatch.setattr(actualizar_todo.git, "__kwdefaults__", {"repo": repo})
    assert actualizar_todo.poner_codigo_al_dia() is None
    (repo / "a.txt").write_text("2")
    assert "sin guardar" in actualizar_todo.poner_codigo_al_dia()


def test_los_conjuntos_no_repiten_archivos_y_ninguno_va_a_git():
    rutas = [r for rs in relevo.CONJUNTOS.values() for r in rs] + list(relevo.DERIVADOS) + list(relevo.SOLO_AL_APOYO)
    assert len(rutas) == len(set(rutas))
    r = subprocess.run(["git", "check-ignore", "--no-index", "--stdin", "-z"], cwd=RAIZ, input="\0".join(rutas).encode(), capture_output=True)
    assert set(r.stdout.decode().strip("\0").split("\0")) == set(rutas)
