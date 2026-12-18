# -*- coding: utf-8 -*-
"""El Portal en la nube (Cloudflare, migración en paralelo, etapa 2; js/resumen.js, nbAbrir).

En la dirección de Cloudflare, el Worker entrega /api/datos/indice y /api/datos/archivos con lo que el PC sube de la
carpeta (Sistema Intercambio/nube.py). Aquí el sitio de prueba es localhost: se enciende con quempin_portal_nube = '1'
y las pruebas responden por el Worker con la carpeta de prueba."""
import hashlib
import json

from portal_comun import *  # noqa: F401,F403


def _api(archivos, revisado="2026-12-18T10:00:00-03:00"):
    """Un Worker de mentira: {ruta: contenido} → las dos rutas de /api/datos. Anota qué pidió el Portal."""
    vistos = {"indice": 0, "lotes": []}
    sha = {r: hashlib.sha256(json.dumps(c).encode()).hexdigest()[:32] for r, c in archivos.items()}

    def manejar(route):
        url = route.request.url
        if url.endswith("/api/datos/indice"):
            vistos["indice"] += 1
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                {"revisado": revisado, "archivos": {r: {"sha": sha[r], "m": 1700000000000} for r in archivos}}))
            return
        if url.endswith("/api/datos/archivos") and route.request.method == "POST":
            rutas = json.loads(route.request.post_data)["rutas"]
            assert len(rutas) <= 40
            vistos["lotes"].append(rutas)
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                {r: {"sha": sha[r], "m": 1700000000000, "d": archivos[r]} for r in rutas if r in archivos}))
            return
        route.fulfill(status=404, body="{}")
    return manejar, vistos


def _portal_nube(navegador, sitio, archivos, clave=False, encendido=True):
    pagina, errores = _abrir_portal(navegador, sitio, clave=clave)
    manejar, vistos = _api(archivos)
    pagina.route("**/api/datos/**", manejar)
    if encendido:
        pagina.evaluate("localStorage.setItem('quempin_portal_nube', '1')")
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    return pagina, errores, vistos


def _archivos():
    a = dict(_intercambio_de_prueba())
    a.pop("esquemas.json", None)
    return a


def test_en_la_nube_lee_los_datos_sin_la_carpeta_ni_la_contrasena(navegador, sitio):
    archivos = _archivos()
    pagina, errores, vistos = _portal_nube(navegador, sitio, archivos)
    pagina.wait_for_function("() => mv.activo && mv.fuente === 'nube' && rc.datos && rc.datos.requerimientos.length > 0")
    assert "nube" in pagina.locator("#mvTexto").inner_text()
    pedidas = {r for lote in vistos["lotes"] for r in lote}
    assert pedidas == set(archivos)
    # Solo lectura, como el resumen del teléfono
    assert pagina.evaluate("soloLectura() && !rcEscribe()")
    # Otra lectura pide el índice y nada más: ningún archivo cambió
    lotes = len(vistos["lotes"])
    pagina.evaluate("rcCargar(true)")
    pagina.wait_for_function("() => !rc.leyendo")
    assert vistos["indice"] >= 2 and len(vistos["lotes"]) == lotes
    assert errores == []
    pagina.context.close()


def test_en_github_no_llama_a_la_nube(navegador, sitio):
    pagina, errores, vistos = _portal_nube(navegador, sitio, _archivos(), clave=True, encendido=False)
    pagina.wait_for_function("() => !rc.leyendo")
    assert vistos["indice"] == 0 and vistos["lotes"] == []
    assert pagina.evaluate("mv.fuente") != "nube"
    assert errores == []
    pagina.context.close()


def test_si_la_nube_no_responde_sigue_como_antes(navegador, sitio):
    pagina, errores = _abrir_portal(navegador, sitio, clave=False)
    pagina.route("**/api/datos/**", lambda r: r.fulfill(status=500, body="{}"))
    pagina.evaluate("localStorage.setItem('quempin_portal_nube', '1')")
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    pagina.wait_for_function("() => !rc.leyendo && rc.sinDatos")
    assert pagina.evaluate("mv.fuente") != "nube" and not pagina.evaluate("mv.activo")
    assert errores == []
    pagina.context.close()
