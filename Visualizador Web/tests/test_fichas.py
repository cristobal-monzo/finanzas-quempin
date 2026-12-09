# -*- coding: utf-8 -*-
"""El N° del proyecto como ficha (pedido del usuario, 2026-12-09, maqueta A de 6).

El N° de la Planilla no es parte del nombre: «289 - Piping hidrógeno» se ve como una ficha «289» antes de
«Piping hidrógeno». En los tableros lo hace `fichas.js` (una sola copia, incrustada por candado.incrustar junto a
numeros.js; solo actúa con <html data-fichas>). El Portal la enlaza (../fichas.js) y además dibuja sus fichas él
mismo (fichaN/ponerConFicha de js/base.js).
"""
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "Visualizador Web"))
import candado  # noqa: E402
import publicar  # noqa: E402

FICHAS = RAIZ / "Visualizador Web" / "fichas.js"
CON_FICHAS = ["Centro de Costos", "Peru/Centro de Costos", "Sistema Analisis Financiero", "Flujo de Caja"]


def test_cada_tablero_la_lleva_incrustada():
    html = candado.incrustar(f"<script>{candado.MARCADOR_JS}</script>"
                             '<script id="x" type="text/plain">__XX__</script>', "__XX__", "{}", "clave")
    assert "__quempinFichas" in html


@pytest.mark.parametrize("modulo", CON_FICHAS)
def test_los_tableros_con_proyectos_la_piden(modulo):
    html = (RAIZ / modulo / "Visualizador Web" / "template.html").read_text(encoding="utf-8")
    assert re.search(r"<html[^>]*\bdata-fichas\b", html), modulo


def test_el_portal_la_enlaza_y_se_publica():
    html = (RAIZ / "Visualizador Web" / "portal" / "index.html").read_text(encoding="utf-8")
    assert '<script src="../fichas.js"></script>' in html and re.search(r"<html[^>]*\bdata-fichas\b", html)
    assert "fichas.js" in publicar.ARCHIVOS_COMUNES


PAGINA = """<!DOCTYPE html><html lang="es" data-fichas><head><meta charset="utf-8"></head><body>
<table><tbody><tr><td id="celda">289 - Piping hidrógeno</td><td id="monto">10 - 20</td></tr></tbody></table>
<select id="menu"><option>Todos</option><option>31 - Hornos Crematorios Concepción</option></select>
<input id="campo" value="289 - Piping hidrógeno">
<p id="frase">El 289 - Piping hidrógeno va bien</p>
<div id="nada" data-sin-ficha>270 - Caldera Valdivia</div>
<div id="tarde"></div>
<script>__JS__</script></body></html>"""


@pytest.fixture(scope="module")
def pagina():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            nav = p.chromium.launch()
        except Exception as error:   # sin Chromium instalado (py -3.14 -m playwright install chromium)
            pytest.skip(f"sin Chromium: {error}")
        pag = nav.new_page()
        pag.set_content(PAGINA.replace("__JS__", FICHAS.read_text(encoding="utf-8")))
        yield pag
        nav.close()


def test_navegador_un_nombre_de_proyecto_queda_con_su_ficha(pagina):
    celda = pagina.locator("#celda")
    assert celda.locator(".n-ficha").inner_text() == "289"
    assert celda.text_content() == "289 Piping hidrógeno"
    assert celda.locator(".n-ficha").get_attribute("title") == "N° 289"


def test_navegador_en_un_menu_el_valor_no_cambia(pagina):
    op = pagina.locator("#menu option").nth(1)
    assert op.locator(".n-ficha").count() == 1
    pagina.select_option("#menu", "31 - Hornos Crematorios Concepción")
    assert pagina.eval_on_selector("#menu", "s => s.value") == "31 - Hornos Crematorios Concepción"


@pytest.mark.parametrize("id_", ["monto", "campo", "frase", "nada"])
def test_navegador_no_toca_lo_que_no_es_un_nombre_de_proyecto(pagina, id_):
    assert pagina.locator(f"#{id_} .n-ficha").count() == 0
    assert pagina.locator("#campo").input_value() == "289 - Piping hidrógeno"


def test_navegador_lo_dibujado_despues_tambien(pagina):
    pagina.evaluate("document.getElementById('tarde').textContent = '175 - Caldera Cesfam Chillán'")
    pagina.wait_for_function("document.querySelector('#tarde .n-ficha') !== null")
    assert pagina.locator("#tarde .n-ficha").inner_text() == "175"


def test_navegador_sin_data_fichas_no_hace_nada(pagina):
    otra = pagina.context.browser.new_page()
    otra.set_content(PAGINA.replace(" data-fichas", "").replace("__JS__", FICHAS.read_text(encoding="utf-8")))
    assert otra.locator(".n-ficha").count() == 0
    otra.close()
