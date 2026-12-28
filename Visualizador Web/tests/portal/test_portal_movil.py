# -*- coding: utf-8 -*-
"""Portal QUEMPIN en el teléfono: el resumen cifrado, solo para leer (2026-11-18, fase C del plan del Portal, maqueta M3).

Un teléfono no tiene showDirectoryPicker: el Portal baja datos/indice.json y datos/<parte>.json (los arma
Sistema Intercambio/resumen_movil.py, que tiene sus propias pruebas), los abre con la clave de los tableros y las
vistas leen igual que con la carpeta. Aquí se emula un teléfono sin esa función, con el resumen armado desde la
carpeta de prueba de «Proyectos en ejecución»."""
import base64
import functools
import http.server
import json
import threading

import pytest

from portal_comun import *  # noqa: F401,F403
from portal_comun import _Silencioso, _cargar, _ejecucion_de_prueba, _sitio, _menu, _esperar_aviso, _sobre, _rd_librerias, _rd_subir, RAIZ

CONTRASENA = "clave de mentira del telefono"
candado = _cargar("candado_para_test_movil", RAIZ / "Visualizador Web" / "candado.py")
resumen_movil = _cargar("resumen_movil_para_test", RAIZ / "Sistema Intercambio" / "resumen_movil.py")


@pytest.fixture(scope="module")
def sitio_movil(tmp_path_factory):
    """El sitio de mentira con portal/datos/ armado por resumen_movil.py desde la carpeta de prueba."""
    raiz = tmp_path_factory.mktemp("sitio_movil")
    _sitio(raiz)
    inter = tmp_path_factory.mktemp("intercambio")
    for ruta, contenido in _ejecucion_de_prueba().items():
        (inter / ruta).parent.mkdir(parents=True, exist_ok=True)
        (inter / ruta).write_text(json.dumps(contenido), encoding="utf-8")
    # Lo que nunca va al teléfono
    (inter / "publicado" / "precios-referencia.json").write_text('{"datos": {"secreto": 1}}', encoding="utf-8")
    # Las carpetas del Centro de Costos: las Rendiciones se envían desde el teléfono (2026-12-04)
    (inter / "publicado" / "centro-costos-carpetas.json").write_text(json.dumps(_sobre("procesador", {"paises": {
        "CL": [{"nombre": "280. Obra de ejemplo", "req": "280", "documentos": 12}, {"nombre": "Gastos Generales", "req": None, "documentos": 3}],
        "PE": []}})), encoding="utf-8")
    # El Pañol (va en la parte «base» del resumen): se mira en el teléfono (revisión 2026-12-17)
    (inter / "publicado" / "panol.json").write_text(json.dumps(_sobre("procesador", {
        "url": "https://panol.ejemplo/", "plazoDias": 7, "buzonPendientes": 1,
        "items": [{"codigo": "H-0001", "tipo": "herramienta", "nombre": "Taladro de prueba", "marca": "", "modelo": "", "serie": "",
                   "caracteristicas": "", "unidad": "Un.", "stock": 1, "baja": False}],
        "fuera": [{"codigo": "H-0001", "nombre": "Taladro de prueba", "persona": "Juan Maestro", "proyecto": "908", "proyectoNombre": "En obra",
                   "salida": "2026-01-01T10:00:00.000Z", "vence": "2026-01-08T10:00:00.000Z"}],
        "movimientos": []})), encoding="utf-8")
    # Un aviso al equipo de la campana (2026-12-28): en el teléfono se ve, pero no se marca leído
    (inter / "publicado" / "avisos").mkdir(parents=True, exist_ok=True)
    (inter / "publicado" / "avisos" / "otronav0001.json").write_text(json.dumps({
        "esquema": "quempin.intercambio/1", "herramienta": "portal", "tipo": "avisos-equipo", "generado": "2026-12-28T12:00:00.000Z",
        "datos": {"dispositivo": "otronav0001", "avisos": [{"id": "movil00001", "texto": "Aviso visto en el teléfono", "para": [],
                  "hasta": "2099-12-31", "importante": False, "activo": True, "t": "2026-12-28T12:00:00.000Z", "por": "NB"}]}}), encoding="utf-8")
    resumen_movil.armar(inter, raiz / "finanzas-quempin" / "portal" / "datos", contrasena=CONTRASENA)
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Silencioso, directory=str(raiz)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}"
    servidor.shutdown()


