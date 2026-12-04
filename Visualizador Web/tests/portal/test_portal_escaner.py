# -*- coding: utf-8 -*-
"""El escáner de documentos de la página (2026-12-04, js/escaner.js): la foto de una boleta se recorta, se endereza y
queda blanca y negra, como con el escáner del teléfono (que una página no puede abrir). Las fotos se dibujan aquí:
un papel blanco torcido sobre una mesa oscura."""
import base64

from portal_comun import *  # noqa: F401,F403
from portal_comun import _abrir_portal, _menu, _rd_librerias

# Las esquinas del papel en la foto de 600 × 800: arriba-izq., arriba-der., abajo-der., abajo-izq.
PAPEL = [[120, 100], [470, 140], [440, 700], [90, 660]]

JS_FOTO = """([papel, conPapel]) => new Promise((listo) => {
    const c = document.createElement('canvas');
    c.width = 600; c.height = 800;
    const x = c.getContext('2d');
    x.fillStyle = '#3a3530'; x.fillRect(0, 0, 600, 800);
    for (let i = 0; i < 4000; i++) { x.fillStyle = 'rgba(0,0,0,0.25)'; x.fillRect((i * 97) % 600, (i * 61) % 800, 2, 2); }
    if (conPapel) {
        x.fillStyle = '#f2efe8';
        x.beginPath(); papel.forEach(([a, b], i) => (i ? x.lineTo(a, b) : x.moveTo(a, b))); x.closePath(); x.fill();
        x.fillStyle = '#222'; x.font = '22px sans-serif';
        for (let i = 0; i < 8; i++) x.fillText('BOLETA 1234 TOTAL $ 6.190', 150, 220 + i * 50);
        // Una sombra sobre el papel: «Documento» la deja blanca
        x.fillStyle = 'rgba(0,0,0,0.25)'; x.fillRect(200, 560, 220, 90);
    }
    c.toBlob((b) => { const r = new FileReader(); r.onload = () => listo(r.result.split(',')[1]); r.readAsDataURL(b); }, 'image/png');
})"""


def _foto(pagina, con_papel=True):
    return base64.b64decode(pagina.evaluate(JS_FOTO, [PAPEL, con_papel]))


def _cerca(esquinas, esperadas, tol=0.03):
    return all(abs(a - b) <= tol for p, q in zip(esquinas, esperadas) for a, b in zip(p, q))


def test_encuentra_las_esquinas_del_papel(navegador, sitio):
    pagina, errores = _abrir_portal(navegador, sitio)
    for con_papel in (True, False):
        png = base64.b64encode(_foto(pagina, con_papel)).decode()
        r = pagina.evaluate("""async (b64) => {
            const blob = await (await fetch('data:image/png;base64,' + b64)).blob();
            return ezBuscarEn(await ezAbrirFoto(blob));
        }""", png)
        if con_papel:
            assert not r["todo"] and _cerca(r["esquinas"], [[x / 600, y / 800] for x, y in PAPEL]), r
        else:
            assert r["todo"] and r["esquinas"] == [[0, 0], [1, 0], [1, 1], [0, 1]], r
    # Enderezar con la foto completa no cambia el tamaño; un cuadrilátero da su ancho y alto
    assert pagina.evaluate("(() => { const r = QEscaner.enderezar(new Uint8ClampedArray(40 * 30 * 4), 40, 30, [[0, 0], [1, 0], [1, 1], [0, 1]]); return [r.w, r.h]; })()") == [40, 30]
    assert errores == []
    pagina.context.close()


