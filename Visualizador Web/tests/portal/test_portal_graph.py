# -*- coding: utf-8 -*-
"""Leer la carpeta de Intercambio desde SharePoint con Microsoft Graph (2026-12-01, fase 1, js/graph.js).

Sin la carpeta conectada y con «SharePoint (prueba)» encendido, el Portal lee los archivos con la cuenta de la persona
en vez del resumen de GitHub. Graph no se llama de verdad: las pruebas responden por él con la carpeta de prueba."""
import json
from urllib.parse import unquote, urlparse

from portal_comun import *  # noqa: F401,F403

DRIVE = "b!7n6BO-PLyEaoaZ05I5CSF6_hie4BPYlGoCU0USOuR0AVuWARVcwLSrt9w9nXe4D_"
RAIZ_ID = "01CGY7XW7WDKXXLGCVVFAJOTULSKN2NQG5"
SCOPE = "https://graph.microsoft.com/Files.ReadWrite.All"
DESCARGA = "https://descarga.prueba/"
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization"}


def _arbol(archivos):
    """{ruta: contenido} → {id de carpeta: [hijos de Graph]}; el id de cada cosa es su ruta."""
    hijos = {RAIZ_ID: []}
    for ruta, contenido in archivos.items():
        partes = ruta.split("/")
        padre = RAIZ_ID
        for i, p in enumerate(partes[:-1]):
            cid = "/".join(partes[: i + 1])
            if cid not in hijos:
                hijos[cid] = []
                hijos[padre].append({"id": cid, "name": p, "folder": {"childCount": 1}, "eTag": "c", "lastModifiedDateTime": "2026-12-01T12:00:00Z"})
            padre = cid
        texto = json.dumps(contenido)
        hijos[padre].append({"id": ruta, "name": partes[-1], "size": len(texto), "file": {"mimeType": "application/json"},
                             "eTag": "v1", "lastModifiedDateTime": "2026-12-01T12:00:00Z",
                             "@microsoft.graph.downloadUrl": DESCARGA + ruta})
    return hijos


def _portal_graph(navegador, sitio, archivos, token=True, cuenta=None):
    pagina, errores = _abrir_portal(navegador, sitio, cuenta=cuenta or CUENTA)
    hijos = _arbol(archivos)
    vistos = {"listas": [], "descargas": [], "auth": set()}

    def graph(route):
        if route.request.method == "OPTIONS":
            route.fulfill(status=204, headers=CORS)
            return
        vistos["auth"].add(route.request.headers.get("authorization", ""))
        ruta = urlparse(route.request.url).path
        assert ruta.startswith(f"/v1.0/drives/{DRIVE}/items/") and ruta.endswith("/children"), ruta
        cid = unquote(ruta[len(f"/v1.0/drives/{DRIVE}/items/"):-len("/children")])
        vistos["listas"].append(cid)
        route.fulfill(status=200, content_type="application/json", headers=CORS, body=json.dumps({"value": hijos.get(cid, [])}))

    def descarga(route):
        ruta = route.request.url[len(DESCARGA):]
        vistos["descargas"].append(ruta)
        route.fulfill(status=200, content_type="application/json", headers=CORS, body=json.dumps(archivos[ruta]))
    pagina.route("https://graph.microsoft.com/**", graph)
    pagina.route(DESCARGA + "**", descarga)
    pagina.evaluate("""([tok, scope]) => {
        localStorage.setItem('quempin_portal_graph', '1');
        if (tok) sessionStorage.setItem('quempin_cuenta_acceso', JSON.stringify({ scope, token: 'tok-de-mentira', vence: Date.now() + 3600e3 }));
    }""", [token, SCOPE])
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    return pagina, errores, vistos


def _archivos():
    a = dict(_intercambio_de_prueba())
    a.pop("esquemas.json", None)
    a["publicado/planificacion/2001-W01/viejo.json"] = {"esquema": "quempin.intercambio/1", "datos": {}}   # semana fuera de rango
    a["buzon/enorme.json"] = {"x": "y" * (70 * 1024)}                                                      # más de 64 KB
    a["procesado/2026-11/viejo.json"] = {"x": 1}                                                          # nunca se lee
    return a


def test_sin_la_carpeta_lee_sharepoint_con_la_cuenta(navegador, sitio):
    pagina, errores, vistos = _portal_graph(navegador, sitio, _archivos())
    pagina.wait_for_function("() => mv.activo && mv.fuente === 'sharepoint' && rc.datos && rc.datos.requerimientos.length > 0")
    assert "SharePoint" in pagina.locator("#mvTexto").inner_text()
    assert vistos["auth"] == {"Bearer tok-de-mentira"}
    assert "publicado/requerimientos.json" in vistos["descargas"]
    assert not any(d.startswith("procesado/") for d in vistos["descargas"])
    assert "publicado/planificacion/2001-W01/viejo.json" not in vistos["descargas"]
    assert "buzon/enorme.json" not in vistos["descargas"]
    assert "procesado" not in vistos["listas"]
    # Solo lectura, como el resumen del teléfono
    assert pagina.evaluate("soloLectura() && !rcEscribe()")
    # Otra vuelta no vuelve a bajar lo que no cambió (eTag igual)
    antes = len(vistos["descargas"])
    pagina.evaluate("rcCargar(true)")
    pagina.wait_for_function("() => !rc.leyendo")
    assert len(vistos["descargas"]) == antes
    assert errores == []
    pagina.context.close()


def test_sin_permiso_sigue_con_el_resumen_y_el_administrador_lo_ve(navegador, sitio):
    pagina, errores, vistos = _portal_graph(navegador, sitio, _archivos(), token=False,
                                            cuenta=dict(CUENTA, nombre="Cristóbal Monzó", correo="cm@ejemplo.cl"))
    pagina.wait_for_function("() => gx.falta === 'permiso'")
    assert vistos["listas"] == []                               # sin permiso no llama a Graph
    assert pagina.evaluate("mv.fuente") == "resumen"
    pagina.evaluate("abrir('conexiones')")
    pagina.locator("#gxPanel").wait_for()
    assert pagina.locator("#gxEncender").is_checked()
    assert pagina.locator("#gxPermiso").is_visible()
    assert errores == []
    pagina.context.close()


def test_apagado_no_llama_a_graph(navegador, sitio):
    pagina, errores = _abrir_portal(navegador, sitio)
    llamadas = []
    pagina.route("https://graph.microsoft.com/**", lambda r: (llamadas.append(r.request.url), r.abort()))
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    pagina.wait_for_function("() => !rc.leyendo")
    assert llamadas == [] and pagina.evaluate("gx.falta") in (None, "apagado")
    # Quien no administra no ve el interruptor
    pagina.evaluate("abrir('conexiones')")
    assert pagina.locator("#gxPanel").is_hidden()
    pagina.context.close()