def _clave_b64():
    return base64.b64encode(candado.derivar_clave(CONTRASENA)).decode("ascii")


def _telefono(navegador, sitio, clave=True, usuario="LC", indice=None):
    """Un teléfono (390 × 844, táctil) sin showDirectoryPicker. indice(dict) cambia datos/indice.json al servirlo."""
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    ctx.add_init_script(SEMBRAR_CUENTA)
    semilla = {"quempin_usuario": usuario}
    if clave:
        semilla["quempin_viz_clave"] = _clave_b64()
    ctx.add_init_script("""(semilla => {
        Object.defineProperty(window, 'showDirectoryPicker', { value: undefined, configurable: true });
        if (window !== window.top) return;
        for (const [k, v] of Object.entries(semilla)) if (localStorage.getItem(k) === null) localStorage.setItem(k, v);
    })(%s)""" % json.dumps(semilla))
    if indice:
        def cambiar(ruta):
            r = ruta.fetch()
            ruta.fulfill(response=r, body=json.dumps(indice(r.json())))
        ctx.route("**/portal/datos/indice.json*", cambiar)
    pagina = ctx.new_page()
    errores = []
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    pagina.goto(sitio + "/finanzas-quempin/portal/")
    pagina.locator("#vistaInicio").wait_for()
    return pagina, errores


def _con_datos(pagina):
    pagina.wait_for_function("() => soloLectura() && rc.leido > 0")


def test_en_el_telefono_se_ve_la_semana_con_la_hora_del_resumen(navegador, sitio_movil):
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    franja = pagina.locator("#mvFranja")
    assert franja.is_visible() and franja.inner_text().startswith("Solo lectura · datos de las ")
    assert "viejo" not in (franja.get_attribute("class") or "")
    assert pagina.evaluate("document.documentElement.classList.contains('solo-lectura')")
    # La semana del Inicio (maqueta V4) también sale del resumen
    pagina.locator("#iniSemana .ini-sem-dia").first.wait_for()
    _menu(pagina, "Planificación semanal")
    pagina.locator("#plResumen .rc-kpi").first.wait_for()
    assert pagina.locator("#plVacio").is_hidden()
    assert pagina.locator("#plAgregar").is_hidden()
    pagina.wait_for_function("() => [...document.querySelectorAll('#vistaPlan .pl-chip')].length > 0 || /En obra/.test(document.getElementById('vistaPlan').textContent)")
    assert pagina.locator("#vistaPlan .pl-arr").count() == 0 or pagina.locator("#vistaPlan .pl-arr").first.is_hidden()
    assert errores == []


def test_en_el_telefono_no_se_cambia_nada(navegador, sitio_movil):
    """Lo que cambia algo se frena con un aviso, y la carpeta de mentira no deja escribir aunque algo se cuele."""
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    _menu(pagina, "Planificación semanal")
    pagina.locator("#plResumen .rc-kpi").first.wait_for()
    assert pagina.evaluate("plCambiar(plSemanaVista(), [], 'x')") is None
    _esperar_aviso(pagina, "Solo lectura")
    assert pagina.evaluate("planif.porGuardar.size") == 0
    assert pagina.locator("#plPop").is_hidden()
    assert pagina.evaluate("""async () => {
        const buzon = await rc.dir.getDirectoryHandle('buzon', { create: true });      // ya está: se entrega
        try { await buzon.getFileHandle('nuevo.json', { create: true }); return 'escribió'; } catch (e) { return e.name; }
    }""") == "NotAllowedError"
    assert pagina.evaluate("""async () => {
        const pub = await rc.dir.getDirectoryHandle('publicado');
        try { await (await pub.getFileHandle('requerimientos.json')).createWritable(); return 'escribió'; } catch (e) { return e.name; }
    }""") == "NotAllowedError"
    # No va lo que no sirve para leer
    assert pagina.evaluate("""async () => {
        const pub = await rc.dir.getDirectoryHandle('publicado');
        try { await pub.getFileHandle('precios-referencia.json'); return 'está'; } catch (e) { return e.name; }
    }""") == "NotFoundError"
    assert errores == []


