# -*- coding: utf-8 -*-
"""El año elegido en la cabecera del Portal filtra cada herramienta (pedido del usuario, 2026-12-30).

`filtro-anio.js`: una sola copia, incrustada en los tableros por candado.incrustar, enlazada por el Portal y copiada en
el Formulador. Solo filtra dentro del Portal (una ventana con #btnAnio); un tablero abierto aparte muestra todo."""
import functools
import http.server
import json
import re
import threading
from pathlib import Path

import pytest

import sys
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "Visualizador Web"))
import candado  # noqa: E402
import publicar  # noqa: E402

FILTRO = RAIZ / "Visualizador Web" / "filtro-anio.js"
FORMULADOR = candado.RUTA_INDEX_FORMULADOR.parent
CON_ANIO = ["Centro de Costos", "Peru/Centro de Costos", "Sistema Analisis Financiero", "Flujo de Caja"]


def test_cada_tablero_la_lleva_y_el_portal_la_enlaza():
    html = candado.incrustar(f"<script>{candado.MARCADOR_JS}</script>"
                             '<script id="x" type="text/plain">__XX__</script>', "__XX__", "{}", "clave")
    assert "QuempinAnio" in html and "</script" not in FILTRO.read_text(encoding="utf-8")
    portal = (RAIZ / "Visualizador Web" / "portal" / "index.html").read_text(encoding="utf-8")
    assert '<script src="../filtro-anio.js"></script>' in portal
    assert "filtro-anio.js" in publicar.ARCHIVOS_COMUNES


@pytest.mark.parametrize("modulo", CON_ANIO)
def test_los_tableros_con_fechas_filtran_por_anio(modulo):
    html = (RAIZ / modulo / "Visualizador Web" / "template.html").read_text(encoding="utf-8")
    assert "QuempinAnio.filtrar(" in html and "QuempinAnio.nota(" in html


def test_el_cotizador_muestra_siempre_todos_los_anios():
    """Pedido del usuario (2026-12-30). El aviso vacío evita que el Portal lo recargue y se pierda el carrito."""
    html = (RAIZ / "Cotizador Historico" / "Visualizador Web" / "template.html").read_text(encoding="utf-8")
    assert re.findall(r"QuempinAnio\.\w+\(.*", html) == ["QuempinAnio.alCambiar(function () {});"]


def test_la_copia_del_formulador_es_identica():
    """Si cambias filtro-anio.js, cópialo tal cual a js/filtro-anio.js del Formulador (otro repositorio)."""
    copia = FORMULADOR / "js" / "filtro-anio.js"
    if not copia.exists():
        pytest.skip("el Formulador de esta máquina aún no tiene js/filtro-anio.js")
    assert copia.read_text(encoding="utf-8") == FILTRO.read_text(encoding="utf-8")


# ── En el navegador: un Portal de mentira con el Centro de Costos real (su plantilla) dentro ─────────────────────────
def _doc(ref, fecha, total):
    return {"ref": ref, "proyecto": ref.split("-")[0], "tipo_proyecto": "Obra", "fecha": fecha, "fecha_modificacion": fecha,
            "n_documento": "1", "tipo_documento": "Factura", "proveedor_tag": "Prov", "proveedor_razon_social": "Prov SpA",
            "categoria": "Materiales", "resumen_items": "Codo", "total_sin_iva": total, "iva": 0, "total_con_iva": total,
            "estado": "Pagado", "pendiente_revision": False, "archivo_origen": "", "enlace_archivo": "", "items": []}


DATOS_CC = {"generado": "2026-12-30 10:00", "ultima_actualizacion": "2026-12-30 10:00:00", "kpis": {}, "etiquetas_proyecto": {},
            "documentos": [_doc("AAA-001", "2025-03-01", 100), _doc("BBB-001", "2026-03-01", 2000), _doc("BBB-002", "2026-04-01", 3000)]}
PORTAL = """<!DOCTYPE html><meta charset="utf-8"><button id="btnAnio"></button><iframe id="m" width="1200" height="800"></iframe><script>
let elegidos = [2026];
function anVista() { return elegidos; }
function anElegir(a) { elegidos = a; document.getElementById('m').contentWindow.QuempinAnio.cambiar(a); }
document.getElementById('m').src = 'cc.html' + location.hash;
</script>"""


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def sitio(tmp_path_factory):
    raiz = tmp_path_factory.mktemp("anio")
    plantilla = (RAIZ / "Centro de Costos" / "Visualizador Web" / "template.html").read_text(encoding="utf-8")
    (raiz / "cc.html").write_text(candado.incrustar(plantilla, "__CC_DATA_B64__", json.dumps(DATOS_CC), "clave"), encoding="utf-8")
    (raiz / "portal.html").write_text(PORTAL, encoding="utf-8")
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Silencioso, directory=str(raiz)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


@pytest.fixture(scope="module")
def navegador():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            nav = p.chromium.launch()
        except Exception as error:   # sin Chromium instalado (py -3.14 -m playwright install chromium)
            pytest.skip(f"sin Chromium: {error}")
        yield nav
        nav.close()


def _entrar(marco):
    marco.locator("#pwInput").fill("clave")
    marco.locator("#pwInput").press("Enter")
    marco.locator("#pwGate").wait_for(state="hidden", timeout=20000)


def test_dentro_del_portal_solo_se_ve_el_anio_elegido(navegador, sitio):
    pagina = navegador.new_page()
    errores = []
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    pagina.goto(sitio + "/portal.html")
    marco = pagina.frame_locator("#m")
    _entrar(marco)
    assert marco.locator("#resultCount").inner_text() == "2 documentos · sin filtros"
    assert marco.locator("#fProyecto option").all_inner_texts()[1:] == ["BBB"]
    nota = marco.locator("#quempinAnioNota")
    assert nota.inner_text().startswith("1 documento de 2025 no se ve por el año elegido.")
    # Al cambiar el año el tablero se vuelve a cargar, sin pedir otra vez la contraseña
    pagina.evaluate("anElegir([2025])")
    marco.locator("#resultCount", has_text="1 documentos").wait_for()
    assert marco.locator("#fProyecto option").all_inner_texts()[1:] == ["AAA"]
    # «Ver también 2026» cambia el año en el Portal
    marco.locator("#quempinAnioNota button").click()
    marco.locator("#resultCount", has_text="3 documentos").wait_for()
    assert pagina.evaluate("elegidos") == [2025, 2026] and marco.locator("#quempinAnioNota").count() == 0
    assert not errores
    pagina.context.close()


def test_un_enlace_a_un_proyecto_de_otro_anio_lo_dice(navegador, sitio):
    pagina = navegador.new_page()
    pagina.goto(sitio + "/portal.html#tag=AAA")
    marco = pagina.frame_locator("#m")
    _entrar(marco)
    assert "0 de 2" in marco.locator("#resultCount").inner_text()
    marco.locator("#quempinAnioNota button").click()
    marco.locator("#resultCount", has_text="1 de 3").wait_for()
    pagina.context.close()


def test_abierto_aparte_muestra_todos_los_anios(navegador, sitio):
    pagina = navegador.new_page()
    pagina.goto(sitio + "/cc.html")
    _entrar(pagina)
    assert pagina.locator("#resultCount").inner_text() == "3 documentos · sin filtros"
    assert pagina.locator("#quempinAnioNota").count() == 0
    pagina.context.close()
