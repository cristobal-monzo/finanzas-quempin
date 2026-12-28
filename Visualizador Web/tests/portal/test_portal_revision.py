# -*- coding: utf-8 -*-
"""Portal QUEMPIN: «Revisar documentos» (2026-12-17). Las celdas rojas del Centro de Costos (publicado/cc-revision.json)
con la imagen de cada documento, el zoom y el valor a mano, que viaja al buzón como correccion-cc."""
import json

import pytest  # noqa: F401

from portal_comun import *  # noqa: F401,F403


def _revision():
    return {"pendientes": [
        {"id": "900-001-5", "nRef": "900-001", "proyecto": "Obra de ejemplo", "campo": "n-documento", "nombreCampo": "N° Documento",
         "valor": "S/N (peaje 01-12-2026)", "tipoDocumento": "Boleta", "proveedor": "Autopista de ejemplo", "fecha": "01-12-2026",
         "archivo": "900-001_Peaje_01-12-2026.pdf", "neto": 3000, "iva": 0, "total": 3000,
         "imagenes": ["900-001-1.jpg", "900-001-2.jpg"], "firmaArchivo": "1-1"},
        {"id": "900-002-12", "nRef": "900-002", "proyecto": "Obra de ejemplo", "campo": "iva", "nombreCampo": "IVA 19% (CLP)",
         "valor": "10830", "tipoDocumento": "Factura", "proveedor": "Rent a car SpA", "fecha": "02-12-2026",
         "archivo": "900-002_Rent_02-12-2026.pdf", "neto": 66209, "iva": 10830, "total": 77039, "ivaEsperado": 12580,
         "imagenes": ["900-002-1.jpg"], "firmaArchivo": "2-2"},
        {"id": "900-003-5", "nRef": "900-003", "proyecto": "Obra de ejemplo", "campo": "n-documento", "nombreCampo": "N° Documento",
         "valor": "S/N (Enex)", "tipoDocumento": "Factura", "proveedor": "Enex", "fecha": "03-12-2026",
         "archivo": "900-003_Enex_03-12-2026.pdf", "imagenes": ["900-003-1.jpg"], "firmaArchivo": "3-3"},
    ]}


# JPEG dibujados en el navegador, en publicado/cc-revision/ (como los deja revision_portal.py)
JS_IMAGENES = """async (nombres) => {
    const raiz = await navigator.storage.getDirectory();
    const bib = await raiz.getDirectoryHandle('Formulación de proyectos - Documentos', { create: true });
    const inter = await (await bib.getDirectoryHandle('.HERRAMIENTAS FORMULACIÓN', { create: true })).getDirectoryHandle('Intercambio', { create: true });
    const dir = await (await inter.getDirectoryHandle('publicado', { create: true })).getDirectoryHandle('cc-revision', { create: true });
    for (const n of nombres) {
        const c = document.createElement('canvas'); c.width = 600; c.height = 800;
        const g = c.getContext('2d'); g.fillStyle = '#ffffff'; g.fillRect(0, 0, 600, 800); g.fillStyle = '#000'; g.fillText(n, 40, 60);
        const blob = await new Promise((ok) => c.toBlob(ok, 'image/jpeg'));
        const w = await (await dir.getFileHandle(n, { create: true })).createWritable();
        await w.write(blob); await w.close();
    }
}"""

JS_CORRECCIONES = """async () => {
    const raiz = await navigator.storage.getDirectory();
    const bib = await raiz.getDirectoryHandle('Formulación de proyectos - Documentos');
    const buzon = await (await (await bib.getDirectoryHandle('.HERRAMIENTAS FORMULACIÓN')).getDirectoryHandle('Intercambio')).getDirectoryHandle('buzon');
    const salida = [];
    for await (const [n, h] of buzon.entries()) {
        if (h.kind === 'file' && n.includes('_portal_correccion-cc_')) salida.push(JSON.parse(await (await h.getFile()).text()));
    }
    return salida.sort((a, b) => a.nRef.localeCompare(b.nRef));      // enviados en el mismo segundo: el orden por hora no sirve
}"""


def _revisar(navegador, sitio, **kw):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="NB", **kw)
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/cc-revision.json": _sobre("centro-costos", _revision())})
    pagina.evaluate(JS_IMAGENES, ["900-001-1.jpg", "900-001-2.jpg", "900-002-1.jpg", "900-003-1.jpg"])
    pagina.evaluate("() => abrir('revision-cc')")
    pagina.wait_for_function("() => document.querySelectorAll('#rvCuerpo .rv-doc').length === 3")
    if NUBE:    # las imágenes no están en la nube (vienen de SharePoint con la cuenta): queda el aviso
        pagina.wait_for_function("() => (document.querySelector('#rvMarco .rv-sin-img')?.textContent || '').trim().length > 0")
    else:
        pagina.wait_for_function("() => { const i = document.querySelector('#rvImg'); return i && !i.hidden && i.naturalWidth > 0; }")
    return pagina, errores


