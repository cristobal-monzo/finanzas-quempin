# -*- coding: utf-8 -*-
"""El relevo entre dos PC, con el Worker de verdad (Node, D1 de mentira) y dos carpetas de prueba que comparten solo la
carpeta de SharePoint. Datos ficticios. Se salta sin Node 22.13+ (node:sqlite)."""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import relevo  # noqa: E402

LIBRO = "Centro de Costos/Excel/Centro de Costos.xlsx"
DATOS = "Centro de Costos/Sistema/datos_extraidos.json"
FLUJO = "Flujo de Caja/Excel/Flujo de Caja.xlsx"


def _node():
    node = shutil.which("node")
    if not node:
        return None
    v = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")
    return node if tuple(map(int, v[:2])) >= (22, 13) else None


@pytest.fixture(scope="module")
def node():
    n = _node()
    if not n:
        pytest.skip("sin Node 22.13+")
    return n


def test_pruebas_del_worker_pasan(node):
    nube = AQUI.parent / "nube"
    r = subprocess.run([node, "--test", *(str(p.relative_to(nube)) for p in (nube / "pruebas").glob("*.test.mjs"))],
                       cwd=nube, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]


class PC:
    """Un computador: su disco, su %LOCALAPPDATA% y la carpeta de SharePoint que ve (la baja `sincronizar`)."""

    def __init__(self, base: Path, rol: str, url: str, monkeypatch):
        self.raiz, self.local, self.rol, self.mp = base / rol / "finanzas", base / rol / "local", rol, monkeypatch
        self.sitio = (self.raiz / relevo.CARPETA_PAQUETES).parent
        self.sitio.mkdir(parents=True)
        (self.local / "QUEMPIN").mkdir(parents=True)
        (self.local / "QUEMPIN" / "equipo.json").write_text(json.dumps({"rol": rol, "clave": rol[0] * 40, "url": url}))

    def __enter__(self):
        self.mp.setenv("LOCALAPPDATA", str(self.local))
        return self

    def __exit__(self, *a):
        pass

    def poner(self, ruta, texto):
        (self.raiz / ruta).parent.mkdir(parents=True, exist_ok=True)
        (self.raiz / ruta).write_text(texto, encoding="utf-8")

    def leer(self, ruta):
        return (self.raiz / ruta).read_text(encoding="utf-8")

    def trabajar(self, hacer=lambda: None, **kw):
        with self, relevo.turno("prueba", raiz=self.raiz, **kw) as t:
            hacer()
            return t


@pytest.fixture
def pcs(tmp_path, node, monkeypatch):
    p = subprocess.Popen([node, "pruebas/servidor.mjs"], cwd=AQUI.parent / "nube", stdout=subprocess.PIPE, text=True)
    url = "http://127.0.0.1:" + p.stdout.readline().split()[1]
    monkeypatch.delenv(relevo.VARIABLE_EN_CURSO, raising=False)
    monkeypatch.setattr(relevo, "_archivos_mojon", lambda raiz: {"Intercambio": raiz / "estado.json"})
    monkeypatch.setattr(relevo, "_anotar", lambda texto: None)
    a, b = PC(tmp_path, "principal", url, monkeypatch), PC(tmp_path, "apoyo", url, monkeypatch)
    a.poner(LIBRO, "libro 1")
    a.poner(DATOS, "datos 1")
    a.poner(FLUJO, "flujo 1")

    def sincronizar():
        for de, hacia in ((a, b), (b, a)):
            shutil.copytree(de.sitio, hacia.sitio, dirs_exist_ok=True)
    yield a, b, sincronizar, url
    p.kill()
    p.wait()


