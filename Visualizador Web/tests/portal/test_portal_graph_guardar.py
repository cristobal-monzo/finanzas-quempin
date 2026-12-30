# -*- coding: utf-8 -*-
"""Fase 2 de Graph (2026-12-04, js/graph.js): con «Guardar en SharePoint», el Portal lee y guarda la carpeta de
Intercambio en SharePoint (gxCarpetaRW), también con la carpeta de OneDrive conectada. Un SharePoint de mentira en
memoria responde por Graph: listar, bajar, guardar (PUT), crear carpetas (POST) y borrar (DELETE)."""
import json
from urllib.parse import parse_qs, unquote, urlparse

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
        self.descarga_rota = False      # como SharePoint justo después de un cambio: la dirección rápida da 404
        self.sin_delta = False          # como un SharePoint que no da la consulta delta: el Portal lista como antes
        self.fotos = {}                 # token de delta → lo que había entonces (id → (versión, carpeta))

    def _carpetas_de(self, ruta):
        partes = ruta.split("/")
        for i in range(1, len(partes)):
            self.carpetas.add("/".join(partes[:i]))

    def _padre(self, ruta):
        return ruta.rsplit("/", 1)[0] if "/" in ruta else RAIZ_ID

    def _foto(self):
        f = {c: ("carpeta", self._padre(c)) for c in self.carpetas if c}
        for r, b in self.archivos.items():
            f[r] = (f"v{self.version.get(r, 1)}:{hash(b)}", self._padre(r))
        return f

    def delta(self, route, token):
        """Como SharePoint desde la raíz de la biblioteca: lo que cambió desde el token, con las carpetas de más arriba
        (también la de Intercambio y una de afuera); lo borrado viene sin su carpeta."""
        self.llamadas.append(("GET", "delta"))
        if self.sin_delta:
            route.fulfill(status=400, headers=CORS, body="{}")
            return
        ahora, items = self._foto(), []
        if token != "latest":
            antes = self.fotos[token]
            cambiados = {r for r in ahora if antes.get(r) != ahora[r]}
            borrados = set(antes) - set(ahora)
            arriba = {"/".join(r.split("/")[:i]) for r in cambiados | borrados for i in range(1, r.count("/") + 1)}
            for r in sorted(cambiados | (arriba & set(ahora))):
                x = {"id": r, "name": r.rsplit("/", 1)[-1], "parentReference": {"id": ahora[r][1]}}
                x["folder" if ahora[r][0] == "carpeta" else "file"] = {}
                x["eTag"] = "c" if ahora[r][0] == "carpeta" else f"v{self.version.get(r, 1)}"
                items.append(x)
            if cambiados or borrados:
                items.append({"id": RAIZ_ID, "name": "Intercambio", "folder": {}, "parentReference": {"id": "afuera"}})
                items.append({"id": "otra-cosa", "name": "x.docx", "file": {}, "parentReference": {"id": "afuera"}})
            items += [{"id": r, "deleted": {"state": "deleted"}} for r in sorted(borrados)]
        token = str(len(self.fotos) + 1)
        self.fotos[token] = ahora
        body = {"value": items, "@odata.deltaLink": f"https://graph.microsoft.com/v1.0/drives/{DRIVE}/root/delta?token={token}"}
        route.fulfill(status=200, content_type="application/json", headers=CORS, body=json.dumps(body))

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
        if ruta == f"/v1.0/drives/{DRIVE}/root/delta":
            self.delta(route, parse_qs(urlparse(req.url).query)["token"][0])
            return
        self.llamadas.append((req.method, ruta))
        assert ruta.startswith(ITEMS), ruta
        resto = ruta[len(ITEMS):]
        if req.method == "GET" and resto.endswith("/content"):
            r = self.ruta(resto[:-len("/content")])
            if r not in self.archivos:
                route.fulfill(status=404, headers=CORS, body="{}")
                return
            route.fulfill(status=200, content_type="application/json", headers=CORS, body=self.archivos[r])
        elif req.method == "GET" and resto.endswith("/children"):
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
        self.llamadas.append(("GET", "descarga:" + unquote(route.request.url[len(DESCARGA):].split("?")[0]) + "/content"))
        if self.descarga_rota:
            route.fulfill(status=404, headers=CORS, body="{}")
            return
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
    # La campana (2026-12-28) lee sus carpetas: que termine antes de que la prueba mida lo que se pide a SharePoint
    pagina.wait_for_function("() => nt.leida > 0 && !nt.leyendo && !nt.guardando && !nt.porGuardar.size")
    return pagina, errores


