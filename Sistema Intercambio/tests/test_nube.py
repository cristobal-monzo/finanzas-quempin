"""nube.py: lo que el PC sube al Portal en la nube (etapa 2). Carpeta de mentira en tmp_path y puerta de mentira."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import nube
import resumen_movil

AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=timezone(timedelta(hours=-3)))


class PuertaDeMentira:
    def __init__(self, archivos=None, revisado=None):
        self.archivos = dict(archivos or {})      # ruta -> sha
        self.textos = {}
        self.revisado_ = revisado
        self.pedidos = []

    def indice(self):
        self.pedidos.append(("indice",))
        return {"revisado": self.revisado_, "archivos": dict(self.archivos)}

    def poner(self, ruta, e):
        self.pedidos.append(("poner", ruta))
        self.archivos[ruta] = e["sha"]
        self.textos[ruta] = e["texto"]

    def quitar(self, ruta):
        self.pedidos.append(("quitar", ruta))
        self.archivos.pop(ruta, None)

    def revisado(self, t):
        self.pedidos.append(("revisado", t))
        self.revisado_ = t


def _escribir(raiz: Path, ruta: str, datos):
    p = raiz / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def carpeta(tmp_path):
    _escribir(tmp_path, "publicado/requerimientos.json", {"datos": {"requerimientos": [{"n": 1, "t": "Café"}]}})
    _escribir(tmp_path, "publicado/estado.json", {"datos": {"ok": True}})
    _escribir(tmp_path, "publicado/precios-referencia.json", {"no": "va"})       # NUNCA
    _escribir(tmp_path, "publicado/uso-portal/x.json", {"no": "va"})
    return tmp_path


def test_lleva_lo_mismo_que_el_resumen_del_telefono(carpeta):
    locales = nube.archivos_locales(carpeta)
    esperado = set()
    for parte in resumen_movil.PARTES:
        esperado |= set(resumen_movil.armar_parte(carpeta, parte)["archivos"])
    assert set(locales) == esperado
    assert "publicado/requerimientos.json" in locales
    assert not any(n in r for r in locales for n in resumen_movil.NUNCA)


def test_el_texto_es_el_json_compacto_con_tildes_y_su_huella(carpeta):
    e = nube.archivos_locales(carpeta)["publicado/requerimientos.json"]
    assert e["texto"] == '{"datos":{"requerimientos":[{"n":1,"t":"Café"}]}}'
    assert e["sha"] == nube.huella(e["texto"]) and len(e["sha"]) == 32
    assert json.loads(e["texto"]) == {"datos": {"requerimientos": [{"n": 1, "t": "Café"}]}}


def test_primera_vez_sube_todo_y_la_hora(carpeta):
    p = PuertaDeMentira()
    r = nube.sincronizar(carpeta, p, AHORA)
    assert set(r["poner"]) == set(nube.archivos_locales(carpeta))
    assert ("revisado", AHORA.isoformat(timespec="seconds")) in p.pedidos


def test_sin_cambios_no_sube_nada_ni_la_hora_antes_del_latido(carpeta):
    p = PuertaDeMentira()
    nube.sincronizar(carpeta, p, AHORA)
    p.pedidos.clear()
    r = nube.sincronizar(carpeta, p, AHORA + timedelta(minutes=5))
    assert r["poner"] == [] and r["quitar"] == [] and not r["latido"]
    assert p.pedidos == [("indice",)]
    r = nube.sincronizar(carpeta, p, AHORA + timedelta(minutes=16))
    assert r["latido"] and p.pedidos[-1][0] == "revisado"


def test_solo_sube_lo_que_cambio_y_borra_lo_que_ya_no_esta(carpeta):
    p = PuertaDeMentira()
    nube.sincronizar(carpeta, p, AHORA)
    _escribir(carpeta, "publicado/requerimientos.json", {"datos": {"requerimientos": []}})
    (carpeta / "publicado/estado.json").unlink()
    p.pedidos.clear()
    r = nube.sincronizar(carpeta, p, AHORA + timedelta(minutes=5))
    assert r["poner"] == ["publicado/requerimientos.json"]
    assert r["quitar"] == ["publicado/estado.json"]
    assert "publicado/estado.json" not in p.archivos


def test_ver_no_sube_nada(carpeta):
    p = PuertaDeMentira()
    r = nube.sincronizar(carpeta, p, AHORA, subir=False)
    assert r["poner"] and p.pedidos == [("indice",)]


def test_un_archivo_que_no_cabe_en_d1_no_se_sube(carpeta, monkeypatch):
    monkeypatch.setattr(nube, "MAX_ARCHIVO", 10)
    p = PuertaDeMentira()
    r = nube.sincronizar(carpeta, p, AHORA)
    assert "publicado/requerimientos.json" in r["grandes"]
    assert "publicado/requerimientos.json" not in p.archivos


def test_latido_toca():
    assert nube.latido_toca(None, AHORA)
    assert nube.latido_toca("roto", AHORA)
    assert not nube.latido_toca((AHORA - timedelta(minutes=14)).isoformat(), AHORA)
    assert nube.latido_toca((AHORA - timedelta(minutes=15)).isoformat(), AHORA)


def test_sin_clave_no_falla(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("QUEMPIN_NUBE_CLAVE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    import ubicacion
    monkeypatch.setattr(ubicacion, "ubicar_intercambio", lambda: str(tmp_path))
    assert nube.main(["subir"]) == 0
    assert "configurar" in capsys.readouterr().out


def test_sin_red_anota_y_devuelve_1(monkeypatch, tmp_path):
    monkeypatch.setenv("QUEMPIN_NUBE_CLAVE", "x" * 40)
    import ubicacion
    monkeypatch.setattr(ubicacion, "ubicar_intercambio", lambda: str(tmp_path))
    monkeypatch.setattr(nube, "RAIZ_REPO", tmp_path)

    def sin_red(self):
        raise ConnectionError("sin conexión con la nube (prueba)")
    monkeypatch.setattr(nube.Puerta, "indice", sin_red)
    assert nube.main(["subir"]) == 1
    log = next((tmp_path / "logs").glob("nube_*.log")).read_text(encoding="utf-8")
    assert "sin conexión" in log


def test_la_clave_no_se_imprime_ni_va_en_git():
    texto = (Path(nube.__file__)).read_text(encoding="utf-8")
    assert "token_urlsafe" in texto and "print(actual" not in texto