def test_en_el_telefono_requerimientos_y_ejecucion_muestran_datos(navegador, sitio_movil):
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    _menu(pagina, "Requerimientos")
    pagina.locator("#vistaPlanilla").get_by_text("En obra").first.wait_for()
    assert pagina.locator("#pqNuevo").is_hidden()
    _menu(pagina, "Proyectos en ejecución")
    pagina.locator("#ejTarjetas .ej-tarjeta").first.wait_for()
    assert pagina.locator("#ejVacio").is_hidden()
    assert errores == []


def test_sin_la_clave_el_telefono_la_pide_en_la_franja(navegador, sitio_movil):
    pagina, errores = _telefono(navegador, sitio_movil, clave=False)
    entrar = pagina.locator("#mvEntrar")
    entrar.wait_for()
    assert pagina.locator("#mvTexto").inner_text() == "Escribe la contraseña del equipo para ver los datos"
    pagina.locator("#mvContrasena").fill("otra cosa")
    entrar.locator("button").click()
    _esperar_aviso(pagina, "Contraseña incorrecta")
    pagina.locator("#mvContrasena").fill(CONTRASENA.upper())       # como en los tableros: sin mayúsculas
    entrar.locator("button").click()
    _con_datos(pagina)
    assert entrar.is_hidden()
    assert pagina.evaluate("localStorage.getItem('quempin_viz_clave')") == _clave_b64()
    assert errores == []


def test_con_mas_de_2_horas_la_franja_se_pone_ambar(navegador, sitio_movil):
    from datetime import datetime, timedelta
    hace = (datetime.now().astimezone() - timedelta(hours=3)).isoformat(timespec="seconds")
    pagina, errores = _telefono(navegador, sitio_movil, indice=lambda i: dict(i, revisado=hace))
    _con_datos(pagina)
    franja = pagina.locator("#mvFranja")
    assert "viejo" in franja.get_attribute("class")
    assert franja.inner_text().endswith("(hace 3 h)")
    assert errores == []


def test_en_el_telefono_no_aparece_lo_que_no_funciona_y_quedan_las_calculadoras(navegador, sitio_movil):
    """Maqueta M3 (2026-11-18): el mismo Inicio, con las calculadoras (pedido del usuario). Después de verlo en el iPhone
    pidió que lo que no se puede hacer en el teléfono ni siquiera aparezca: Subir y lo de Sistema QUEMPIN no están en
    el Inicio, ni en el menú, ni en el buscador. Rendiciones sí (2026-12-04): se envía por SharePoint con la cuenta."""
    pagina, errores = _telefono(navegador, sitio_movil)
    fuera = ["cotizacion", "orden-compra", "subir-cc"]
    herr = pagina.locator("#iniAreas .ini-item").evaluate_all("bs => bs.map((b) => b.dataset.herr)")
    assert herr and not set(fuera) & set(herr)
    assert {"planificacion", "ejecucion", "planilla", "centro-costos", "rendiciones"} <= set(herr)
    calcular = pagina.locator('#iniAreas .ini-area[data-grupo="calcular"] .ini-item')
    assert calcular.count() == 4
    menu = pagina.locator("#menuLista [data-herr]").evaluate_all("bs => bs.map((b) => b.dataset.herr)")
    assert menu and not set(fuera) & set(menu)
    assert not [x for x in pagina.evaluate("indiceBusqueda().map((x) => x.titulo)") if x in ("Subir documentos", "Emitir cotización", "Orden de compra")]
    assert "Rendiciones" in pagina.evaluate("indiceBusqueda().map((x) => x.titulo)")
    pagina.locator('#iniAreas .ini-item[data-herr="hidrogeno"]').click()
    pagina.wait_for_function("() => estado.pestanas.some((p) => p.herr === 'hidrogeno')")
    assert errores == []