def _datos():
    a = dict(_intercambio_de_prueba())
    a.pop("esquemas.json", None)
    a["esquemas.json"] = _intercambio_de_prueba()["esquemas.json"]
    # CM ya vio la campana (2026-12-28): sin esto, la primera vez guarda lo que tiene a cargo y la prueba ve ese cambio
    a["publicado/notificaciones/otronav0001.json"] = {
        "esquema": "quempin.intercambio/1", "herramienta": "portal", "tipo": "notificaciones-leidas", "generado": "2026-12-28T12:00:00.000Z",
        "datos": {"dispositivo": "otronav0001", "leidas": [{"usuario": "CM", "id": "cargo:base", "t": "2026-12-28T12:00:00.000Z"}]}}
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
    # Conexiones no pide la carpeta del computador: el paso de la biblioteca queda listo con SharePoint
    paso = pagina.evaluate("async () => { const r = await revisarConexiones({}); return [r.biblioteca.nivel, r.biblioteca.corto, r.procesador.nivel !== ''] }")
    assert paso == ["ok", "SharePoint", True]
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


def test_si_la_descarga_rapida_da_404_baja_por_el_id(navegador, sitio):
    """2026-12-04, prueba real: la dirección de descarga de la lista daba 404 recién cambiado el archivo, la
    Planificación decía «No se pudo guardar» y la otra ventana no veía el cambio."""
    sp = SharePoint(_datos())
    sp.descarga_rota = True
    pagina, errores = _portal_guarda(navegador, sitio, sp)
    pagina.evaluate("abrir('planificacion')")
    pagina.wait_for_function("() => planif.lunes && plSemana(plSemanaId(planif.lunes)).leida")
    sem, lunes = pagina.evaluate("[plSemanaId(planif.lunes), plISO(planif.lunes)]")
    t = "2026-12-04T18:18:52.831Z"
    ruta = f"publicado/planificacion/{sem}/otro1234ab.json"
    sp.archivos[ruta] = json.dumps({"esquema": "quempin.intercambio/1", "herramienta": "planificacion", "tipo": "planificacion-semana",
        "generado": t, "autor": "ES", "datos": {"semana": sem, "desde": lunes, "dispositivo": "otro1234ab", "asignaciones": [],
        "ausencias": [{"dia": lunes, "persona": "ES", "motivo": "vacaciones", "t": t, "por": "ES"}],
        "pausas": [], "vehiculos": [], "proyectos": {}, "personas": {}}}).encode()
    sp._carpetas_de(ruta)
    # Lo de otro computador llega solo, por el id
    pagina.wait_for_function("() => plSemana(plSemanaId(planif.lunes)).ef.aus.size === 1", timeout=15000)
    # Y lo de este navegador se guarda sin error
    pagina.evaluate("plProgramarGuardado(plSemanaId(planif.lunes))")
    pagina.wait_for_function("() => !planif.guardando && !planif.porGuardar.size")
    assert pagina.evaluate("planif.errorGuardar") is None
    assert any(m == "GET" and r.endswith("/content") for m, r in sp.llamadas)
    assert errores == []
    pagina.context.close()


def test_la_carpeta_del_equipo_se_baja_en_paralelo(navegador, sitio):
    """2026-12-04, prueba real: con SharePoint, «Leyendo la carpeta del equipo…» tardaba mucho porque los ~120 .json
    de publicado/formulador y buzon se bajaban de a uno. Ahora se bajan varios a la vez y cada uno una sola vez."""
    datos = _datos()
    for i in range(30):
        datos[f"publicado/formulador/f{i:02d}.json"] = {"esquema": "quempin.intercambio/1", "datos": {"codigo": f"F{i}"}}
    sp = SharePoint(datos)
    pagina, errores = _portal_guarda(navegador, sitio, sp)
    r = pagina.evaluate("""async () => {
        await gxOlvidar();
        const f0 = window.fetch; let ahora = 0, max = 0; const urls = [];
        window.fetch = async (u, o) => {
            const s = String(u); const baja = s.startsWith('https://descarga.prueba/');
            if (baja) { urls.push(s); ahora++; max = Math.max(max, ahora); await new Promise((ok) => setTimeout(ok, 40)); }
            try { return await f0(u, o); } finally { if (baja) ahora--; }
        };
        await rcCargar(true);
        window.fetch = f0;
        const form = urls.filter((u) => u.includes('publicado/formulador/'));
        return { max, form: form.length, distintas: new Set(form).size, formulaciones: rc.datos.formulaciones.length };
    }""")
    assert r["max"] > 1                                   # varias descargas a la vez
    assert r["form"] == r["distintas"] >= 30              # cada archivo se bajó una sola vez
    assert r["formulaciones"] >= 30
    assert errores == []
    pagina.context.close()


