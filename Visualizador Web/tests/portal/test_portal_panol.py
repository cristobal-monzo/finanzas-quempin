# -*- coding: utf-8 -*-
"""Portal QUEMPIN: el Pañol (2026-12-04), espejo de solo lectura del Pañol del taller (publicado/panol.json)."""
from datetime import datetime, timedelta, timezone

import pytest  # noqa: F401

from portal_comun import *  # noqa: F401,F403


def _iso(dias):
    return (datetime.now(timezone.utc) + timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _panol():
    return {
        "url": "https://panol-quempin.panol-quempin.workers.dev/", "plazoDias": 7, "buzonPendientes": 2,
        "items": [
            {"codigo": "H-0001", "tipo": "herramienta", "nombre": "Analizador de gases", "marca": "testo", "modelo": "300 Longlife",
             "serie": "", "caracteristicas": "en maleta", "unidad": "Un.", "stock": 1, "baja": False},
            {"codigo": "H-0002", "tipo": "herramienta", "nombre": "Taladro percutor 18 V", "marca": "Bosch", "modelo": "GSB 18V-55",
             "serie": "", "caracteristicas": "", "unidad": "Un.", "stock": 1, "baja": False},
            {"codigo": "H-0003", "tipo": "herramienta", "nombre": "Esmeril angular", "marca": "Makita", "modelo": "9557HN",
             "serie": "", "caracteristicas": "", "unidad": "Un.", "stock": 1, "baja": False},
            {"codigo": "M-0001", "tipo": "material", "nombre": "Electrodo 7018", "marca": "", "modelo": "", "serie": "",
             "caracteristicas": "", "unidad": "kg", "stock": 12.5, "baja": False},
        ],
        "fuera": [
            {"codigo": "H-0001", "nombre": "Analizador de gases", "persona": "Juan Maestro", "proyecto": "908", "proyectoNombre": "En obra",
             "salida": _iso(-10), "vence": _iso(-3)},
            {"codigo": "H-0002", "nombre": "Taladro percutor 18 V", "persona": "Pedro Soto", "proyecto": "", "proyectoNombre": "",
             "salida": _iso(-1), "vence": _iso(6)},
        ],
        "movimientos": [
            {"fecha": _iso(-1), "tipo": "salida", "codigo": "H-0002", "nombre": "Taladro percutor 18 V", "cantidad": 1,
             "persona": "Pedro Soto", "proyecto": "", "nota": "plazo 7 días"},
        ],
    }


def _panol_con_datos(navegador, sitio, **kw):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC", **kw)
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/panol.json": _sobre("procesador", _panol())})
    _menu(pagina, "Pañol")
    pagina.wait_for_function("() => document.querySelectorAll('#pnCuerpo .pn-fila').length >= 2")
    return pagina, errores


def test_el_panol_muestra_lo_que_esta_fuera_por_proyecto_y_lo_atrasado(navegador, sitio):
    pagina, errores = _panol_con_datos(navegador, sitio)
    kpis = pagina.evaluate("() => [...document.querySelectorAll('.pn-kpi')].map((k) => k.innerText.replace(/\\s+/g, ' '))")
    assert kpis == ["2 Fuera del pañol", "1 Atrasadas", "4 En el inventario"]
    grupos = pagina.evaluate("() => [...document.querySelectorAll('.pn-grupo h3')].map((h) => h.firstChild.textContent)")
    assert grupos == ["N° 908 · En obra", "Uso en taller"]
    atrasada = pagina.locator(".pn-atrasada").inner_text()
    assert "Analizador de gases" in atrasada and "Juan Maestro" in atrasada and "Atrasada" in atrasada
    assert "2 casos del buzón" in pagina.locator(".pn-buzon").inner_text()
    assert pagina.locator("#pnAbrir").get_attribute("href") == "https://panol-quempin.panol-quempin.workers.dev/"
    # «Atrasadas» filtra
    pagina.locator(".pn-kpi[data-filtro='atrasadas']").click()
    pagina.wait_for_function("() => document.querySelectorAll('#pnCuerpo .pn-sec:not(.pn-movs) .pn-fila').length === 1")
    assert not errores
    pagina.context.close()


def test_el_inventario_busca_y_dice_donde_esta_cada_cosa(navegador, sitio):
    pagina, errores = _panol_con_datos(navegador, sitio)
    pagina.locator(".pn-kpi[data-filtro='inventario']").click()
    pagina.locator("#pnBuscar").wait_for()
    filas = lambda: pagina.evaluate("() => [...document.querySelectorAll('.pn-sec:not(.pn-movs) .pn-fila')].map((f) => f.innerText.replace(/\\s+/g, ' '))")  # noqa: E731
    todo = filas()
    assert len(todo) == 4
    assert any("Esmeril angular" in f and "En el pañol" in f for f in todo)
    assert any("Analizador de gases" in f and "Fuera · Juan Maestro · N° 908" in f for f in todo)
    assert any("Electrodo 7018" in f and "Stock 12,5 kg" in f for f in todo)
    pagina.locator("#pnBuscar").fill("makita")
    pagina.wait_for_function("() => document.querySelectorAll('.pn-sec:not(.pn-movs) .pn-fila').length === 1")
    pagina.locator("#pnBuscar").fill("")
    pagina.locator(".pn-tipo[data-tipo='material']").click()
    pagina.wait_for_function("() => document.querySelectorAll('.pn-sec:not(.pn-movs) .pn-fila').length === 1")
    assert "Electrodo" in filas()[0]
    assert not errores
    pagina.context.close()


def test_sin_panol_publicado_lo_dice_y_ofrece_abrirlo(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    _menu(pagina, "Pañol")
    pagina.wait_for_function("() => /Todavía no hay datos del Pañol/.test(document.getElementById('pnCuerpo').innerText)")
    assert pagina.locator("#pnAbrir").is_visible()
    assert not errores
    pagina.context.close()


def test_el_panol_cabe_en_el_telefono_sin_desplazarse_de_lado(navegador, sitio):
    pagina, errores = _panol_con_datos(navegador, sitio, ancho=390, alto=844)
    ancho = pagina.evaluate("() => { const v = document.getElementById('vistaPanol'); return [v.scrollWidth, v.clientWidth]; }")
    assert ancho[0] <= ancho[1]
    assert not errores
    pagina.context.close()
