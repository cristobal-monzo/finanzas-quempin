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
             "serie": "", "caracteristicas": "en maleta\nN° artículo 0564 3004", "unidad": "Un.", "stock": 1, "baja": False,
             "creado": _iso(-30), "fotos": ["H-0001-1-aaaaaaaaaa.jpg", "H-0001-2-bbbbbbbbbb.jpg"]},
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


# Dos JPEG pequeños dibujados en el navegador, en publicado/panol-fotos/ (como los deja el procesador)
JS_FOTOS = """async (nombres) => {
    const raiz = await navigator.storage.getDirectory();
    const bib = await raiz.getDirectoryHandle('Formulación de proyectos - Documentos', { create: true });
    const inter = await (await bib.getDirectoryHandle('.HERRAMIENTAS FORMULACIÓN', { create: true })).getDirectoryHandle('Intercambio', { create: true });
    const dir = await (await inter.getDirectoryHandle('publicado', { create: true })).getDirectoryHandle('panol-fotos', { create: true });
    for (const [k, n] of nombres.entries()) {
        const c = document.createElement('canvas'); c.width = 80; c.height = 60;
        const g = c.getContext('2d'); g.fillStyle = k ? '#2266aa' : '#ee8800'; g.fillRect(0, 0, 80, 60);
        const blob = await new Promise((ok) => c.toBlob(ok, 'image/jpeg'));
        const w = await (await dir.getFileHandle(n, { create: true })).createWritable();
        await w.write(blob); await w.close();
    }
}"""


def test_el_panol_muestra_lo_que_esta_fuera_por_proyecto_y_lo_atrasado(navegador, sitio):
    pagina, errores = _panol_con_datos(navegador, sitio)
    kpis = pagina.evaluate("() => [...document.querySelectorAll('.pn-kpi')].map((k) => k.innerText.replace(/\\s+/g, ' '))")
    assert kpis == ["2 Fuera del pañol", "1 Atrasadas", "4 En el inventario"]
    grupos = pagina.evaluate("() => [...document.querySelectorAll('.pn-grupo h3')].map((h) => [...h.childNodes].filter((n) => !(n.classList && n.classList.contains('pn-cuenta'))).map((n) => n.textContent).join(''))")
    assert grupos == ["908 DEMO · En obra", "Uso en taller"]
    atrasada = pagina.locator(".pn-atrasada").inner_text()
    assert "Analizador de gases" in atrasada and "La sacó Juan Maestro" in atrasada and "Atrasada" in atrasada
    assert "2 casos del buzón" in pagina.locator(".pn-buzon").inner_text()
    assert pagina.locator(".pn-buzon .info-i").count() == 1        # cómo se registra, en su ⓘ (sin párrafos que expliquen)
    assert pagina.locator("#pnAbrir").get_attribute("href") == "https://panol-quempin.panol-quempin.workers.dev/"
    # «Atrasadas» filtra
    pagina.locator(".pn-kpi[data-filtro='atrasadas']").click()
    pagina.wait_for_function("() => document.querySelectorAll('#pnCuerpo .pn-sec:not(.pn-movs) .pn-fila').length === 1")
    assert not errores
    pagina.context.close()


def test_el_proyecto_lleva_el_apodo_y_el_tag_aunque_el_panol_no_mande_nombre(navegador, sitio):
    """2026-12-09, pedido del usuario: nombre del proyecto, su TAG y quién la sacó. El Pañol solo guarda el N°."""
    import copy
    af = copy.deepcopy(_intercambio_de_prueba()["publicado/analisis-financiero.json"])
    next(p for p in af["datos"]["proyectos"] if p["tag"] == "DEMO")["apodo"] = "Caldera demo"
    panol = _panol()
    panol["fuera"][0]["proyectoNombre"] = ""
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/panol.json": _sobre("procesador", panol),
                                              "publicado/analisis-financiero.json": af})
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    _menu(pagina, "Pañol")
    pagina.wait_for_function("() => document.querySelectorAll('#pnCuerpo .pn-grupo h3').length === 2")
    grupos = pagina.evaluate("() => [...document.querySelectorAll('.pn-grupo h3')].map((h) => [...h.childNodes].filter((n) => !(n.classList && n.classList.contains('pn-cuenta'))).map((n) => n.textContent).join(''))")
    assert grupos == ["908 DEMO · Caldera demo", "Uso en taller"]
    assert "La sacó Juan Maestro" in pagina.locator(".pn-grupo").first.inner_text()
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
    assert any("Analizador de gases" in f and "Fuera · Juan Maestro · N° 908 · DEMO" in f for f in todo)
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