def test_sacar_foto_recorta_endereza_y_entra_a_la_tabla(navegador, sitio):
    pagina, errores = _abrir_portal(navegador, sitio, ancho=390, alto=844, movil=True)
    _rd_librerias(pagina)
    pagina.evaluate("t => { window.__ocr = t; }", ["BOLETA ELECTRONICA N 1234 TOTAL 6.190"] * 4)
    _menu(pagina, "Rendiciones")
    assert pagina.locator(".rd-camara").is_visible()
    foto = _foto(pagina)
    pagina.locator("#rdCamara").set_input_files([{"name": "image.jpg", "mimeType": "image/png", "buffer": foto}])
    dlg = pagina.locator("#dlgEscaner")
    dlg.wait_for(state="visible")
    pagina.wait_for_function("() => ez.esquinas && !/Abriendo/.test(document.getElementById('ezAyuda').textContent)")
    assert _cerca(pagina.evaluate("ez.esquinas"), [[x / 600, y / 800] for x, y in PAPEL])
    assert pagina.locator("#ezOtra").is_visible()
    # Se ve todo dentro de la pantalla del teléfono, con las cuatro esquinas para mover
    assert pagina.locator("#ezLienzo .ez-esquina").count() == 4
    caja = dlg.locator(".dlg").bounding_box()
    assert caja["x"] >= 0 and caja["x"] + caja["width"] <= 390.5
    # Mover una esquina con el teclado
    antes = pagina.evaluate("ez.esquinas[0][0]")
    pagina.locator("#ezLienzo .ez-esquina").first.focus()
    pagina.keyboard.press("ArrowRight")
    assert abs(pagina.evaluate("ez.esquinas[0][0]") - antes - 0.01) < 1e-6
    pagina.keyboard.press("ArrowLeft")
    dlg.get_by_role("button", name="Usar", exact=True).click()
    pagina.wait_for_function("() => rd.docs.length === 1 && rd.docs[0].estado === 'listo'")
    d = pagina.evaluate("""async () => {
        const d = rd.docs[0];
        const img = await createImageBitmap(d.archivo);
        const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
        const x = c.getContext('2d'); x.drawImage(img, 0, 0);
        const px = (u, v) => Array.from(x.getImageData(Math.round(u * img.width), Math.round(v * img.height), 1, 1).data.slice(0, 3));
        return { nombre: d.nombre, tipo: d.archivo.type, w: img.width, h: img.height,
                 blanco: px(0.08, 0.08), sombra: px(0.55, 0.85) };
    }""")
    assert d["nombre"].startswith("Escaneo ") and d["nombre"].endswith(".jpg") and d["tipo"] == "image/jpeg"
    # El papel enderezado: unos 360 × 565 px de la foto (más el margen), ni la mesa ni la foto entera
    assert 0.58 < d["w"] / d["h"] < 0.70, d
    # «Documento»: el papel queda blanco, también bajo la sombra
    assert min(d["blanco"]) > 225 and min(d["sombra"]) > 215, d
    assert pagina.evaluate("rd.docs[0].campos.numero") == "1234"
    # «Recortar» desde la ventana del documento: «Foto completa» y vuelve a leerla
    pagina.evaluate("rdAbrirDoc(rd.docs[0])")
    pagina.locator("#rdRecortar").click()
    dlg.wait_for(state="visible")
    assert pagina.locator("#ezOtra").is_hidden()
    pagina.wait_for_function("() => ez.esquinas && !/Abriendo/.test(document.getElementById('ezAyuda').textContent)")
    pagina.locator("#ezModo button[data-modo='color']").click()
    pagina.locator("#ezTodo").click()
    dlg.get_by_role("button", name="Usar", exact=True).click()
    pagina.wait_for_function("() => rd.docs[0].estado === 'listo' && rd.docs[0].nombre.endsWith('.jpg') && rd.docs[0].archivo.size !== 0")
    assert pagina.evaluate("rd.docs.length") == 1
    assert errores == []
    pagina.context.close()


def test_cerrar_el_escaner_no_agrega_nada(navegador, sitio):
    pagina, errores = _abrir_portal(navegador, sitio, ancho=390, alto=844, movil=True)
    _rd_librerias(pagina)
    _menu(pagina, "Rendiciones")
    pagina.locator("#rdCamara").set_input_files([{"name": "image.jpg", "mimeType": "image/png", "buffer": _foto(pagina)}])
    dlg = pagina.locator("#dlgEscaner")
    dlg.wait_for(state="visible")
    dlg.get_by_role("button", name="Cerrar").click()
    dlg.wait_for(state="hidden")
    pagina.wait_for_timeout(300)
    assert pagina.evaluate("rd.docs.length") == 0 and pagina.evaluate("ez.fin") is None
    assert errores == []
    pagina.context.close()