def test_al_volver_a_abrir_pinta_con_lo_guardado_y_baja_solo_lo_que_cambio(navegador, sitio):
    """2026-12-09 («verifica si hay formas de hacerlo más rápido»): lo bajado queda en este navegador (IndexedDB
    qpn-graph). Al abrir de nuevo, la primera vuelta pinta con eso sin esperar a SharePoint y la segunda trae lo de
    ahora, bajando solo lo que cambió. Cerrar sesión lo borra."""
    datos = _datos()
    for i in range(5):
        datos[f"publicado/formulador/f{i}.json"] = {"esquema": "quempin.intercambio/1", "datos": {"codigo": f"F{i}"}}
    sp = SharePoint(datos)
    pagina, errores = _portal_guarda(navegador, sitio, sp)
    assert pagina.evaluate("rc.datos.formulaciones.some((f) => f.datos.codigo === 'F4')")
    assert pagina.evaluate("gxHayGuardado()")
    # Otro cambió una formulación mientras el Portal estaba cerrado
    sp.archivos["publicado/formulador/f0.json"] = json.dumps({"esquema": "quempin.intercambio/1", "datos": {"codigo": "F0-NUEVA"}}).encode()
    sp.version["publicado/formulador/f0.json"] = 9
    sp.llamadas.clear()
    pagina.reload()
    pagina.wait_for_function("() => gx.rapidoHecho && !gx.deGuardado && !rc.leyendo && rc.datos && "
                             "rc.datos.formulaciones.some((f) => f.datos.codigo === 'F0-NUEVA')")
    bajados = [r for m, r in sp.llamadas if m == "GET" and r.endswith("/content")]
    assert all("formulador/f0.json" in r for r in bajados)          # vía la descarga rápida, o por el id
    # Con delta (2026-12-09) se vuelven a listar solo la carpeta del equipo y las que llevan a lo que cambió
    listadas = sorted({r[len(ITEMS):-len("/children")] for m, r in sp.llamadas if m == "GET" and r.endswith("/children")})
    assert listadas == sorted([RAIZ_ID, "publicado/formulador"]), listadas   # no las de más arriba (eTag igual)
    assert ("GET", "delta") in sp.llamadas
    assert pagina.evaluate("rc.dir.gxId") and pagina.evaluate("rcEscribe()")
    pagina.evaluate("gxOlvidar()")
    assert not pagina.evaluate("gxHayGuardado()")
    assert errores == []
    pagina.context.close()


def _listadas(sp):
    return sorted(r[len(ITEMS):-len("/children")] for m, r in sp.llamadas if m == "GET" and r.endswith("/children"))