def test_sin_configurar_no_hace_nada(tmp_path, monkeypatch):
    monkeypatch.delenv(relevo.VARIABLE_EN_CURSO, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(relevo, "pedir", lambda *a: pytest.fail("no debía llamar al turno"))
    with relevo.turno("x") as t:
        assert t is None
    assert not relevo.es_apoyo()


def test_una_configuracion_rota_no_deja_trabajar_sin_turno(tmp_path, monkeypatch):
    monkeypatch.delenv(relevo.VARIABLE_EN_CURSO, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    (tmp_path / "QUEMPIN").mkdir()
    (tmp_path / "QUEMPIN" / "equipo.json").write_text("{roto")
    with pytest.raises(RuntimeError):
        with relevo.turno("x"):
            pass


def test_ida_y_vuelta(pcs):
    a, b, sincronizar, _ = pcs
    with pytest.raises(relevo.Espera, match="primer paquete"):
        b.trabajar()
    a.trabajar()
    with pytest.raises(relevo.Espera, match="todavía no baja el paquete"):    # OneDrive atrasado
        b.trabajar()
    sincronizar()
    b.trabajar(lambda: b.poner(LIBRO, "libro 2"))
    assert b.leer(DATOS) == "datos 1"
    with pytest.raises(relevo.Espera):                                          # el principal tampoco se adelanta
        a.trabajar()
    assert a.leer(LIBRO) == "libro 1"
    sincronizar()
    a.trabajar()
    assert a.leer(LIBRO) == "libro 2"
    assert any(p.read_text() == "libro 1" for p in (a.local / "QUEMPIN" / "relevo-respaldos").rglob("*.xlsx"))


def test_sin_cambios_no_hay_paquete_nuevo(pcs):
    a, *_ = pcs
    a.trabajar()
    a.trabajar()
    assert len(list((a.raiz / relevo.CARPETA_PAQUETES).glob("*.cifrado"))) == 1


def test_en_la_carpeta_compartida_no_se_lee_nada(pcs, capsys):
    a, *_ = pcs
    a.poner(FLUJO, "saldo de la caja" * 50)
    a.trabajar()
    (paquete,) = [p for p in a.sitio.rglob("*") if p.is_file()]
    crudo = paquete.read_bytes()
    assert b"PK" != crudo[:2] and b"saldo" not in crudo and b"Flujo" not in crudo
    with pytest.raises(RuntimeError, match="no abre"):
        relevo.descifrar(crudo, "d" * 64)
    with a:
        assert relevo.cmd_extraer(a.raiz) == 0
    assert (a.local / "QUEMPIN" / "relevo-extraido" / FLUJO).read_text().startswith("saldo")


def test_mientras_uno_trabaja_el_otro_espera(pcs):
    a, b, sincronizar, _ = pcs
    a.trabajar()
    sincronizar()

    def el_otro():
        os.environ.pop(relevo.VARIABLE_EN_CURSO)          # en la vida real es otro computador
        with pytest.raises(relevo.Espera, match="apoyo está actualizando"):
            a.trabajar()
        b.__enter__()
    b.trabajar(el_otro)
    a.trabajar()


def test_un_proceso_hijo_no_pide_otro_turno(pcs):
    a, *_ = pcs
    a.trabajar(lambda: a.trabajar())
    with a:
        assert relevo._base()["n"] == 1


def test_los_dos_cambiaron_lo_mismo_es_conflicto_y_no_pisa_nada(pcs):
    a, b, sincronizar, _ = pcs
    a.trabajar()
    sincronizar()
    a.poner(DATOS, "datos del principal")                 # alguien trabajó fuera del turno
    b.trabajar(lambda: b.poner(LIBRO, "libro del apoyo"))
    sincronizar()
    with pytest.raises(relevo.Conflicto, match="Centro de Costos"):
        a.trabajar()
    assert (a.leer(LIBRO), a.leer(DATOS)) == ("libro 1", "datos del principal")
    with a:
        assert relevo.cmd_resolver("paquete", a.raiz) == 0
    assert (a.leer(LIBRO), a.leer(DATOS)) == ("libro del apoyo", "datos 1")


def test_resolver_con_lo_mio(pcs):
    a, b, sincronizar, _ = pcs
    a.trabajar()
    sincronizar()
    a.poner(LIBRO, "libro del principal")
    b.trabajar(lambda: b.poner(LIBRO, "libro del apoyo"))
    sincronizar()
    with a:
        assert relevo.cmd_resolver("mio", a.raiz) == 0
    sincronizar()
    b.trabajar()
    assert b.leer(LIBRO) == "libro del principal"


def test_cambios_en_libros_distintos_conviven(pcs):
    a, b, sincronizar, _ = pcs
    a.trabajar()
    sincronizar()
    a.poner(FLUJO, "flujo del principal")
    b.trabajar(lambda: b.poner(LIBRO, "libro del apoyo"))
    sincronizar()
    a.trabajar()
    assert (a.leer(LIBRO), a.leer(FLUJO)) == ("libro del apoyo", "flujo del principal")
    sincronizar()
    b.trabajar()
    assert b.leer(FLUJO) == "flujo del principal"


def test_si_el_trabajo_falla_lo_escrito_viaja_y_el_turno_se_suelta(pcs):
    a, b, sincronizar, _ = pcs
    a.trabajar()
    sincronizar()

    def falla():
        b.poner(LIBRO, "a medias")
        raise ValueError("x")
    with pytest.raises(ValueError):
        b.trabajar(falla)
    sincronizar()
    a.trabajar()
    assert a.leer(LIBRO) == "a medias"


def test_intercambio_atrasado_en_este_pc_espera(pcs):
    a, b, sincronizar, _ = pcs
    a.poner("estado.json", "{}")
    a.trabajar()
    sincronizar()
    with pytest.raises(relevo.Espera, match="Intercambio"):
        b.trabajar()
    b.poner("estado.json", "{}")
    b.trabajar()


def test_un_mensaje_ya_atendido_no_se_atiende_dos_veces(pcs, monkeypatch):
    a, b, sincronizar, _ = pcs
    monkeypatch.setattr(relevo, "_carpeta_intercambio", lambda: Path(os.environ["LOCALAPPDATA"]).parent / "Intercambio")
    inter = {pc.rol: pc.raiz.parent / "Intercambio" for pc in (a, b)}
    for i in inter.values():
        (i / "buzon").mkdir(parents=True)
        (i / "procesado" / "2027-01").mkdir(parents=True)
        (i / "buzon" / "m1.json").write_text("{}")
    a.trabajar(lambda: (inter["principal"] / "buzon" / "m1.json").rename(inter["principal"] / "procesado" / "2027-01" / "m1.json"))
    sincronizar()
    with pytest.raises(relevo.Espera, match="buzón"):
        b.trabajar()
    (inter["apoyo"] / "buzon" / "m1.json").unlink()        # OneDrive terminó
    b.trabajar()


def test_un_excel_abierto_no_deja_nada_a_medias(pcs, monkeypatch):
    a, b, sincronizar, _ = pcs
    a.trabajar()
    sincronizar()
    b.trabajar(lambda: (b.poner(LIBRO, "libro 2"), b.poner(DATOS, "datos 2")))
    sincronizar()
    real = os.replace

    def replace(de, hacia):
        if str(hacia).endswith("datos_extraidos.json"):
            raise PermissionError("abierto")
        return real(de, hacia)
    monkeypatch.setattr(relevo.os, "replace", replace)
    with pytest.raises(relevo.Espera, match="como estaba"):
        a.trabajar()
    assert (a.leer(LIBRO), a.leer(DATOS)) == ("libro 1", "datos 1")
    assert not [p for p in a.raiz.rglob("*.relevo") if p.is_file()]
    monkeypatch.setattr(relevo.os, "replace", real)
    a.trabajar()
    assert (a.leer(LIBRO), a.leer(DATOS)) == ("libro 2", "datos 2")


def test_sin_red_sigue_el_principal_y_nunca_el_apoyo(pcs, monkeypatch):
    a, b, *_ = pcs

    def sin_red(*args):
        raise ConnectionError("sin red")
    monkeypatch.setattr(relevo, "pedir", sin_red)
    assert a.trabajar() is None
    with pytest.raises(relevo.Espera):
        b.trabajar()
    (a.local / "QUEMPIN" / "relevo-ocupado.json").write_text(json.dumps({"equipo": "apoyo", "vence": 9e15}))
    with pytest.raises(relevo.Espera):                    # lo último que supo: el apoyo trabajaba
        a.trabajar()


def test_un_turno_abandonado_vence(pcs):
    a, b, sincronizar, url = pcs
    a.trabajar()
    sincronizar()
    with b:
        relevo.pedir(relevo.config(), "/tomar", {"motivo": "se apagó"})
    with pytest.raises(relevo.Espera):
        a.trabajar()
    urllib.request.urlopen(url + "/_vencer").read()
    a.trabajar()


def test_el_worker_no_lleva_claves():
    texto = (AQUI.parent / "nube" / "wrangler.toml").read_text(encoding="utf-8")
    assert not [ln for ln in texto.splitlines() if "CLAVE" in ln and not ln.startswith("#")]
