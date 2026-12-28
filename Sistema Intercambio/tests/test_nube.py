"""nube.py: lo que el PC sube al Portal en la nube (etapa 2). Carpeta de mentira en tmp_path y puerta de mentira."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import nube
import resumen_movil

AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=timezone(timedelta(hours=-3)))


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Ninguna prueba llega a Cloudflare: la Puerta de verdad falla como sin conexión."""
    def cortada(self, *a, **k):
        raise ConnectionError("sin conexión con la nube (prueba)")
    monkeypatch.setattr(nube.Puerta, "_pedir", cortada)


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

    # Etapa 3: la cola de lo que escribió el Portal en la nube
    cola: list = None
    contenidos: dict = None
    propias_: list = None

    def escribir(self, id_, ruta, contenido, op="poner"):
        self.cola = self.cola or []
        self.contenidos = self.contenidos or {}
        self.cola.append({"id": id_, "ruta": ruta, "op": op, "tipo": "json" if ruta.endswith(".json") else "binario"})
        if contenido is not None:
            self.contenidos[id_] = contenido if isinstance(contenido, bytes) else contenido.encode("utf-8")
        self.archivos[ruta] = f"nube-{id_}"

    def escritos(self):
        self.pedidos.append(("escritos",))
        return {"pendientes": [dict(x) for x in (self.cola or [])], "propias": list(self.propias_ or [])}

    def escrito(self, id_):
        return self.contenidos[id_]

    def aplicados(self, lista):
        self.pedidos.append(("aplicados", [x["id"] for x in lista]))
        self.resultados = {x["id"]: x["resultado"] for x in lista}
        hechos = {x["id"] for x in lista}
        for x in list(self.cola or []):
            if x["id"] in hechos:
                self.cola.remove(x)
                if self.archivos.get(x["ruta"]) == f"nube-{x['id']}":
                    self.archivos[x["ruta"]] = "aplicado"


def _escribir(raiz: Path, ruta: str, datos):
    p = raiz / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def carpeta(tmp_path):
    _escribir(tmp_path, "publicado/requerimientos.json", {"datos": {"requerimientos": [{"n": 1, "t": "Café"}]}})
    _escribir(tmp_path, "publicado/estado.json", {"datos": {"ok": True}})
    _escribir(tmp_path, "publicado/uso-portal/x.json", {"no": "va"})            # lo crudo de cada navegador
    _escribir(tmp_path, "procesado/x.json", {"no": "va"})
    return tmp_path


def test_lleva_lo_del_resumen_del_telefono_y_lo_extra(carpeta):
    _escribir(carpeta, "publicado/precios-referencia.json", {"datos": {"p": 1}})
    _escribir(carpeta, "publicado/uso-portal-resumen.json", {"datos": {}})
    _escribir(carpeta, "publicado/presencia/abc.json", {"datos": {}})
    (carpeta / "publicado" / "cc-revision").mkdir()
    (carpeta / "publicado" / "cc-revision" / "foto.jpg").write_bytes(b"\xff\xd8")
    locales = nube.archivos_locales(carpeta)
    esperado = {"publicado/precios-referencia.json", "publicado/uso-portal-resumen.json", "publicado/presencia/abc.json"}
    for parte in resumen_movil.PARTES:
        esperado |= set(resumen_movil.armar_parte(carpeta, parte)["archivos"])
    assert set(locales) == esperado
    assert "publicado/requerimientos.json" in locales
    assert not any(r.startswith(("procesado/", "publicado/uso-portal/", "publicado/cc-revision/")) for r in locales)


def test_lo_extra_cabe_en_la_puerta_del_pc():
    """sync.js acepta solo lo de RUTA_VALIDA (copia en nube.SUBIBLE): lo extra también tiene que cumplirlo."""
    for ruta in nube.EXTRA + tuple(f"{c}/x.json" for c in nube.EXTRA_CARPETAS) + ("procesado/2026-12/x_y.json",):
        assert nube.SUBIBLE.match(ruta), ruta