def test_con_delta_una_revision_sin_cambios_no_vuelve_a_listar_las_carpetas(navegador, sitio):
    """2026-12-09 (punto 1 de las mejoras): antes cada revisión volvía a listar todas las carpetas que lee el Portal.
    Con delta, un pedido dice qué cambió; sin cambios solo se lista la carpeta del equipo."""
    datos = _datos()
    for i in range(3):
        datos[f"publicado/formulador/f{i}.json"] = {"esquema": "quempin.intercambio/1", "datos": {"codigo": f"F{i}"}}
    sp = SharePoint(datos)
    pagina, errores = _portal_guarda(navegador, sitio, sp)
    pagina.evaluate("GX.vidaLista = 0")                  # sin esperar los 2 s de la lista en memoria
    sp.llamadas.clear()
    pagina.evaluate("(gxDelta.revisado = 0, rcCargar(true))")    # pasado GX.vidaDelta
    assert _listadas(sp) == [RAIZ_ID]
    assert ("GET", "delta") in sp.llamadas
    # Otro computador cambia una formulación: se listan solo su carpeta y las de más arriba, y se ve el cambio
    sp.archivos["publicado/formulador/f1.json"] = json.dumps({"esquema": "quempin.intercambio/1", "datos": {"codigo": "F1-NUEVA"}}).encode()
    sp.version["publicado/formulador/f1.json"] = 5
    sp.llamadas.clear()
    pagina.evaluate("(gxDelta.revisado = 0, rcCargar(true))")    # pasado GX.vidaDelta
    assert pagina.evaluate("rc.datos.formulaciones.some((f) => f.datos.codigo === 'F1-NUEVA')")
    # Solo la carpeta que cambió (y la del equipo, que se lista siempre): las de más arriba siguen con los mismos nombres
    assert _listadas(sp) == sorted([RAIZ_ID, "publicado/formulador"]), _listadas(sp)
    assert "1 lista" in pagina.evaluate("gxTextoMedida()") or "listas: " in pagina.evaluate("gxTextoMedida()")
    # Lo que guarda este navegador marca su carpeta: la lista siguiente lo trae aunque delta aún no lo diga
    pagina.evaluate("""async () => {
        const b = await rc.dir.getDirectoryHandle('buzon');
        const w = await (await b.getFileHandle('propio.json', { create: true })).createWritable();
        await w.write('{}'); await w.close();
    }""")
    assert pagina.evaluate("""async () => {
        const b = await rc.dir.getDirectoryHandle('buzon');
        for await (const [n] of b.entries()) if (n === 'propio.json') return true;
        return false;
    }""")
    # Lo medido queda a la vista en Conexiones (punto 2)
    texto = pagina.evaluate("gxTextoMedida()")
    assert "al abrir" in texto and "pedidos" in texto and "delta: sí" in texto and "1 delta" in texto, texto
    assert pagina.evaluate("gx.carga.pedidos > 0 && gx.ultima.pedidos > 0")
    assert errores == []
    pagina.context.close()


def test_sin_delta_lista_como_antes_y_ve_los_cambios(navegador, sitio):
    datos = _datos()
    datos["publicado/formulador/f0.json"] = {"esquema": "quempin.intercambio/1", "datos": {"codigo": "F0"}}
    sp = SharePoint(datos)
    sp.sin_delta = True
    pagina, errores = _portal_guarda(navegador, sitio, sp)
    pagina.evaluate("GX.vidaLista = 0")
    sp.archivos["publicado/formulador/f0.json"] = json.dumps({"esquema": "quempin.intercambio/1", "datos": {"codigo": "F0-NUEVA"}}).encode()
    sp.version["publicado/formulador/f0.json"] = 3
    sp.llamadas.clear()
    pagina.evaluate("(gxDelta.revisado = 0, rcCargar(true))")    # pasado GX.vidaDelta
    assert pagina.evaluate("rc.datos.formulaciones.some((f) => f.datos.codigo === 'F0-NUEVA')")
    assert len(_listadas(sp)) > 3                         # todas, como antes
    assert "delta: no" in pagina.evaluate("gxTextoMedida()")
    assert errores == []
    pagina.context.close()


def test_con_el_permiso_vencido_la_campana_no_guarda_ni_avisa_al_recargar(navegador, sitio):
    """2026-12-30 (pedido del usuario: «esto aparece cada vez que hago F5»): con el permiso de Microsoft vencido, la primera
    vuelta abre con lo guardado de SharePoint, donde ya no se puede leer ni guardar. La campana creía que era la primera
    vez de la persona, intentaba anotarlo ahí y decía «No se guardaron las notificaciones». Después sigue con la carpeta."""
    sp = SharePoint(_datos())
    pagina, errores = _portal_guarda(navegador, sitio, sp, carpeta=True)
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/notificaciones/otronav0001.json": _datos()["publicado/notificaciones/otronav0001.json"]})
    pagina.evaluate("sessionStorage.removeItem('quempin_cuenta_acceso')")
    pagina.add_init_script("""addEventListener('DOMContentLoaded', () => {
        window.avisosVistos = [];
        const original = avisar;
        avisar = (...a) => { window.avisosVistos.push(String(a[0])); return original(...a); };
    });""")
    pagina.reload()
    pagina.wait_for_function("() => gx.rapidoHecho && rc.dir && !rc.dir.gxId && !rc.leyendo")
    # Lee la carpeta del computador, no se queda con el error de la de SharePoint
    pagina.wait_for_function("() => !nt.leyendo && !nt.guardando && !nt.error && nt.leidas.ef.has('CM|cargo:base')", timeout=10000)
    assert not [a for a in pagina.evaluate("avisosVistos") if "notificaciones" in a]
    # Ya había visto la campana: no vuelve a anotar todo lo que tiene a cargo como si fuera la primera vez
    assert pagina.evaluate("nt.leidas.mias.size === 0 && !nt.porGuardar.size")
    assert errores == []
    pagina.context.close()