def test_en_el_telefono_no_hay_ni_una_opcion_de_cambiar(navegador, sitio_movil):
    """Lo que se ve en cada vista, sin botones, campos ni casillas que cambien algo; un requerimiento y un gasto se abren
    para mirarlos, sin poder tocar sus campos ni guardar."""
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    visibles = """(sel) => [...document.querySelectorAll(sel)].filter((e) => e.getClientRects().length).map((e) =>
        (e.textContent || e.placeholder || e.getAttribute('aria-label') || '').trim())"""
    _menu(pagina, "Planificación semanal")
    pagina.locator("#plResumen .rc-kpi").first.wait_for()
    for v in ("personal", "general", "proyecto"):
        pagina.locator(f'.pl-vista[data-vista="{v}"]').click()
        assert pagina.evaluate(visibles, "#vistaPlan :is(.pl-agregar-pie, .pl-pausar, .pl-quitar, .pl-mas, .pl-arr)") == [], v
        assert pagina.evaluate("() => [...document.querySelectorAll('#vistaPlan .pl-celda, #vistaPlan .pl-cuadro')].every((e) => getComputedStyle(e).pointerEvents === 'none')")
    _menu(pagina, "Proyectos en ejecución")
    pagina.locator("#ejTarjetas .ej-tarjeta").first.click()
    pagina.locator("#ejProyecto .ej-kpis").wait_for()
    assert pagina.evaluate(visibles, "#vistaEjecucion :is(input:not([type=search]):not(#ejMios):not(#ejConDatos), textarea, form)") == []
    textos = pagina.evaluate(visibles, "#vistaEjecucion button")
    for t in ("Agregar gasto o cotización", "Pegar una cotización", "Subir documentos", "Registrar avance", "Corregir",
              "Anotar", "Agregar", "Traerlos", "Marcar «Cerrado»", "Crear su ficha en «Ingresar avance»"):
        assert t not in textos, t
    _menu(pagina, "Requerimientos")
    pagina.locator("#vistaPlanilla").get_by_text("En obra").first.click()
    dlg = pagina.locator("#dlgPlanilla")
    dlg.wait_for()
    assert dlg.locator("#pqTitulo").input_value() == "En obra" and dlg.locator("#pqTitulo").is_disabled()
    assert dlg.locator("#pqGuardar").is_hidden() and dlg.locator("#pqX").is_visible()
    assert errores == []


def test_en_el_telefono_meses_y_panol_solo_se_miran(navegador, sitio_movil):
    """Revisión 2026-12-17 (vuelta 6): las vistas nuevas tampoco muestran en el teléfono lo que no funciona. En «Meses», los
    proyectos «Sin mes» son solo su nombre (no un botón que no hace nada) y las casillas no se tocan; en el Pañol se mira la
    lista y la ficha de cada cosa, que no tiene nada que cambie datos."""
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    _menu(pagina, "Planificación semanal")
    pagina.locator("#plResumen .rc-kpi").first.wait_for()
    pagina.locator('#plVistas .pl-vista[data-vista="meses"]').click()
    pagina.locator("#plMeses .pm-sinmes .pm-sm").first.wait_for()
    assert pagina.locator("#plMeses .pm-sinmes button:not(.info-i)").count() == 0
    assert pagina.locator("#plMeses .pm-sinmes .pm-sm[draggable=true]").count() == 0
    assert pagina.evaluate("() => [...document.querySelectorAll('#plMeses .pl-celda')].every((e) => getComputedStyle(e).pointerEvents === 'none')")
    assert pagina.locator("#plAgregar").is_hidden()
    _menu(pagina, "Pañol")
    pagina.locator("#pnCuerpo .pn-abre").first.wait_for()
    visibles = """(sel) => [...document.querySelectorAll(sel)].filter((e) => e.getClientRects().length).map((e) => e.className || e.id)"""
    assert pagina.evaluate(visibles, "#vistaPanol :is(input:not([type=search]), textarea, select, form)") == []
    # El buzón del Pañol: una línea, y cómo se registra en su ⓘ (sin párrafos que expliquen)
    assert pagina.locator(".pn-buzon .info-i").count() == 1
    pagina.locator("#pnCuerpo .pn-abre").first.click()
    dlg = pagina.locator("#dlgPanol")
    dlg.wait_for(state="visible")
    assert pagina.evaluate(visibles, "#dlgPanol :is(input, textarea)") == []
    pagina.keyboard.press("Escape")
    dlg.wait_for(state="hidden")
    assert errores == []
    pagina.context.close()


