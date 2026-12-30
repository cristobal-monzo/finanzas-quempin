"""Los avances de la app «Pauta de terreno» (terreno.py, 2026-12-30): sin red, con los datos de ejemplo del documento."""
import copy
import http.server
import json
import threading
from pathlib import Path

import pytest

import esquemas
import intercambio
import procesar
import resumen_movil
import terreno

EJEMPLO = json.loads((Path(terreno.__file__).parent / "esquemas" / "ejemplos" / "publicaciones" / "terreno" / "valido-1.json")
                     .read_text(encoding="utf-8"))["datos"]
TOKEN = "t" * 40


def _raiz(tmp_path, *fichas):
    (tmp_path / "publicado").mkdir()
    (tmp_path / "buzon").mkdir()
    _af(tmp_path, *fichas)
    return tmp_path


def _af(raiz, *fichas):
    intercambio.publicar(raiz, "analisis-financiero", "analisis-financiero", {"proyectos": [
        {"tag": t, "req": r, "nombre": "Proyecto " + t, "avance": a} for t, r, a in fichas]}, validar=False)


@pytest.fixture
def con_token(monkeypatch):
    monkeypatch.setattr(terreno, "token", lambda: TOKEN)


def _pide(datos=EJEMPLO):
    return lambda clave: copy.deepcopy(datos)


def _buzon(raiz):
    return intercambio.leer_buzon(raiz, destino="analisis-financiero")[0]


def test_publica_la_respuesta_tal_cual_y_no_reescribe_sin_cambios(tmp_path, con_token):
    raiz = _raiz(tmp_path)
    r = terreno.ejecutar(raiz, pedir=_pide())
    ruta = raiz / "publicado" / "terreno.json"
    assert r["informes"] == 3 and r["cambio"] and intercambio.leer_publicacion(raiz, "terreno")["datos"] == EJEMPLO
    antes = ruta.stat().st_mtime_ns
    assert terreno.ejecutar(raiz, r["firma"], pedir=_pide())["cambio"] is False and ruta.stat().st_mtime_ns == antes


def test_una_lista_vacia_con_respuesta_200_si_se_publica(tmp_path, con_token):
    # La app sin pautas publicadas no es un error (documento de Enzo, segunda versión)
    raiz = _raiz(tmp_path, ("CALD", "9003", None))
    intercambio.publicar(raiz, "terreno", "procesador", EJEMPLO)
    r = terreno.ejecutar(raiz, pedir=_pide({**EJEMPLO, "proyectos": []}))
    assert r["cambio"] and r["informes"] == 0 and _buzon(raiz) == []
    assert intercambio.leer_publicacion(raiz, "terreno")["datos"]["proyectos"] == []


def _falla(error):
    def pedir(clave):
        raise error
    return pedir


@pytest.mark.parametrize("pedir", [
    _falla(RuntimeError("la app de terreno respondió 401")), _falla(RuntimeError("la app de terreno respondió 503")),
    _falla(ConnectionError("sin conexión")), _pide({**EJEMPLO, "version": 2}), _pide({"version": 1, "url": "https://x"}), _pide([]),
])
def test_un_error_conserva_lo_publicado_y_deja_el_paso_con_error(tmp_path, con_token, monkeypatch, pedir):
    raiz = _raiz(tmp_path, ("CALD", "9003", None))
    intercambio.publicar(raiz, "terreno", "procesador", EJEMPLO)
    ruta = raiz / "publicado" / "terreno.json"
    antes = ruta.read_bytes()
    monkeypatch.setattr(terreno, "_pedir", pedir)
    with pytest.raises((RuntimeError, ConnectionError)):
        procesar.paso_terreno(raiz, None, False)
    assert ruta.read_bytes() == antes and _buzon(raiz) == []


def test_sin_token_se_salta_y_no_es_una_falla(tmp_path):
    detalle, firma = procesar.paso_terreno(_raiz(tmp_path), {"avances": {}}, False)
    assert "sin configurar" in detalle and firma is None
    assert "terreno" in [n for n, _ in procesar.PASOS]


def test_el_token_se_guarda_solo_si_sirve(tmp_path):
    ruta = tmp_path / "QUEMPIN" / "terreno-secretos.json"
    for malo in ("corto", "x" * 31, "x" * 20 + " " + "x" * 20):
        with pytest.raises(ValueError):
            terreno.guardar_token(malo, ruta)
    assert not ruta.exists()
    assert json.loads(terreno.guardar_token(TOKEN + "\n", ruta).read_text(encoding="utf-8")) == {"EXPORT_TOKEN": TOKEN}


# ---- La red de verdad, contra un servidor de mentira ----

@pytest.fixture
def servicio(monkeypatch):
    # conftest.py corta terreno._pedir en todas las pruebas: aquí se carga otra copia del módulo
    import importlib.util
    espec = importlib.util.spec_from_file_location("terreno_con_red", terreno.__file__)
    modulo = importlib.util.module_from_spec(espec)
    espec.loader.exec_module(modulo)
    visto = {"respuesta": (200, {}, b"{}"), "pedidos": []}

    class _H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            visto["pedidos"].append((self.path, self.headers.get("Authorization")))
            codigo, cabeceras, cuerpo = visto["respuesta"]
            self.send_response(codigo)
            for k, v in cabeceras.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *args):
            pass
    s = http.server.HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("QUEMPIN_TERRENO_URL", f"http://127.0.0.1:{s.server_address[1]}")
    yield modulo, visto
    s.shutdown()


