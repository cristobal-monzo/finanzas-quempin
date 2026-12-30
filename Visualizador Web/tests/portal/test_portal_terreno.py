# -*- coding: utf-8 -*-
"""Portal QUEMPIN: la Pauta de terreno (2026-12-30), los avances de la app de terreno (publicado/terreno.json), y su
oficina (la web de la app, en un marco). Con los datos de ejemplo del documento de la integración, que son los del esquema."""
import copy
from datetime import timedelta

from portal_comun import *  # noqa: F401,F403

EJEMPLO = json.loads((RAIZ / "Sistema Intercambio" / "esquemas" / "ejemplos" / "publicaciones" / "terreno" / "valido-1.json")
                     .read_text(encoding="utf-8"))["datos"]
OFICINA = "https://enlafase.github.io/pauta-terreno-quempin/oficina/"
CAPTURAS = os.environ.get("QUEMPIN_CAPTURAS")


def _foto(pagina, nombre):
    if CAPTURAS:
        pagina.screenshot(path=f"{CAPTURAS}/{nombre}.png")


def _oficina_de_mentira(pagina):
    """La web de la app, que es de otro sitio: aquí, una página con un campo."""
    pagina.context.route(OFICINA + "**", lambda r: r.fulfill(content_type="text/html", body="<!doctype html><title>Oficina</title><h1>Oficina</h1><input id='x'>"))


def _marco(pagina):
    pagina.wait_for_function("() => document.querySelector('#terOficina iframe')")
    marco = pagina.locator("#terOficina iframe").element_handle().content_frame()
    marco.locator("#x").wait_for()
    return marco


def _terreno(navegador, sitio, datos=EJEMPLO, **kw):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC", **kw)
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/terreno.json": _sobre("procesador", datos)})
    _menu(pagina, "Pauta de terreno")
    pagina.wait_for_function("() => document.querySelectorAll('#terCuerpo .pn-fila').length >= 1")
    return pagina, errores


def _filas(pagina):
    return pagina.evaluate("() => [...document.querySelectorAll('#terCuerpo .pn-fila')].map((f) => f.dataset.clave)")


