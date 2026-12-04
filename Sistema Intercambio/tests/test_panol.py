"""Espejo del Pañol QUEMPIN (panol.py, 2026-12-04): sin red, con un Pañol de mentira."""
import json

import pytest

import intercambio
import panol
import procesar

EXPORT = {
    "esquema": "panol", "version": 1, "generado": "2026-12-04T18:00:00.000Z", "plazo_dias": 7, "buzon_pendientes": 2,
    "resumen": {"herramientas": 2, "en_taller": 1, "fuera": 1, "atrasadas": 0},
    "items": [
        {"codigo": "H-0001", "tipo": "herramienta", "nombre": "Analizador de gases", "marca": "testo", "modelo": "300",
         "serie": "", "caracteristicas": "", "unidad": "Un.", "stock": 1, "baja": 0},
        {"codigo": "M-0001", "tipo": "material", "nombre": "Electrodo 7018", "marca": "", "modelo": "", "serie": "",
         "caracteristicas": "", "unidad": "kg", "stock": 12.5, "baja": 0},
    ],
    "fuera": [{"id": 9, "codigo": "H-0001", "proyecto": "908", "salida": "2026-12-01T12:00:00.000Z",
               "vence": "2026-12-08T12:00:00.000Z", "persona": "Juan", "nombre": "Analizador de gases", "marca": "testo",
               "modelo": "300", "caracteristicas": "", "proyecto_nombre": "En obra", "dias": 3, "atrasado": False}],
    "movimientos": [{"fecha": "2026-12-01T12:00:00.000Z", "tipo": "salida", "codigo": "H-0001", "cantidad": 1,
                     "proyecto": "908", "nota": "plazo 7 días", "persona": "Juan", "nombre": "Analizador de gases"}],
}


def _raiz(tmp_path, reqs=()):
    (tmp_path / "publicado").mkdir()
    if reqs:
        intercambio.publicar(tmp_path, "requerimientos", "procesador", {"requerimientos": list(reqs)}, validar=False)
    return tmp_path


class Panol:
    """El Pañol de mentira: guarda lo que se le pidió."""
    def __init__(self, export=EXPORT):
        self.export, self.pedidos = export, []

    def __call__(self, ruta, clave, cuerpo=None, metodo="GET"):
        self.pedidos.append((metodo, ruta, cuerpo))
        assert clave == "clave-prueba"
        if ruta == "export":
            return json.loads(json.dumps(self.export))
        return {"ok": True, "n": len(cuerpo)}


@pytest.fixture
def con_clave(monkeypatch):
    monkeypatch.setattr(panol, "clave", lambda: "clave-prueba")


def test_publica_el_espejo_sin_ids_ni_lo_que_cambia_con_el_dia(tmp_path, con_clave):
    raiz = _raiz(tmp_path)
    r = panol.ejecutar(raiz, pedir=Panol())
    assert r["estado"] == "ok" and r["items"] == 2 and r["fuera"] == 1
    d = intercambio.leer_publicacion(raiz, "panol")["datos"]
    assert d["url"].startswith("https://") and d["plazoDias"] == 7 and d["buzonPendientes"] == 2
    assert d["fuera"][0] == {"codigo": "H-0001", "nombre": "Analizador de gases", "persona": "Juan", "proyecto": "908",
                             "proyectoNombre": "En obra", "salida": "2026-12-01T12:00:00.000Z", "vence": "2026-12-08T12:00:00.000Z"}
    assert d["items"][1]["stock"] == 12.5 and d["items"][0]["baja"] is False


def test_sin_cambios_no_reescribe(tmp_path, con_clave):
    raiz = _raiz(tmp_path)
    panol.ejecutar(raiz, pedir=Panol())
    antes = (raiz / "publicado" / "panol.json").stat().st_mtime_ns
    otro = dict(EXPORT, generado="2026-12-05T10:00:00.000Z", fuera=[dict(EXPORT["fuera"][0], dias=4, atrasado=True)])
    r = panol.ejecutar(raiz, pedir=Panol(otro))
    assert r["cambio"] is False
    assert (raiz / "publicado" / "panol.json").stat().st_mtime_ns == antes


def test_sube_los_adjudicados_solo_cuando_cambian(tmp_path, con_clave):
    raiz = _raiz(tmp_path, [
        {"numero": 908, "estado": "Adjudicado", "titulo": "En obra"},
        {"numero": 909, "estado": "Cerrado", "titulo": "Entregada"},
        {"numero": 910, "estado": "Evaluación", "titulo": "En estudio"},
    ])
    p = Panol()
    r = panol.ejecutar(raiz, pedir=p)
    assert ("PUT", "proyectos", [{"n": "908", "nombre": "En obra"}]) in p.pedidos
    assert r["proyectos"] == 1
    p2 = Panol()
    r2 = panol.ejecutar(raiz, r["firma"], pedir=p2)
    assert [x[1] for x in p2.pedidos] == ["export"] and r2["proyectos"] is None and r2["firma"] == r["firma"]


def test_sin_clave_no_llama_al_panol(tmp_path):
    r = panol.ejecutar(_raiz(tmp_path), "f", pedir=Panol())
    assert r == {"estado": "sin-clave", "firma": "f"}


def test_el_paso_del_procesador_no_falla_sin_red(tmp_path, con_clave, monkeypatch):
    def _caido(*a, **k):
        raise ConnectionError("sin conexión con el Pañol (timeout)")
    monkeypatch.setattr(panol, "_pedir", _caido)
    msg, firma = procesar.paso_panol(_raiz(tmp_path), "f1", False)
    assert "vuelta siguiente" in msg and firma == "f1"


def test_el_paso_esta_en_el_procesador():
    assert "panol" in [n for n, _ in procesar.PASOS]