def test_la_regla_de_subida_es_la_de_la_puerta_del_pc():
    sync = (Path(nube.CARPETA_NUBE) / "src" / "sync.js").read_text(encoding="utf-8")
    m = re.search(r"^const RUTA_VALIDA = /(.+)/;$", sync, re.M)
    assert m and m.group(1) == nube.SUBIBLE.pattern


def test_lleva_lo_procesado_de_tres_meses_sin_lo_grande_ni_los_nombres_raros(carpeta):
    for mes in ("2026-12", "2026-11", "2026-10", "2026-09"):
        _escribir(carpeta, f"procesado/{mes}/20261201-101500_portal_observacion_ab12.json", {"resultado": {"estado": "ok"}})
    _escribir(carpeta, "procesado/2026-12/20261222-093852_sistema-quempin_pedir-vuelta_96db (2).json", {"x": 1})
    _escribir(carpeta, "procesado/2026-12/x\u202egpj.json", {"x": 1})
    _escribir(carpeta, "procesado/2026-12/grande_portal_borrador-cotizacion_x.json", {"x": "a" * (nube.MAX_PROCESADO + 10)})
    locales = nube.archivos_locales(carpeta, datetime(2026, 12, 28, 10, 0))
    procesado = sorted(r for r in locales if r.startswith("procesado/"))
    assert procesado == [f"procesado/{m}/20261201-101500_portal_observacion_ab12.json" for m in ("2026-10", "2026-11", "2026-12")] + \
        ["procesado/2026-12/20261222-093852_sistema-quempin_pedir-vuelta_96db (2).json"]
    # En enero la ventana cruza el año
    enero = nube.archivos_locales(carpeta, datetime(2027, 1, 5, 10, 0))
    assert {r[10:17] for r in enero if r.startswith("procesado/")} == {"2026-11", "2026-12"}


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
    assert p.pedidos == [("escritos",), ("indice",)]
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
    assert r["poner"] and p.pedidos == [("escritos",), ("indice",)]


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
    assert nube.main(["subir"]) == 1
    log = next((tmp_path / "logs").glob("nube_*.log")).read_text(encoding="utf-8")
    assert "sin conexión" in log


def test_la_clave_no_se_imprime_ni_va_en_git():
    texto = (Path(nube.__file__)).read_text(encoding="utf-8")
    assert "token_urlsafe" in texto and "print(actual" not in texto


# ---- Etapa 3: lo que escribió el Portal en la nube baja a la carpeta ----

CASOS = json.loads((Path(nube.__file__).parents[1] / "Visualizador Web" / "nube" / "pruebas" / "rutas-casos.json")
                   .read_text(encoding="utf-8"))


def test_la_regla_de_rutas_es_la_misma_que_la_de_los_workers():
    for ruta, esperado in CASOS["escribible"].items():
        assert nube.escribible(ruta) is esperado, ruta
    for ruta, esperado in CASOS["borrable"].items():
        assert nube.borrable(ruta) is esperado, ruta


def test_baja_un_mensaje_con_sus_adjuntos_en_orden(carpeta):
    p = PuertaDeMentira()
    p.escribir(1, "buzon/adjuntos/rd-1/boleta.jpg", b"\xff\xd8\x00binario")
    p.escribir(2, "buzon/20261228-101500_portal_rendicion_rd-1.json", '{"tipo":"rendicion","n":"Café"}')
    r = nube.sincronizar(carpeta, p, AHORA)
    assert (carpeta / "buzon/adjuntos/rd-1/boleta.jpg").read_bytes() == b"\xff\xd8\x00binario"
    assert json.loads((carpeta / "buzon/20261228-101500_portal_rendicion_rd-1.json").read_text(encoding="utf-8"))["n"] == "Café"
    assert [h["ruta"] for h in r["bajada"]["aplicados"]] == ["buzon/adjuntos/rd-1/boleta.jpg",
                                                            "buzon/20261228-101500_portal_rendicion_rd-1.json"]
    assert p.cola == []
    # Bajar va antes que subir: el mensaje ya está en la carpeta y sube como cualquier otro
    i_aplicados = next(i for i, x in enumerate(p.pedidos) if x[0] == "aplicados")
    assert i_aplicados < p.pedidos.index(("indice",))