def test_pide_con_el_token_en_la_cabecera(servicio):
    modulo, visto = servicio
    visto["respuesta"] = (200, {}, json.dumps(EJEMPLO).encode())
    assert modulo._pedir(TOKEN) == EJEMPLO
    assert visto["pedidos"] == [("/api/export", "Bearer " + TOKEN)]


@pytest.mark.parametrize("codigo, cuerpo, dice", [
    (401, b'{"error":"token"}', "no coincide"), (503, b'{"error":"sin-conexion"}', "token cargado"),
    (401, b'{"error":"sesion"}', "antigua"), (500, b"<html>", "500"), (200, b"<html>", "JSON"),
])
def test_los_errores_se_explican_sin_mostrar_el_token(servicio, codigo, cuerpo, dice):
    modulo, visto = servicio
    visto["respuesta"] = (codigo, {}, cuerpo)
    with pytest.raises(RuntimeError) as e:
        modulo._pedir(TOKEN)
    assert dice in str(e.value) and TOKEN not in str(e.value)


def test_una_redireccion_no_se_lleva_el_token(servicio):
    modulo, visto = servicio
    visto["respuesta"] = (302, {"Location": "/otro"}, b"")
    with pytest.raises(RuntimeError):
        modulo._pedir(TOKEN)
    assert [p for p, _ in visto["pedidos"]] == ["/api/export"]


# ---- El avance al Análisis Financiero ----

def _cambia(datos, **tareas):
    d = copy.deepcopy(datos)
    d["proyectos"][2]["tareas"].update(tareas)
    return d


def test_pide_el_avance_de_un_trabajo_unico_y_no_el_de_un_contrato(tmp_path, con_token):
    raiz = _raiz(tmp_path, ("CALD", "9003", None), ("MARM", "9010", None))
    r = terreno.ejecutar(raiz, pedir=_pide())
    (m,) = _buzon(raiz)
    assert m["proyecto"] == {"tag": "CALD"} and m["valores"] == {"% Avance": 0.6} and m["reemplaza"] == {"% Avance": None}
    assert esquemas.validar_mensaje({k: v for k, v in m.items() if not k.startswith("_")}) == []
    assert r["firma"] == {"avances": {"9003": 0.6}}
    # Mientras espera en el buzón, no pide otro
    terreno.ejecutar(raiz, r["firma"], pedir=_pide(_cambia(EJEMPLO, realizadas=4)))
    assert len(_buzon(raiz)) == 1


def test_actualiza_lo_suyo_y_respeta_lo_que_escribio_una_persona(tmp_path, con_token):
    raiz = _raiz(tmp_path, ("CALD", "9003", 0.6))
    mas = _pide(_cambia(EJEMPLO, realizadas=4))
    # El 60 % lo puso este paso: pasa a 80 %
    assert [x["avance"] for x in terreno.ejecutar(raiz, {"avances": {"9003": 0.6}}, pedir=mas, escribir=False)["avances"]] == [0.8]
    # Lo escribió una persona (nunca se pidió, o lo cambió después): queda
    assert terreno.ejecutar(raiz, None, pedir=mas, escribir=False)["avances"] == []
    _af(raiz, ("CALD", "9003", 0.35))
    assert terreno.ejecutar(raiz, {"avances": {"9003": 0.6}}, pedir=mas, escribir=False)["avances"] == []


def test_un_avance_ya_pedido_no_se_repite_aunque_alguien_lo_vacie(tmp_path, con_token):
    raiz = _raiz(tmp_path, ("CALD", "9003", None))
    assert terreno.ejecutar(raiz, {"avances": {"9003": 0.6}}, pedir=_pide())["avances"] == []


@pytest.mark.parametrize("fichas", [(), (("CALD", "9003", None), ("OTRA", "9003", None))])
def test_sin_ficha_o_con_dos_no_pide_nada(tmp_path, con_token, fichas):
    assert terreno.ejecutar(_raiz(tmp_path, *fichas), pedir=_pide())["avances"] == []


@pytest.mark.parametrize("etapa, realizadas", [("borrador", 3), ("cerrada", 3), ("terreno", 0)])
def test_en_pausa_cerrada_o_sin_empezar_no_alimenta(etapa, realizadas):
    d = _cambia(EJEMPLO, realizadas=realizadas)
    d["proyectos"][2]["etapa"] = etapa
    assert terreno.avances(d) == {}


# ---- El teléfono: el contacto del cliente no sale del Intercambio ----

def test_el_contacto_del_cliente_no_va_al_resumen_del_telefono(tmp_path, monkeypatch):
    raiz = _raiz(tmp_path / "i") if (tmp_path / "i").mkdir() is None else None
    intercambio.publicar(raiz, "terreno", "procesador", EJEMPLO)
    intercambio.publicar(raiz, "requerimientos", "planilla-requerimientos", {"requerimientos": [
        {"numero": 1, "estado": "Adjudicado", "titulo": "A", "rutCliente": "1-9", "contactoCliente": "Persona Secreta"}]}, validar=False)
    (raiz / "buzon" / "x.json").write_text(json.dumps({"cambios": {"contactoCliente": "Persona Secreta"}, "reemplaza": {}}), encoding="utf-8")
    planos = []
    monkeypatch.setattr(resumen_movil.candado, "cifrar_bytes", lambda b, *a, **k: planos.append(b.decode("utf-8")) or "sobre")
    resumen_movil.armar(raiz, tmp_path / "salida")
    todo = "".join(planos)
    assert "Persona Secreta" not in todo and "1-9" in todo and "publicado/terreno.json" in todo and "EJ-9003" in todo