def test_las_cifras_filtran_y_los_ciclos_van_juntos(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    kpis = pagina.evaluate("() => [...document.querySelectorAll('#terCuerpo .pn-kpi')].map((k) => k.innerText.replace(/\\s+/g, ' '))")
    assert kpis == ["1 En terreno", "1 Por revisar", "0 Listas para informe", "0 Entregadas sin factura", "3 Todas"]
    # Parte en «Por revisar», porque hay una
    assert _filas(pagina) == ["req:9003"]
    fila = pagina.locator("#terCuerpo .pn-fila").inner_text()
    assert "3 de 5 tareas" in fila and "1 por corregir" in fila and "EJ-9003" in fila and "60%" in fila
    pagina.locator("#terCuerpo .pn-kpi[data-filtro='']").click()
    assert len(_filas(pagina)) == 3
    grupo = pagina.locator("#terCuerpo .ter-contrato")
    assert grupo.count() == 1 and "Mantención de marmitas" in grupo.locator("h3").inner_text() and "2 ciclos" in grupo.locator("h3").inner_text()
    assert grupo.locator(".pn-fila strong").all_inner_texts() == ["Marzo 2027", "Diciembre 2026"]
    _foto(pagina, "vista")
    assert not errores
    pagina.context.close()


def test_buscar_por_ciclo_lugar_y_numero_de_documento(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    pagina.locator("#terCuerpo .pn-kpi[data-filtro='']").click()
    for texto_, claves in (("marzo", ["pau:9010-2027-03-c3d4"]), ("ciudad inventada", ["req:9003"]), ("EJ-9010-12", ["pau:9010-2026-12-a1b2"]),
                           ("n9003", ["req:9003"]), ("nada de esto", [])):
        pagina.locator("#terBuscar").fill(texto_)
        assert _filas(pagina) == claves, texto_
    assert not errores
    pagina.context.close()


def test_el_detalle_dice_quien_falta_por_reportar_y_abre_ese_proyecto(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    pagina.locator("#terCuerpo .pn-fila").click()
    dlg = pagina.locator("#dlgTerreno[open]")
    dlg.wait_for()
    dias = dlg.locator(".pn-hist li").all_inner_texts()
    assert "Falta el reporte de Ejemplo" in dias[0] and "29" in dias[0] and "Todos reportaron" in dias[1]
    a = pagina.locator("#dlgTerAbrir")
    assert a.get_attribute("href") == OFICINA + "#/p/req%3A9003"      # el «:» va codificado
    assert "↗" not in a.inner_text() and a.get_attribute("rel") == "noopener" and a.get_attribute("target") == "_blank"
    _foto(pagina, "detalle")
    assert not errores
    pagina.context.close()


def test_la_oficina_se_trabaja_dentro_y_no_se_pierde_al_cambiar(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    _oficina_de_mentira(pagina)
    assert pagina.locator("#terOficina iframe").count() == 0 and not pagina.locator("#terAbrir").is_visible()    # no se carga sin pedirla
    pagina.locator("#terModos button[data-modo='oficina']").click()
    marco = _marco(pagina)
    assert marco.url == OFICINA and pagina.locator("#terAbrir").is_visible() and not pagina.locator("#terCuerpo").is_visible()
    alto = pagina.evaluate("() => { const v = document.getElementById('vistaTerreno'); return [document.querySelector('#terOficina iframe').clientHeight, v.scrollHeight, v.clientHeight]; }")
    assert alto[0] > alto[2] * 0.75 and alto[1] <= alto[2]
    assert not pagina.evaluate("() => adPortalOcupado()")
    marco.locator("#x").click()
    marco.locator("#x").fill("a medias")
    pagina.wait_for_function("() => ter.tocada")
    _foto(pagina, "oficina")
    # Ir a otra vista y volver, y abrir una pauta desde su detalle: la misma página, con lo escrito
    _menu(pagina, "Pañol")
    _menu(pagina, "Pauta de terreno")
    assert pagina.locator("#terOficina iframe").is_visible()
    pagina.locator("#terModos button[data-modo='avances']").click()
    assert pagina.evaluate("() => adPortalOcupado()")               # el Portal no se recarga solo
    pagina.locator("#terCuerpo .pn-fila").click()
    pagina.locator("#dlgTerAbrir").click()
    pagina.locator("#dlgTerreno").wait_for(state="hidden")
    pagina.wait_for_function("() => document.querySelector('#terOficina iframe').src.endsWith('#/p/req%3A9003')")
    marco.wait_for_function("() => location.hash === '#/p/req%3A9003'")
    assert marco.locator("#x").input_value() == "a medias"
    assert not errores
    pagina.context.close()


def test_un_enlace_compartido_abre_esa_pauta_una_vez(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    _oficina_de_mentira(pagina)
    ir = "(h) => { history.replaceState(null, '', h); location.reload(); }"
    with pagina.expect_navigation():
        pagina.evaluate(ir, "#/terreno/p/pau%3A9010-2027-03-c3d4")
    assert _marco(pagina).url == OFICINA + "#/p/pau%3A9010-2027-03-c3d4"
    assert pagina.url.endswith("#/terreno")
    # Al recargar no se vuelve a abrir, y una clave rara no llega a la oficina
    for hash_ in ("#/terreno", "#/terreno/p/javascript%3Ax", "#/terreno/p/%E0%A4%A"):
        with pagina.expect_navigation():
            pagina.evaluate(ir, hash_)
        pagina.wait_for_function("() => document.readyState === 'complete' && document.querySelector('#vistaTerreno')?.hidden === false")
        assert pagina.locator("#terOficina iframe").count() == 0, hash_
    assert not errores
    pagina.context.close()


def test_el_boton_mas_abre_nuevo_proyecto_en_la_oficina(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    _oficina_de_mentira(pagina)
    mas = pagina.get_by_role("button", name="Nueva pauta", exact=True)
    _foto(pagina, "mas")
    mas.click()
    marco = _marco(pagina)
    assert marco.url == OFICINA + "#/nuevo" and pagina.locator("#terModos button[data-modo='oficina']").get_attribute("aria-pressed") == "true"
    # Con la oficina ya abierta en otra parte, cambia solo el «#»: no se recarga
    marco.locator("#x").fill("a medias")
    marco.evaluate("() => { location.hash = '#/p/otra'; }")
    mas.click()
    marco.wait_for_function("() => location.hash === '#/nuevo'")
    assert marco.locator("#x").input_value() == "a medias"
    assert not errores
    pagina.context.close()


def test_la_oficina_que_saluda_se_ve_como_parte_del_portal(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    _oficina_de_mentira(pagina)
    pagina.locator("#terModos button[data-modo='oficina']").click()
    marco = _marco(pagina)
    borde = "() => getComputedStyle(document.querySelector('#terOficina iframe')).borderTopWidth"
    assert pagina.evaluate(borde) == "1px" and pagina.locator("#terNuevo").is_visible()      # sin saludo, como antes
    marco.evaluate("() => { window.dicho = []; addEventListener('message', (e) => dicho.push(e.data)); parent.postMessage({ tipo: 'quempin-marco', que: 'hola' }, '*'); }")
    marco.wait_for_function("() => dicho.length === 1")
    tema = marco.evaluate("() => dicho[0].tema")
    assert tema in ("light", "dark") and pagina.evaluate(borde) == "0px" and not pagina.locator("#terNuevo").is_visible()
    pagina.locator("#btnTema").click()
    marco.wait_for_function("(t) => dicho.at(-1).tema !== t", arg=tema)
    # Con una ventana abierta adentro se oscurece lo de afuera, sin tapar el marco ni quitar los clics
    marco.evaluate("() => parent.postMessage({ tipo: 'quempin-marco', que: 'velo', abierto: true }, '*')")
    pagina.locator("#terVelo").wait_for(state="visible")
    assert "evenodd" in pagina.evaluate("() => document.getElementById('terVelo').style.clipPath")
    pagina.locator("#terModos button[data-modo='avances']").click()
    assert not pagina.locator("#terVelo").is_visible()
    # Otro marco no cambia nada
    pagina.evaluate("() => { const f = document.createElement('iframe'); f.srcdoc = `<script>parent.postMessage({ tipo: 'quempin-marco', que: 'velo', abierto: true }, '*')<\\/script>`; document.body.append(f); }")
    pagina.wait_for_timeout(300)
    assert not pagina.locator("#terVelo").is_visible()
    assert not errores
    pagina.context.close()


PREGUNTA = "(c) => { if (!window.dicho) addEventListener('message', (e) => dicho.push(e.data)); window.dicho = []; parent.postMessage({ tipo: 'quempin-identidad', correo: c }, '*'); }"


def test_la_oficina_recibe_la_cuenta_del_portal_y_nadie_mas(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    _oficina_de_mentira(pagina)
    pagina.locator("#terModos button[data-modo='oficina']").click()
    marco = _marco(pagina)
    correo = pagina.evaluate("() => QuempinCuenta.actual().correo")
    pagina.evaluate("""(correo) => {
        const b = (x) => btoa(JSON.stringify(x)).replace(/=+$/, '');
        window.comprobante = [b({ alg: 'RS256' }), b({ preferred_username: correo, exp: Date.now() / 1000 + 3600 }), 'firma'].join('.');
        sessionStorage.setItem('quempin_cuenta_identidad', JSON.stringify({ token: comprobante, vence: Date.now() + 3600000 }));
    }""", correo)
    marco.evaluate(PREGUNTA, "otra@ejemplo.cl")
    marco.wait_for_function("() => dicho.length === 2")
    assert marco.evaluate("() => dicho.map((d) => d.estado)") == ["esperando", "ok"]
    assert marco.evaluate("() => dicho[1].token") == pagina.evaluate("() => comprobante")
    # Con la sesión de la misma cuenta no hace falta el comprobante
    marco.evaluate(PREGUNTA, correo)
    marco.wait_for_function("() => dicho.length === 1")
    assert marco.evaluate("() => dicho[0]") == {"tipo": "quempin-identidad", "estado": "misma"}
    # Otro marco, aunque pregunte lo mismo, no recibe nada
    pagina.evaluate("() => { const f = document.createElement('iframe'); f.id = 'ajeno'; f.srcdoc = '<p>x'; document.body.append(f); }")
    pagina.wait_for_function("() => document.querySelector('#ajeno').contentDocument.querySelector('p')")
    ajeno = pagina.locator("#ajeno").element_handle().content_frame()
    ajeno.evaluate(PREGUNTA, "")
    pagina.wait_for_timeout(400)
    assert not [d for d in ajeno.evaluate("() => dicho") if d.get("tipo") == "quempin-identidad"]
    assert not errores
    pagina.context.close()


def test_sin_comprobante_va_a_microsoft_una_vez_y_vuelve_a_la_oficina(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio)
    _oficina_de_mentira(pagina)
    pagina.evaluate("() => { window.idas = 0; accEntrar = () => { idas++; }; }")
    pagina.locator("#terCuerpo .pn-fila").click()
    pagina.locator("#dlgTerAbrir").click()
    marco = _marco(pagina)
    marco.evaluate(PREGUNTA, "")
    pagina.wait_for_function("() => idas === 1")
    # La vuelta: el Portal se recarga en «Terreno» y abre la oficina en la misma pauta
    pagina.reload()
    marco = _marco(pagina)
    assert marco.url == OFICINA + "#/p/req%3A9003"
    pagina.evaluate("() => { window.idas = 0; accEntrar = () => { idas++; }; }")
    marco.evaluate(PREGUNTA, "")
    marco.wait_for_function("() => dicho.length === 2")
    assert marco.evaluate("() => dicho[1].estado") == "sin" and marco.evaluate("() => dicho[1].mensaje")
    assert pagina.evaluate("() => idas") == 0
    assert not errores
    pagina.context.close()


def test_en_la_nube_el_puente_pasa_la_cuenta_solo_entre_la_nube_y_la_oficina(navegador):
    puente = (PORTAL.parent / "terreno-puente.html").read_text(encoding="utf-8")
    js = (PORTAL.parent / "js" / "terreno.js").read_text(encoding="utf-8")
    nube = re.search(r"TER_NUBE = '([^']+)'", js).group(1)
    url = re.search(r"TER_PUENTE = '([^']+)'", js).group(1)
    assert f"NUBE = '{nube}'" in puente and f"OFICINA = '{OFICINA}'" in puente
    contexto = navegador.new_context()
    contexto.route(url + "*", lambda r: r.fulfill(content_type="text/html", body=puente))
    contexto.route(OFICINA + "**", lambda r: r.fulfill(content_type="text/html", body="<h1 id='x'>Oficina</h1>"))
    portal = "<iframe id='f' src='%s#/p/req%%3A1'></iframe><script>window.dicho=[];addEventListener('message',(e)=>dicho.push([e.origin,e.data]))</script>" % url
    for sitio_, llega in ((nube, True), ("https://ajeno.ejemplo.cl", False)):
        contexto.route(sitio_ + "/**", lambda r: r.fulfill(content_type="text/html", body=portal))
        pagina = contexto.new_page()
        pagina.goto(sitio_ + "/")
        oficina = pagina.frame_locator("#f").frame_locator("#oficina")
        oficina.locator("#x").wait_for()
        marco = next(f for f in pagina.frames if f.url.startswith(OFICINA))
        assert marco.url == OFICINA + "#/p/req%3A1"
        marco.evaluate("() => { window.dicho = []; addEventListener('message', (e) => dicho.push(e.data)); parent.postMessage({ tipo: 'quempin-identidad', correo: '' }, '*'); }")
        pagina.evaluate("() => document.getElementById('f').contentWindow.postMessage({ tipo: 'quempin-identidad', estado: 'ok', token: 't' }, '*')")
        if llega:
            marco.wait_for_function("() => dicho.length === 1")
            pagina.wait_for_function("() => dicho.length === 1")
            assert pagina.evaluate("() => dicho[0][0]") == url.split("/finanzas")[0] and marco.evaluate("() => dicho[0].token") == "t"
            marco.evaluate("() => { window.viva = true; }")
            pagina.evaluate("(u) => { document.getElementById('f').src = u; }", url + "#/nuevo")
            marco.wait_for_function("() => location.hash === '#/nuevo'")
            assert marco.evaluate("() => viva")                    # no se recargó
        else:
            pagina.wait_for_timeout(400)
            assert pagina.evaluate("() => dicho") == [] and marco.evaluate("() => dicho") == []
    contexto.close()


def test_los_textos_se_pintan_como_texto_y_una_direccion_rara_no_se_enlaza(navegador, sitio):
    datos = copy.deepcopy(EJEMPLO)
    datos["url"] = "http://otro.ejemplo/"
    datos["proyectos"][2].update(titulo="<img src=x onerror=alert(1)>", lugar="<b>x</b>")
    pagina, errores = _terreno(navegador, sitio, datos)
    assert pagina.locator("#terCuerpo img").count() == 0 and "<img" in pagina.locator("#terCuerpo .pn-fila").inner_text()
    assert pagina.locator("#terAbrir").get_attribute("href") == OFICINA
    assert not errores
    pagina.context.close()


def test_sin_datos_el_portal_carga_y_lo_dice(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    _menu(pagina, "Pauta de terreno")
    pagina.wait_for_function("() => /Todavía no hay datos de terreno/.test(document.getElementById('terCuerpo').innerText)")
    assert not errores
    pagina.context.close()


def test_una_app_sin_pautas_publicadas_no_rompe_la_vista(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/terreno.json": _sobre("procesador", {**EJEMPLO, "proyectos": []})})
    _menu(pagina, "Pauta de terreno")
    pagina.wait_for_function("() => /todavía no tiene pautas publicadas/.test(document.getElementById('terCuerpo').innerText)")
    assert _filas(pagina) == []
    _oficina_de_mentira(pagina)
    pagina.locator("#terCuerpo").get_by_role("button", name="Ingresar una pauta").click()
    assert _marco(pagina).url == OFICINA + "#/nuevo" and not errores
    pagina.context.close()


def test_cabe_en_el_telefono_y_en_oscuro(navegador, sitio):
    pagina, errores = _terreno(navegador, sitio, ancho=390, alto=844)
    pagina.locator("#terCuerpo .pn-kpi[data-filtro='']").click()
    ancho = pagina.evaluate("() => { const v = document.getElementById('vistaTerreno'); return [v.scrollWidth, v.clientWidth]; }")
    assert ancho[0] <= ancho[1]
    pagina.evaluate("() => { document.documentElement.dataset.theme = 'dark'; }")
    _foto(pagina, "telefono-oscuro")
    _oficina_de_mentira(pagina)
    pagina.locator("#terModos button[data-modo='oficina']").click()
    _marco(pagina)
    ancho = pagina.evaluate("() => { const v = document.getElementById('vistaTerreno'); return [v.scrollWidth, v.clientWidth, document.querySelector('#terOficina iframe').offsetWidth]; }")
    assert ancho[0] <= ancho[1] and ancho[2] == ancho[1]
    _foto(pagina, "telefono-oficina")
    assert not errores
    pagina.context.close()


# ---- En la página del proyecto ----

def _de_908(archivos, contrato=False):
    datos = copy.deepcopy(EJEMPLO)
    if contrato:
        a, b = datos["proyectos"][:2]
        viejo = copy.deepcopy(a)
        viejo.update(clave="pau:9010-2026-09-e5f6", ciclo="Septiembre 2026", mes="2026-09")
        datos["proyectos"] = [viejo, a, b]
    for p in datos["proyectos"]:
        p["req"] = "908" if contrato or p["clave"] == "req:9003" else "777"
    archivos["publicado/terreno.json"] = _sobre("procesador", datos)


def test_la_pagina_del_proyecto_muestra_su_avance_de_terreno(navegador, sitio):
    pagina, errores = _ejecucion_con_datos(navegador, sitio, proyecto="req-908", cambiar=_de_908)
    filas = pagina.locator("#ejSecTerreno .pn-fila")
    filas.first.wait_for()
    assert filas.count() == 1 and "3 de 5 tareas" in filas.first.inner_text()
    assert "60 % (3 de 5 tareas)" in pagina.locator(".ej-av-terreno").inner_text()
    filas.first.click()
    pagina.locator("#dlgTerreno[open]").wait_for()
    assert not errores
    pagina.context.close()


def test_en_un_contrato_se_ven_los_ciclos_abiertos_y_el_ultimo_cerrado(navegador, sitio):
    pagina, errores = _ejecucion_con_datos(navegador, sitio, proyecto="req-908", cambiar=lambda a: _de_908(a, contrato=True))
    pagina.locator("#ejSecTerreno .pn-fila").first.wait_for()
    assert pagina.locator("#ejSecTerreno .pn-fila strong").all_inner_texts() == ["Marzo 2027", "Diciembre 2026"]
    assert pagina.locator(".ej-av-terreno").count() == 0        # un ciclo no es el avance del contrato
    assert not errores
    pagina.context.close()


# ---- Las jornadas en la Planificación semanal ----

def test_la_planificacion_compara_lo_planificado_con_lo_trabajado(navegador, sitio):
    pagina, errores = _plan_con_datos(navegador, sitio, usuario="LC")
    # El modelo de una semana cualquiera: lunes y martes pasados, miércoles hoy, jueves por venir
    r = pagina.evaluate("""() => {
        const dias = ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24'].map((iso, i) => ({ iso, pasado: i < 2, hoy: i === 2 }));
        const plan = { '2026-12-21|EV': ['tag:DEMO'], '2026-12-22|EV': ['tag:DEMO', 'req:5'], '2026-12-23|EV': ['tag:DEMO'], '2026-12-24|EV': ['tag:DEMO'] };
        const m = { personas: ['EV', 'RL'], porPersona: new Map(Object.entries(plan)), canon: (k) => (k === 'req:908' ? 'tag:DEMO' : k) };
        ter.datos = { proyectos: [{ clave: 'req:908', req: '908', etapa: 'terreno', jornadas: [
            { fecha: '2026-12-21', personas: ['EV', 'x-ejemplo'], reportaron: [] }, { fecha: '2026-11-01', personas: ['RL'], reportaron: [] }] },
          { clave: 'tag:SIN', req: '', etapa: 'terreno', jornadas: [{ fecha: '2026-12-21', personas: ['RL'], reportaron: [] }] }] };
        return terJornadas(m, dias).map((x) => [x.dia.iso, x.si, x.extra, x.falta]);
    }""")
    assert r == [["2026-12-21", [["EV", "tag:DEMO"]], [["x-ejemplo", "tag:DEMO"]], []],
                 ["2026-12-22", [], [], [["EV", "tag:DEMO"]]]]     # el N° 5 no usa la app; hoy y mañana no se juzgan
    assert not errores
    pagina.context.close()


def test_el_panel_de_jornadas_aparece_solo_con_jornadas(navegador, sitio):
    pagina, errores = _plan_con_datos(navegador, sitio, usuario="LC", vista="general")
    pagina.locator("#plVehiculos").wait_for()
    assert pagina.locator("#plTerreno").count() == 0
    hoy = pagina.evaluate("() => plDias(plSemanaVista()).filter((d) => d.hoy || d.pasado).map((d) => d.iso).pop() || ''")
    if not hoy:
        hoy = pagina.evaluate("() => { plIrSemana(-1); return plDias(plSemanaVista())[0].iso; }")
    datos = copy.deepcopy(EJEMPLO)
    datos["proyectos"][2].update(req="908", jornadas=[{"fecha": hoy, "personas": ["EV", "x-ejemplo"], "reportaron": ["EV"]}])
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/terreno.json": _sobre("procesador", datos)})
    pagina.evaluate("() => { ter.leyendo = null; return terCargar(); }")
    pagina.locator("#plTerreno").wait_for()
    assert "2 jornadas" in pagina.locator("#plTerreno summary").inner_text()
    pagina.locator("#plTerreno summary").click()
    chips = pagina.locator("#plTerreno .ter-jor-chip")
    assert chips.count() == 2 and "Ejemplo" in pagina.locator("#plTerreno").inner_text() and "908" in chips.first.inner_text()
    chips.first.scroll_into_view_if_needed()
    _foto(pagina, "jornadas")
    assert not errores
    pagina.context.close()


# ---- Los datos para el informe, en Requerimientos ----

def test_los_datos_para_el_informe_se_ingresan_en_requerimientos(navegador, sitio):
    pagina, errores = _planilla_con_datos(navegador, sitio)
    pagina.locator('#pqFilas tr[data-n="900"] .pq-abrir').click()
    dlg = pagina.locator("#dlgPlanilla")
    dlg.wait_for()
    assert not dlg.locator("#pqRut").is_visible()                 # plegado: no alarga el formulario de siempre
    dlg.locator("#pqTerreno summary").click()
    dlg.locator("#pqRut").fill("99999999-9")
    dlg.locator("#pqContacto").fill("Persona Inventada, jefatura")
    dlg.locator("#pqAlcance").fill("Línea uno\nLínea dos\n")
    dlg.locator("#pqAlcance").scroll_into_view_if_needed()
    _foto(pagina, "requerimiento")
    dlg.locator("#pqGuardar").click()
    dlg.wait_for(state="hidden")
    (m,) = [x for x in pagina.evaluate(JS_BUZON).values() if x.get("tipo") == "editar-requerimiento" and x["requerimiento"]["numero"] == 900
            and "alcance" in x["cambios"]]
    assert m["cambios"] == {"rutCliente": "99999999-9", "contactoCliente": "Persona Inventada, jefatura", "alcance": "Línea uno\nLínea dos"}
    assert m["reemplaza"] == {"rutCliente": None, "contactoCliente": None, "alcance": None} and _esquemas().validar_mensaje(m) == []
    # Al volver a abrirlo, están
    pagina.locator('#pqFilas tr[data-n="900"] .pq-abrir').click()
    assert dlg.locator("#pqAlcance").input_value() == "Línea uno\nLínea dos" and "3 de 6" in dlg.locator("#pqTerCuenta").inner_text()
    assert not errores
    pagina.context.close()