def test_un_mensaje_del_buzon_nunca_reemplaza_otro(carpeta):
    _escribir(carpeta, "buzon/x.json", {"original": True})
    p = PuertaDeMentira()
    p.escribir(1, "buzon/x.json", '{"otro":true}')
    r = nube.sincronizar(carpeta, p, AHORA)
    assert json.loads((carpeta / "buzon/x.json").read_text(encoding="utf-8")) == {"original": True}
    assert r["bajada"]["rechazados"][0]["resultado"].startswith("rechazado: ya hay")


def test_el_mismo_mensaje_dos_veces_queda_aplicado_sin_tocarlo(carpeta):
    (carpeta / "buzon").mkdir(exist_ok=True)
    (carpeta / "buzon/x.json").write_bytes(b'{"a":1}')
    p = PuertaDeMentira()
    p.escribir(1, "buzon/x.json", '{"a":1}')
    r = nube.sincronizar(carpeta, p, AHORA)
    assert r["bajada"]["aplicados"][0]["resultado"] == "aplicado (ya estaba)"


def test_el_archivo_del_navegador_de_la_nube_se_reemplaza(carpeta):
    ruta = "publicado/ejecucion/k3j4h5g6f7d8.json"
    _escribir(carpeta, ruta, {"v": 1})
    p = PuertaDeMentira()
    p.escribir(1, ruta, '{"v":2}')
    nube.sincronizar(carpeta, p, AHORA)
    assert json.loads((carpeta / ruta).read_text(encoding="utf-8")) == {"v": 2}
    assert not list((carpeta / "publicado/ejecucion").glob("*.tmp"))


def test_rutas_fuera_de_la_regla_o_json_roto_se_rechazan_sin_escribir(carpeta):
    p = PuertaDeMentira()
    p.escribir(1, "publicado/requerimientos.json", '{"hackeado":true}')
    p.escribir(2, "buzon/../../fuera.json", '{"a":1}')
    p.escribir(3, "buzon/roto.json", '{roto')
    p.escribir(4, "publicado/accesos.json", None, op="borrar")
    antes = (carpeta / "publicado/requerimientos.json").read_text(encoding="utf-8")
    r = nube.sincronizar(carpeta, p, AHORA)
    assert (carpeta / "publicado/requerimientos.json").read_text(encoding="utf-8") == antes
    assert not (carpeta.parent / "fuera.json").exists()
    assert not (carpeta / "buzon/roto.json").exists()
    assert [h["resultado"].split(":")[0] for h in r["bajada"]["rechazados"]] == ["rechazado"] * 4
    assert p.cola == []


def test_retirar_un_pedido_y_su_carpeta_de_adjuntos(carpeta):
    _escribir(carpeta, "buzon/x.json", {"a": 1})
    _escribir(carpeta, "buzon/adjuntos/rd-1/a.jpg", "x")
    p = PuertaDeMentira()
    p.escribir(1, "buzon/x.json", None, op="borrar")
    p.escribir(2, "buzon/adjuntos/rd-1", None, op="borrar")
    p.escribir(3, "buzon/y.json", None, op="borrar")
    r = nube.sincronizar(carpeta, p, AHORA)
    assert not (carpeta / "buzon/x.json").exists() and not (carpeta / "buzon/adjuntos/rd-1").exists()
    assert [h["resultado"] for h in r["bajada"]["aplicados"]] == ["aplicado", "aplicado", "aplicado (no estaba)"]