@pytest.mark.skipif(NUBE, reason="las fotos no están en la nube: se bajan de SharePoint (sin SharePoint en las pruebas)")
def test_cada_item_muestra_su_foto_y_abre_su_desglose(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    pagina.evaluate(JS_FOTOS, ["H-0001-1-aaaaaaaaaa.jpg", "H-0001-2-bbbbbbbbbb.jpg"])
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/panol.json": _sobre("procesador", _panol())})
    _menu(pagina, "Pañol")
    pagina.wait_for_function("() => document.querySelectorAll('#pnCuerpo .pn-fila').length >= 2")
    pagina.locator(".pn-kpi[data-filtro='inventario']").click()
    # La miniatura: la primera foto, ya cargada; sin foto, el icono
    pagina.wait_for_function("() => { const i = document.querySelector('.pn-abre[data-codigo=\"H-0001\"] .pn-mini img'); return i && i.complete && i.naturalWidth === 80; }")
    assert pagina.locator(".pn-abre[data-codigo='H-0003'] .pn-mini svg").count() == 1
    # Un clic abre el desglose: fotos, dónde está, la ficha completa y el enlace al Pañol
    pagina.locator(".pn-abre[data-codigo='H-0001']").click()
    dlg = pagina.locator("#dlgPanol")
    dlg.wait_for(state="visible")
    assert pagina.locator("#dlgPnTit").inner_text() == "Analizador de gases"
    pagina.wait_for_function("() => { const i = document.querySelector('#dlgPanol .pn-grande img'); return i && i.complete && i.naturalWidth === 80; }")
    assert pagina.locator("#dlgPanol .pn-tira").count() == 2
    estado = pagina.locator("#dlgPanol .pn-det-estado").inner_text()
    assert "La tiene Juan Maestro, en el N° 908 · DEMO · En obra" in estado and "atrasada" in estado
    ficha = pagina.evaluate("() => [...document.querySelectorAll('#dlgPanol .pn-ficha dt')].map((d) => d.textContent + ': ' + d.nextElementSibling.textContent)")
    assert ficha == ["Marca: testo", "Modelo: 300 Longlife", "Características: en maleta\nN° artículo 0564 3004"]
    assert pagina.locator("#dlgPnAbrir").get_attribute("href") == "https://panol-quempin.panol-quempin.workers.dev/#H-0001"
    assert "desde el" in pagina.locator("#dlgPanol .pn-det-sub").inner_text()
    # Su QR (2026-12-09): el de la etiqueta del Pañol, solo el código → versión 1 (21 módulos) + 4 de margen por lado,
    # 29 de lado
    qr = pagina.evaluate("() => { const s = document.querySelector('#dlgPanol .pn-qr svg'); return s && [s.getAttribute('viewBox'), s.getAttribute('aria-label'), document.querySelector('#dlgPanol .pn-qr figcaption').textContent, s.getBoundingClientRect().width]; }")
    assert qr[:3] == ["0 0 29 29", "QR de H-0001", "H-0001"] and qr[3] >= 150
    # La segunda foto
    pagina.locator("#dlgPanol .pn-tira").nth(1).click()
    pagina.wait_for_function("() => document.querySelectorAll('#dlgPanol .pn-tira')[1].getAttribute('aria-pressed') === 'true' && /2 de 2/.test(document.querySelector('#dlgPanol .pn-grande img').alt)")
    pagina.keyboard.press("Escape")
    dlg.wait_for(state="hidden")
    # Con el teclado (revisión 2026-12-17): Esc cierra y el foco vuelve a la fila que lo abrió; Enter lo abre de nuevo
    assert pagina.evaluate("() => document.activeElement.dataset.codigo") == "H-0001"
    pagina.keyboard.press("Enter")
    dlg.wait_for(state="visible")
    pagina.keyboard.press("Escape")
    dlg.wait_for(state="hidden")
    # Sin foto y con historial: el taladro, desde la lista de lo que está fuera
    pagina.locator(".pn-kpi[data-filtro='fuera']").click()
    pagina.locator(".pn-abre[data-codigo='H-0002']").click()
    dlg.wait_for(state="visible")
    assert pagina.locator("#dlgPanol .pn-sin-foto").inner_text() == "Sin foto en el Pañol."
    hist = pagina.locator("#dlgPanol .pn-hist li").all_inner_texts()
    assert len(hist) == 1 and "Salida" in hist[0] and "Pedro Soto" in hist[0]
    assert not errores
    pagina.context.close()


def test_el_desglose_cabe_en_el_telefono(navegador, sitio):
    pagina, errores = _panol_con_datos(navegador, sitio, ancho=390, alto=844)
    pagina.locator(".pn-kpi[data-filtro='inventario']").click()
    pagina.locator(".pn-abre[data-codigo='M-0001']").click()
    pagina.locator("#dlgPanol").wait_for(state="visible")
    ancho = pagina.evaluate("() => { const f = document.querySelector('#dlgPanol .dlg'); return [f.scrollWidth, f.clientWidth]; }")
    assert ancho[0] <= ancho[1]
    assert "Quedan 12,5 kg en el pañol." in pagina.locator("#dlgPanol .pn-det-estado").inner_text()
    assert not errores
    pagina.context.close()

def test_el_qr_se_imprime_en_los_tres_tamanos_del_panol(navegador, sitio):
    """2026-12-09: «Imprimir» en la ventana del ítem, con los tamaños de las etiquetas del Pañol (2,5 / 8 / 18 cm)."""
    pagina, errores = _panol_con_datos(navegador, sitio)
    pagina.evaluate("() => { window.__impreso = 0; window.print = () => { window.__impreso++; }; }")
    pagina.locator(".pn-kpi[data-filtro='inventario']").click()
    pagina.locator(".pn-abre[data-codigo='H-0001']").click()
    pagina.locator("#dlgPanol").wait_for(state="visible")
    assert pagina.locator("#pnQrTamano").input_value() == "mediana"
    assert pagina.locator("#pnQrTamano option").all_inner_texts() == [
        "Chica · 2,5 cm · hasta ~40 cm", "Mediana · 8 cm · hasta ~1,2 m", "Grande · 18 cm · hasta ~3 m"]
    medidas = {}
    for tam in ("chica", "mediana", "grande"):
        pagina.locator("#pnQrTamano").select_option(tam)
        pagina.locator(".pn-qr-imprimir").click()
        assert pagina.evaluate("() => document.body.classList.contains('pn-imprimiendo')")
        assert pagina.evaluate("() => document.title") == "Etiqueta H-0001"
        texto_etq = pagina.locator("#pnHoja .pn-etq").inner_text()
        assert "H-0001" in texto_etq and "Analizador de gases" in texto_etq and "testo 300 Longlife" in texto_etq
        # En papel: el QR sin margen propio (21 módulos) y del tamaño pedido
        assert pagina.evaluate("() => document.querySelector('#pnHoja svg').getAttribute('viewBox')") == "0 0 21 21"
        pagina.emulate_media(media="print")
        medidas[tam] = pagina.evaluate("() => Math.round(document.querySelector('#pnHoja svg').getBoundingClientRect().width * 25.4 / 96)")
        assert pagina.evaluate("() => getComputedStyle(document.querySelector('#dlgPanol')).display") == "none"
        pagina.emulate_media(media="screen")
        pagina.evaluate("() => window.dispatchEvent(new Event('afterprint'))")
        assert not pagina.evaluate("() => document.body.classList.contains('pn-imprimiendo')")
        assert pagina.locator("#pnHoja *").count() == 0
    assert medidas == {"chica": 25, "mediana": 80, "grande": 180}
    assert pagina.evaluate("() => window.__impreso") == 3
    # El último tamaño queda elegido para la próxima vez
    pagina.keyboard.press("Escape")
    pagina.locator(".pn-abre[data-codigo='H-0002']").click()
    assert pagina.locator("#pnQrTamano").input_value() == "grande"
    assert not errores
    pagina.context.close()



def test_el_qr_es_la_misma_copia_que_usa_el_panol():
    """qrcode.min.js es copia textual del Pañol: así el Portal dibuja el mismo QR que la etiqueta pegada en la caja."""
    panol = RAIZ.parent / "Pañol QUEMPIN" / "public" / "vendor" / "qrcode.min.js"
    if not panol.exists():
        pytest.skip("el Pañol no está junto a Finanzas (CI)")
    copia = (PORTAL.parents[1] / "qrcode.min.js").read_text(encoding="utf-8")
    assert copia.split("*/\n", 1)[1] == panol.read_text(encoding="utf-8")