def test_en_el_computador_con_la_carpeta_no_se_usa_el_resumen(navegador, sitio_movil):
    """Con showDirectoryPicker y sin la clave recordada no se baja nada: se ve lo de siempre («conecta la carpeta»)."""
    ctx = navegador.new_context(viewport={"width": 1280, "height": 860})
    ctx.add_init_script(SEMBRAR_CUENTA)
    pedidos = []
    ctx.on("request", lambda r: pedidos.append(r.url))
    pagina = ctx.new_page()
    pagina.goto(sitio_movil + "/finanzas-quempin/portal/")
    pagina.wait_for_function("() => rc.sinDatos === 'conectar'")
    assert not any("/portal/datos/" in u for u in pedidos)
    assert pagina.locator("#mvFranja").is_hidden() and not pagina.evaluate("soloLectura()")
    ctx.close()


def test_en_safari_de_iphone_tambien(navegador, sitio_movil):
    """Pedido del usuario (2026-11-18): que se vea también en Safari del iPhone. Safari no tiene showDirectoryPicker:
    usa el mismo resumen. Con WebKit de Playwright (py -3.14 -m playwright install webkit) y un iPhone 13 emulado; sin
    WebKit instalado (el CI) se salta."""
    p = navegador.qpn_playwright          # un solo Playwright por hilo: el que abrió Chromium
    try:
        nav = p.webkit.launch()
    except Exception as error:
        pytest.skip(f"no está WebKit: {error}")
    try:
        ctx = nav.new_context(**p.devices["iPhone 13"])
        ctx.add_init_script(SEMBRAR_CUENTA)
        pagina = ctx.new_page()
        errores = []
        pagina.on("pageerror", lambda e: errores.append(str(e)))
        pagina.goto(sitio_movil + "/finanzas-quempin/portal/")
        assert pagina.evaluate("typeof showDirectoryPicker") == "undefined"
        pagina.locator("#mvEntrar").wait_for()
        pagina.locator("#mvContrasena").fill(CONTRASENA)
        pagina.locator("#mvEntrar button").click()
        pagina.wait_for_function("() => soloLectura() && rc.leido > 0", timeout=60000)
        assert pagina.locator("#mvTexto").inner_text().startswith("Solo lectura · datos de las ")
        pagina.evaluate("abrir('planilla')")
        pagina.locator("#vistaPlanilla").get_by_text("En obra").first.wait_for()
        pagina.evaluate("abrir('ejecucion')")
        pagina.locator("#ejTarjetas .ej-tarjeta").first.wait_for()
        assert errores == []
    finally:
        nav.close()