def test_si_falla_al_escribir_se_detiene_y_lo_demas_espera(carpeta, monkeypatch):
    p = PuertaDeMentira()
    p.escribir(1, "buzon/adjuntos/rd-1/a.jpg", b"x")
    p.escribir(2, "buzon/m.json", '{"a":1}')
    real = nube._aplicar

    def falla_el_adjunto(raiz, e, puerta):
        if e["id"] == 1:
            raise OSError("OneDrive no deja escribir")
        return real(raiz, e, puerta)
    monkeypatch.setattr(nube, "_aplicar", falla_el_adjunto)
    r = nube.sincronizar(carpeta, p, AHORA)
    assert "OneDrive" in r["bajada"]["error"] and r["bajada"]["esperan"] == 2
    assert not (carpeta / "buzon/m.json").exists()            # el mensaje no llega antes que su adjunto
    assert [x["id"] for x in p.cola] == [1, 2]


def test_lo_que_espera_en_la_cola_no_se_pisa_ni_se_borra(carpeta):
    p = PuertaDeMentira()
    nube.sincronizar(carpeta, p, AHORA)
    p.escribir(9, "publicado/requerimientos.json", None, op="borrar")       # (una fila «nube-9» de mentira)
    p.cola.clear()
    p.archivos["buzon/espera.json"] = "nube-10"
    poner, quitar, _ = nube.plan(nube.archivos_locales(carpeta), p.archivos)
    assert "publicado/requerimientos.json" not in poner
    assert "buzon/espera.json" not in quitar


def test_lo_de_publicado_que_escribio_la_nube_no_se_borra_de_alla(carpeta):
    remotos = {"publicado/uso-portal/nube1.json": "aplicado", "publicado/presencia/nube1.json": "aplicado", "buzon/viejo.json": "x"}
    _, quitar, _ = nube.plan({}, remotos, propias=["publicado/uso-portal/nube1.json", "publicado/presencia/nube1.json"])
    assert quitar == ["buzon/viejo.json"]


def test_esquemas_json_tambien_sube(carpeta):
    _escribir(carpeta, "esquemas.json", {"publicaciones": {}})
    assert "esquemas.json" in nube.archivos_locales(carpeta)


def test_una_falla_repetida_se_anota_una_vez(monkeypatch, tmp_path):
    monkeypatch.setattr(nube, "RAIZ_REPO", tmp_path)
    for _ in range(3):
        nube._anotar(AHORA, "[ERROR] sin red", falla=True)
    nube._anotar(AHORA, "[OK] volvió")
    nube._anotar(AHORA, "[ERROR] sin red", falla=True)
    log = next((tmp_path / "logs").glob("nube_*.log")).read_text(encoding="utf-8").splitlines()
    assert [l.split(" ", 2)[2] for l in log] == ["[ERROR] sin red", "[OK] volvió", "[ERROR] sin red"]


def test_no_pide_borrar_lo_que_la_puerta_no_acepta():
    _, quitar, _ = nube.plan({}, {"buzon/x\u202egpj.json": "aplicado", "buzon/Observación.json": "aplicado"})
    assert quitar == ["buzon/Observación.json"]


def test_un_archivo_que_la_puerta_rechaza_se_salta_y_lo_demas_sigue(carpeta):
    class Quisquillosa(PuertaDeMentira):
        def poner(self, ruta, e):
            if ruta == "publicado/estado.json":
                raise RuntimeError("la nube respondió 400 ruta inválida")
            super().poner(ruta, e)
    p = Quisquillosa()
    r = nube.sincronizar(carpeta, p, datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc))
    assert len(r["saltados"]) == 1 and r["saltados"][0].startswith("publicado/estado.json")
    assert "publicado/requerimientos.json" in p.archivos and p.revisado_          # lo demás y el latido, igual


def test_sin_conexion_la_vuelta_se_corta_como_siempre(carpeta):
    class Caida(PuertaDeMentira):
        def poner(self, ruta, e):
            raise RuntimeError("la nube respondió 503")
    with pytest.raises(RuntimeError):
        nube.sincronizar(carpeta, Caida(), datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc))