@pytest.mark.skipif(NUBE, reason="las imágenes no están en la nube: se bajan de SharePoint (sin SharePoint en las pruebas)")
def test_la_lista_dice_que_revisar_y_la_imagen_se_acerca(navegador, sitio):
    pagina, errores = _revisar(navegador, sitio)
    docs = pagina.evaluate("() => [...document.querySelectorAll('.rv-doc')].map((d) => d.innerText.replace(/\\s+/g, ' '))")
    assert docs[0].startswith("900-001 N° de documento") and "Autopista de ejemplo" in docs[0]
    assert docs[1].startswith("900-002 IVA no cuadra")
    datos = pagina.locator(".rv-datos").inner_text()
    assert "Autopista de ejemplo" in datos and "$3.000" in datos
    assert "S/N (peaje 01-12-2026)" in pagina.locator(".rv-actual").inner_text()
    # Zoom con el botón y con la rueda; «Ajustar» vuelve
    antes = pagina.locator("#rvPct").inner_text()
    pagina.locator(".rv-btn[data-accion='mas']").click()
    assert pagina.locator("#rvPct").inner_text() != antes
    caja = pagina.locator("#rvMarco").bounding_box()
    pagina.mouse.move(caja["x"] + 50, caja["y"] + 50)
    pagina.mouse.wheel(0, -300)
    pagina.locator(".rv-btn[data-accion='ajustar']").click()
    assert pagina.locator("#rvPct").inner_text() == antes
    # Dos páginas: la segunda se ve al elegirla
    pagina.locator(".rv-btn[data-accion='pagina'][data-pagina='1']").click()
    pagina.wait_for_function("() => document.querySelector(\".rv-btn[data-pagina='1']\").getAttribute('aria-pressed') === 'true'")
    assert not errores
    pagina.context.close()


def test_guardar_deja_la_correccion_en_el_buzon_y_pasa_al_siguiente(navegador, sitio):
    pagina, errores = _revisar(navegador, sitio)
    pagina.locator("#rvValor").fill("4711")
    pagina.locator("#rvNota").fill("folio abajo a la derecha")
    pagina.locator("#rvGuardar").click()
    pagina.wait_for_function("() => document.querySelector('.rv-doc.activo').dataset.id === '900-002-12'")
    msgs = pagina.evaluate(JS_CORRECCIONES)
    assert len(msgs) == 1
    m = msgs[0]
    assert m["tipo"] == "correccion-cc" and m["destino"] == "centro-costos" and m["origen"]["usuario"] == "NB"
    assert (m["nRef"], m["campo"], m["valor"], m["valorAnterior"], m["nota"]) == (
        "900-001", "n-documento", "4711", "S/N (peaje 01-12-2026)", "folio abajo a la derecha")
    assert "Enviado" in pagina.locator(".rv-doc[data-id='900-001-5']").inner_text()
    # El IVA: «Está bien así» confirma el registrado
    assert "$12.580" in pagina.locator(".rv-datos").inner_text()
    pagina.locator("#rvBien").click()
    pagina.wait_for_function("() => document.querySelector('.rv-doc.activo').dataset.id === '900-003-5'")
    m = pagina.evaluate(JS_CORRECCIONES)[1]
    assert (m["nRef"], m["campo"], m["valor"]) == ("900-002", "iva", "10830")
    # Sin número: «N/A» lo pone el Centro de Costos
    pagina.locator("#rvSinNumero").check()
    assert pagina.locator("#rvValor").is_disabled()
    pagina.locator("#rvGuardar").click()
    pagina.wait_for_function("() => document.querySelectorAll('.rv-doc.enviado').length === 3")
    m = pagina.evaluate(JS_CORRECCIONES)[2]
    assert m["nRef"] == "900-003" and m["sinNumero"] is True and "valor" not in m
    assert not errores
    pagina.context.close()


def test_los_mensajes_cumplen_su_esquema(navegador, sitio):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Sistema Intercambio"))
    import esquemas
    pagina, errores = _revisar(navegador, sitio)
    pagina.locator("#rvValor").fill("4711")
    pagina.locator("#rvGuardar").click()
    pagina.wait_for_function("() => document.querySelectorAll('.rv-doc.enviado').length === 1")
    m = pagina.evaluate(JS_CORRECCIONES)[0]
    assert esquemas.validar_mensaje(m) == [], json.dumps(m)
    assert not errores
    pagina.context.close()


def test_sin_numero_ni_marca_no_envia(navegador, sitio):
    pagina, errores = _revisar(navegador, sitio)
    pagina.locator("#rvGuardar").click()
    pagina.wait_for_function("() => document.body.innerText.includes('Escribe el N° del documento')")
    assert pagina.evaluate(JS_CORRECCIONES) == []
    assert not errores
    pagina.context.close()


def test_el_enlace_del_tablero_abre_la_vista_dentro_del_portal(navegador, sitio):
    pagina, errores = _revisar(navegador, sitio)
    destino = pagina.evaluate("() => destinoDeEnlace(new URL('#/revision-cc', location.href).href, window, { familia: 'cc' })")
    assert destino == {"id": "revision-cc"}
    otro = pagina.evaluate("() => destinoDeEnlace(new URL('#/', location.href).href, window, { familia: 'cc' })")
    assert otro == {"id": "inicio"}
    assert not errores
    pagina.context.close()


def test_un_n_mas_largo_que_el_esquema_no_se_envia(navegador, sitio):
    # 2026-12-18: el esquema correccion-cc admite 60 caracteres en 'valor'. Antes el Portal enviaba uno más largo, lo
    # marcaba «Enviado» y el procesador lo rechazaba como mensaje inválido sin que nadie se enterara.
    pagina, errores = _revisar(navegador, sitio)
    assert pagina.locator("#rvValor").get_attribute("maxlength") == "60"
    pagina.evaluate("() => { document.querySelector('#rvValor').value = '1'.repeat(80); }")      # pegado sin el límite
    pagina.locator("#rvGuardar").click()
    pagina.wait_for_function("() => document.body.innerText.includes('más de 60 caracteres')")
    assert pagina.evaluate(JS_CORRECCIONES) == []
    assert pagina.locator(".rv-doc.enviado").count() == 0
    # El IVA no lleva ese límite en la caja (es un monto)
    pagina.locator(".rv-doc[data-id='900-002-12']").click()
    assert pagina.locator("#rvValor").get_attribute("maxlength") is None
    assert not errores
    pagina.context.close()
