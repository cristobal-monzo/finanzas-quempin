# -*- coding: utf-8 -*-
"""Fase 2 de Graph (2026-12-04, js/graph.js): con «Guardar en SharePoint», el Portal lee y guarda la carpeta de
Intercambio en SharePoint (gxCarpetaRW), también con la carpeta de OneDrive conectada. Un SharePoint de mentira en
memoria responde por Graph: listar, bajar, guardar (PUT), crear carpetas (POST) y borrar (DELETE)."""
import json
from urllib.parse import unquote, urlparse

from portal_comun import *  # noqa: F401,F403

DRIVE = "b!7n6BO-PLyEaoaZ05I5CSF6_hie4BPYlGoCU0USOuR0AVuWARVcwLSrt9w9nXe4D_"
RAIZ_ID = "01CGY7XW7WDKXXLGCVVFAJOTULSKN2NQG5"
SCOPE = "https://graph.microsoft.com/Files.ReadWrite.All"
DESCARGA = "https://descarga.prueba/"
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization, Content-Type",
        "Access-Control-Allow-Methods": "GET, PUT, POST, DELETE"}
ITEMS = f"/v1.0/drives/{DRIVE}/items/"


class SharePoint:
    """Carpetas y archivos por ruta ('' = la carpeta de Intercambio). El id de cada cosa es su ruta."""

    def __init__(self, archivos):
        self.archivos = {r: json.dumps(c).encode("utf-8") for r, c in archivos.items()}
        self.carpetas = {""}
        for r in self.archivos:
            self._carpetas_de(r)
        self.version = {}
        self.llamadas = []

    def _carpetas_de(self, ruta):
        partes = ruta.split("/")
        for i in range(1, len(partes)):
            self.carpetas.add("/".join(partes[:i]))

    def ruta(self, id_):
        return "" if id_ == RAIZ_ID else id_

    def hijos(self, carpeta):
        pre = carpeta + "/" if carpeta else ""
        salida = []
        for c in sorted(self.carpetas):
            if c and c.startswith(pre) and "/" not in c[len(pre):]:
                salida.append({"id": c, "name": c[len(pre):], "folder": {"childCount": 0}, "eTag": "c"})
        for r, b in sorted(self.archivos.items()):
            if r.startswith(pre) and "/" not in r[len(pre):]:
                v = self.version.get(r, 1)
                salida.append({"id": r, "name": r[len(pre):], "size": len(b), "file": {"mimeType": "application/json"},
                               "eTag": f"v{v}", "lastModifiedDateTime": "2026-12-04T12:00:00Z",
                               "@microsoft.graph.downloadUrl": DESCARGA + r + f"?v={v}"})
        return salida

    def graph(self, route):
        req = route.request
        if req.method == "OPTIONS":
            route.fulfill(status=204, headers=CORS)
            return
        ruta = unquote(urlparse(req.url).path)
        self.llamadas.append((req.method, ruta))
        assert ruta.startswith(ITEMS), ruta
        resto = ruta[len(ITEMS):]
        if req.method == "GET" and resto.endswith("/children"):
            body = {"value": self.hijos(self.ruta(resto[:-len("/children")]))}
            route.fulfill(status=200, content_type="application/json", headers=CORS, body=json.dumps(body))
        elif req.method == "PUT" and resto.endswith(":/content"):
            padre, nombre = resto[:-len(":/content")].split(":/", 1)
            r = (self.ruta(padre) + "/" if self.ruta(padre) else "") + nombre
            self.archivos[r] = req.post_data_buffer or b""
            self.version[r] = self.version.get(r, 1) + 1
            self._carpetas_de(r)
            route.fulfill(status=200, content_type="application/json", headers=CORS, body=json.dumps({"id": r, "name": nombre}))
        elif req.method == "POST" and resto.endswith("/children"):
            padre = self.ruta(resto[:-len("/children")])
            nombre = json.loads(req.post_data)["name"]
            c = (padre + "/" if padre else "") + nombre
            if c in self.carpetas:
                route.fulfill(status=409, headers=CORS, body="{}")
                return
            self.carpetas.add(c)
            route.fulfill(status=201, content_type="application/json", headers=CORS, body=json.dumps({"id": c, "name": nombre, "folder": {}}))
        elif req.method == "DELETE":
            r = self.ruta(resto)
            self.archivos.pop(r, None)
            route.fulfill(status=204, headers=CORS)
        else:
            raise AssertionError((req.method, ruta))

    def descarga(self, route):
        r = unquote(route.request.url[len(DESCARGA):].split("?")[0])
        route.fulfill(status=200, content_type="application/json", headers=CORS, body=self.archivos[r])

    def leer(self, ruta):
        b = self.archivos.get(ruta)
        return json.loads(b) if b is not None else None