def test_en_el_telefono_las_herramientas_no_muestran_lo_que_guarda_por_la_carpeta(navegador, sitio_movil):
    """«Ingresar datos» del Análisis Financiero, «Qué buscamos» de Oportunidades y «Exportar a un proyecto» del Cotizador
    guardan por la carpeta del equipo: en el teléfono la hoja que el Portal pone en cada herramienta los esconde. Los
    selectores existen en cada plantilla (si una cambia, esto avisa)."""
    for plantilla, pieza in (("Sistema Analisis Financiero", 'id="tabBtnIngreso"'),
                             ("Sistema Intercambio", 'data-tab="tabBuscamos"'),
                             ("Cotizador Historico", 'id="btnLlevarProyecto"')):
        assert pieza in (RAIZ / plantilla / "Visualizador Web" / "template.html").read_text(encoding="utf-8"), plantilla
    pagina, errores = _telefono(navegador, sitio_movil)
    estilo = pagina.evaluate("ESTILO_INCRUSTADO")
    for sel in ("#tabBtnIngreso", '[data-tab="tabBuscamos"]', "#btnLlevarProyecto"):
        assert "html[data-portal-solo-ver] " + sel in estilo
    pagina.evaluate("abrir('analisis')")
    pagina.wait_for_function("""() => { const p = estado.pestanas.find((x) => x.herr === 'analisis');
        const d = p && p.marco && p.marco.contentDocument; return !!(d && d.documentElement && d.documentElement.hasAttribute('data-portal-solo-ver')); }""")
    assert pagina.evaluate("""() => { const d = estado.pestanas.find((x) => x.herr === 'analisis').marco.contentDocument;
        return d.getElementById('tabBtnIngreso') ? getComputedStyle(d.getElementById('tabBtnIngreso')).display : 'none'; }""") == "none"
    assert errores == []


# ---- Rendiciones desde el teléfono, por SharePoint (2026-12-04, pedido del usuario) --------------------------------
GRAPH_ESCRIBIR = "https://graph.microsoft.com/Files.ReadWrite.All"
CARPETA_GRAPH = "/v1.0/drives/b!7n6BO-PLyEaoaZ05I5CSF6_hie4BPYlGoCU0USOuR0AVuWARVcwLSrt9w9nXe4D_/items/01CGY7XW7WDKXXLGCVVFAJOTULSKN2NQG5:/"


def _graph_de_mentira(pagina, con_permiso=True):
    """Responde por Graph: anota cada archivo que el Portal sube (ruta dentro de Intercambio → bytes), en orden."""
    from urllib.parse import unquote, urlparse
    subidos = []

    def graph(route):
        if route.request.method == "OPTIONS":
            route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization, Content-Type", "Access-Control-Allow-Methods": "PUT, GET"})
            return
        u = urlparse(route.request.url)
        assert route.request.method == "PUT" and u.path.startswith(CARPETA_GRAPH) and u.path.endswith(":/content"), route.request.url
        assert "conflictBehavior=fail" in u.query
        assert route.request.headers.get("authorization") == "Bearer tok-de-mentira"
        subidos.append((unquote(u.path[len(CARPETA_GRAPH):-len(":/content")]), route.request.post_data_buffer))
        route.fulfill(status=201, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{"id": "nuevo"}')
    pagina.route("https://graph.microsoft.com/**", graph)
    if con_permiso:
        pagina.evaluate("""s => sessionStorage.setItem('quempin_cuenta_acceso', JSON.stringify({ scope: s, token: 'tok-de-mentira', vence: Date.now() + 3600e3 }))""", GRAPH_ESCRIBIR)
    return subidos


def test_en_el_telefono_la_rendicion_se_envia_por_sharepoint(navegador, sitio_movil):
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    subidos = _graph_de_mentira(pagina)
    _rd_librerias(pagina)
    # Rendiciones aparece en el teléfono (antes pedía un computador con la carpeta)
    assert pagina.evaluate("!iniApagada(HERR.get('rendiciones')) && iniApagada(HERR.get('subir-cc')) !== ''")
    _menu(pagina, "Rendiciones")
    pagina.wait_for_function("() => document.querySelectorAll('#rdProyectos option').length >= 2")
    assert pagina.evaluate("rdModo()") == "sharepoint"
    assert pagina.locator("#rdCamara").count() == 1 and pagina.locator(".rd-camara").is_visible()
    _rd_subir(pagina, [RD_BOLETA], ["boleta.png"])
    fila = pagina.locator("#rdFilas > tr").first
    fila.locator('[data-campo="proyecto"]').fill("280")
    fila.locator('[data-campo="proyecto"]').press("Tab")
    pagina.locator("#rdDeudor").fill("Persona de Ejemplo")
    assert pagina.locator("#rdPermiso").is_hidden()
    assert "SharePoint" in pagina.locator("#rdNotaEnviar").inner_text()
    enviar = pagina.locator("#rdEnviar")
    enviar.click()
    if enviar.inner_text().startswith("Enviar igual"):
        enviar.click()
    dlg = pagina.locator("#dlgRdCorreo")
    dlg.wait_for(state="visible")
    dlg.get_by_role("button", name="Enviar", exact=True).click()
    pagina.locator("#rdEnvios .sc-pill", has_text="En camino").wait_for()
    assert enviar.inner_text() == "Rendición enviada"
    _esperar_aviso(pagina, "Rendición enviada por SharePoint")
    rutas = [r for r, _ in subidos]
    # Primero los adjuntos (la boleta y el PDF de la rendición), al final el mensaje: el procesador espera los adjuntos
    assert len(rutas) == 3 and rutas[-1].startswith("buzon/") and rutas[-1].endswith(".json") and "_portal_documento-cc_" in rutas[-1]
    msg = json.loads(subidos[-1][1])
    assert msg["tipo"] == "documento-cc" and msg["carpeta"] == "280. Obra de ejemplo" and msg["origen"]["usuario"] == "LC"
    [arch] = msg["archivos"]
    adjuntos = dict(subidos[:-1])
    boleta = adjuntos["buzon/adjuntos/" + msg["id"] + "/" + arch["nombre"]]
    assert len(boleta) == arch["bytes"]
    import hashlib
    assert hashlib.sha256(boleta).hexdigest() == arch["sha256"]
    pdf = adjuntos["buzon/adjuntos/" + msg["id"] + "/" + msg["rendicion"]["pdf"]["nombre"]]
    assert len(pdf) == msg["rendicion"]["pdf"]["bytes"]
    assert errores == []
    pagina.context.close()


def test_en_el_telefono_sin_permiso_pide_el_de_microsoft(navegador, sitio_movil):
    pagina, errores = _telefono(navegador, sitio_movil)
    _con_datos(pagina)
    _graph_de_mentira(pagina, con_permiso=False)
    _rd_librerias(pagina)
    ida = []
    pagina.route("https://login.microsoftonline.com/**", lambda r: (ida.append(r.request.url), r.fulfill(status=200, body="ok")))
    _menu(pagina, "Rendiciones")
    _rd_subir(pagina, [RD_BOLETA], ["boleta.png"])
    pagina.wait_for_function("() => rd.permiso === 'falta'")
    assert pagina.locator("#rdEnviar").is_disabled() and pagina.locator("#rdPermiso").is_visible()
    assert "permiso de Microsoft" in pagina.locator("#rdNotaEnviar").inner_text()
    pagina.locator("#rdPermiso").click()
    pagina.wait_for_function("() => true")
    pagina.wait_for_url("https://login.microsoftonline.com/**")
    assert ida and "Files.ReadWrite.All" in ida[0].replace("%2F", "/").replace("%3A", ":")
    assert errores == []
    pagina.context.close()


def test_en_el_telefono_la_campana_muestra_los_avisos_sin_marcarlos(navegador, sitio_movil):
    pagina, errores = _telefono(navegador, sitio_movil)
    pagina.wait_for_function("nt.lista.some((n) => n.id === 'aviso:movil00001')")
    assert pagina.locator("#btnNotif").is_visible()
    pagina.locator("#btnNotif").click()
    panel = pagina.locator("#ntPanel")
    assert "Aviso visto en el teléfono" in panel.inner_text()
    # Solo se mira: ni «Marcar todo leído» ni «+ Aviso al equipo», y tocarlo no lo marca
    assert pagina.locator("#ntTodo").is_hidden() and pagina.locator("#ntNuevo").is_hidden()
    panel.locator(".nt-item.equipo .nt-ir").click()
    assert pagina.evaluate("ntLeida('aviso:movil00001', 'LC')") is False
    assert not errores
    pagina.context.close()