def _portal_guarda(navegador, sitio, sp, carpeta=False):
    if carpeta:
        pagina, errores = _portal_con_datos(navegador, sitio, cuenta=dict(CUENTA, nombre="Cristóbal Monzó", correo="cm@ejemplo.cl"))
    else:
        pagina, errores = _abrir_portal(navegador, sitio, cuenta=dict(CUENTA, nombre="Cristóbal Monzó", correo="cm@ejemplo.cl"))
    pagina.route("https://graph.microsoft.com/**", sp.graph)
    pagina.route(DESCARGA + "**", sp.descarga)
    pagina.evaluate("""(scope) => {
        localStorage.setItem('quempin_portal_graph', '2');
        localStorage.setItem('quempin_portal_dispositivo', 'pruebaportal01');
        sessionStorage.setItem('quempin_cuenta_acceso', JSON.stringify({ scope, token: 'tok', vence: Date.now() + 3600e3 }));
    }""", SCOPE)
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    pagina.wait_for_function("() => !!rc.dir && !!rc.dir.gxId && !rc.leyendo")
    return pagina, errores


def _datos():
    a = dict(_intercambio_de_prueba())
    a.pop("esquemas.json", None)
    a["esquemas.json"] = _intercambio_de_prueba()["esquemas.json"]
    return a


def test_la_carpeta_de_sharepoint_lee_guarda_crea_y_borra(navegador, sitio):
    sp = SharePoint(_datos())
    pagina, errores = _portal_guarda(navegador, sitio, sp)
    assert pagina.evaluate("rcEscribe() && !mv.activo")
    assert pagina.evaluate("rc.datos.requerimientos.length") > 0
    r = pagina.evaluate("""async () => {
        const pub = await rc.dir.getDirectoryHandle('publicado');
        const nueva = await pub.getDirectoryHandle('prueba-fase2', { create: true });
        const w = await (await nueva.getFileHandle('a.json', { create: true })).createWritable();
        await w.write(JSON.stringify({ hola: 'mundo' }));
        await w.close();
        const leido = JSON.parse(await (await (await nueva.getFileHandle('a.json')).getFile()).text());
        const nombres = []; for await (const [n] of nueva.entries()) nombres.push(n);
        await nueva.removeEntry('a.json');
        let falta = '';
        try { await nueva.getFileHandle('a.json'); } catch (e) { falta = e.name; }
        return { leido, nombres, falta };
    }""")
    assert r == {"leido": {"hola": "mundo"}, "nombres": ["a.json"], "falta": "NotFoundError"}
    assert "publicado/prueba-fase2" in sp.carpetas and "publicado/prueba-fase2/a.json" not in sp.archivos
    assert errores == []
    pagina.context.close()


def test_la_planificacion_guarda_en_sharepoint_aunque_la_carpeta_este_conectada(navegador, sitio):
    sp = SharePoint(_datos())
    pagina, errores = _portal_guarda(navegador, sitio, sp, carpeta=True)
    # Lo que el Portal deja al abrir la Planificación (quién está en qué semana) llega por Graph, no a la carpeta
    pagina.evaluate("abrir('planificacion')")
    pagina.wait_for_function("() => planif.lunes")
    pagina.evaluate("presVigilar()")
    pagina.wait_for_function("() => pres.escrito.startsWith('planificacion|')")
    sobre = sp.leer("publicado/presencia/pruebaportal01.json")
    assert sobre and sobre["datos"]["vista"] == "planificacion" and sobre["datos"]["por"] == "CM"
    en_carpeta = pagina.evaluate("([r]) => (" + JS_LEER_INTERCAMBIO + ")(r)", ["publicado/presencia/pruebaportal01.json"])
    assert en_carpeta is None                                    # la carpeta de OneDrive no se tocó
    assert any(m == "PUT" for m, _ in sp.llamadas)
    assert errores == []
    pagina.context.close()


def test_sin_permiso_vuelve_a_la_carpeta(navegador, sitio):
    sp = SharePoint(_datos())
    pagina, errores = _portal_con_datos(navegador, sitio)
    pagina.route("https://graph.microsoft.com/**", sp.graph)
    pagina.evaluate("localStorage.setItem('quempin_portal_graph', '2')")       # sin permiso de Graph guardado
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    pagina.wait_for_function("() => !!rc.dir && !rc.leyendo")
    assert pagina.evaluate("!rc.dir.gxId && gx.falta === 'permiso' && rcEscribe()")
    assert sp.llamadas == []
    assert errores == []
    pagina.context.close()
