# -*- coding: utf-8 -*-
"""La cuenta Microsoft 365 y los accesos de cada persona (2026-11-26, js/accesos.js y ../cuenta.js).

Pedido del usuario: cada persona entra con su cuenta de QUEMPIN SPA y un administrador cambia, desde su usuario, qué
ve y qué edita cada uno. Microsoft no se llama de verdad: las pruebas responden por él (page.route)."""
import base64
import json
from urllib.parse import parse_qs, urlparse

from portal_comun import *  # noqa: F401,F403

AUTORIDAD = "https://login.microsoftonline.com/" + INQUILINO + "/oauth2/v2.0/"
CLIENTE = "89005ea0-e334-4d8d-8160-2a51ca82abe6"


def _b64(d):
    return base64.urlsafe_b64encode(json.dumps(d).encode("utf-8")).decode("ascii").rstrip("=")


def _sin_cuenta(navegador, sitio):
    ctx = navegador.new_context(viewport={"width": 1280, "height": 860})
    ctx.add_init_script("if (window === window.top && localStorage.getItem('quempin_viz_clave') === null) "
                        "localStorage.setItem('quempin_viz_clave', 'clave-de-mentira');")
    pagina = ctx.new_page()
    errores = []
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    pedidos = []

    def microsoft(route):
        pedidos.append(route.request)
        route.fulfill(status=200, content_type="text/html", body="<p>Microsoft de mentira</p>")
    pagina.route(AUTORIDAD + "authorize*", microsoft)
    pagina.goto(sitio + "/finanzas-quempin/portal/")
    return pagina, errores, pedidos


def _cuenta(nombre, correo):
    return dict(CUENTA, nombre=nombre, correo=correo)


def test_sin_cuenta_el_portal_pide_entrar_con_microsoft(navegador, sitio):
    pagina, errores, pedidos = _sin_cuenta(navegador, sitio)
    pagina.locator("#entrada").wait_for()
    assert pagina.evaluate("getComputedStyle(document.getElementById('portal')).visibility") == "hidden"
    pagina.click("#entradaBoton")
    pagina.wait_for_function("() => document.body.textContent.includes('Microsoft de mentira')")
    q = parse_qs(urlparse(pedidos[0].url).query)
    assert q["client_id"] == [CLIENTE]
    assert q["redirect_uri"] == [sitio + "/finanzas-quempin/portal/"]
    assert q["code_challenge_method"] == ["S256"] and len(q["code_challenge"][0]) == 43
    assert q["response_type"] == ["code"] and "openid" in q["scope"][0]
    assert errores == []
    pagina.context.close()


def test_la_vuelta_de_microsoft_deja_la_cuenta_y_sus_iniciales(navegador, sitio):
    pagina, errores, pedidos = _sin_cuenta(navegador, sitio)
    pagina.locator("#entrada").wait_for()
    pagina.click("#entradaBoton")
    pagina.wait_for_function("() => document.body.textContent.includes('Microsoft de mentira')")
    q = parse_qs(urlparse(pedidos[0].url).query)
    canjes = []

    def token(route):
        canjes.append(parse_qs(route.request.post_data))
        contenido = {"aud": CLIENTE, "tid": INQUILINO, "nonce": q["nonce"][0], "name": "Cristobal Monzo",
                     "preferred_username": "Persona.Prueba@ejemplo.cl", "oid": "abc"}
        route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                      body=json.dumps({"id_token": _b64({"alg": "none"}) + "." + _b64(contenido) + ".firma"}))
    pagina.route(AUTORIDAD + "token", token)
    pagina.goto(sitio + "/finanzas-quempin/portal/?code=codigo-de-mentira&state=" + q["state"][0])
    pagina.wait_for_function("() => !document.documentElement.classList.contains('sin-cuenta') && estado.usuario === 'CM'")
    assert pagina.evaluate("location.search") == ""            # el código no queda en la dirección
    cuenta = json.loads(pagina.evaluate("localStorage.getItem('quempin_cuenta')"))
    assert cuenta["correo"] == "persona.prueba@ejemplo.cl" and cuenta["nombre"] == "Cristobal Monzo"
    assert canjes[0]["code"] == ["codigo-de-mentira"] and canjes[0]["code_verifier"][0]
    assert pagina.evaluate("localStorage.getItem('quempin_usuario')") == "CM"
    # Reconocida, las iniciales no se eligen: la ventana del usuario muestra la cuenta y «Salir»
    pagina.click("#btnUsuario")
    assert pagina.locator("#usrCuentaCorreo").inner_text() == "persona.prueba@ejemplo.cl"
    assert pagina.locator("#listaUsuarios").is_hidden() and pagina.locator("#salirCuenta").is_visible()
    assert errores == []
    pagina.context.close()


def test_una_respuesta_que_no_es_de_este_navegador_no_entra(navegador, sitio):
    pagina, errores, _ = _sin_cuenta(navegador, sitio)
    pagina.goto(sitio + "/finanzas-quempin/portal/?code=x&state=otro")
    pagina.locator("#entradaError").wait_for()
    assert "no corresponde" in pagina.locator("#entradaError").inner_text()
    assert pagina.evaluate("localStorage.getItem('quempin_cuenta')") is None
    pagina.context.close()


def _con_accesos(navegador, sitio, cuenta, personas, administradores=("CM",)):
    pagina, errores = _portal_con_datos(navegador, sitio, cuenta=cuenta)
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/accesos.json": _sobre("portal", {
        "administradores": list(administradores), "cuentas": {}, "personas": personas, "por": "CM",
        "t": "2026-11-26T15:00:00.000Z"})})
    pagina.reload()
    pagina.wait_for_function("() => acc.leido && !!rc.dir")
    return pagina, errores


def test_lo_oculto_no_aparece_y_solo_ve_no_cambia(navegador, sitio):
    pagina, errores = _con_accesos(navegador, sitio, _cuenta("Lucas Contreras", "lucas@ejemplo.cl"),
                                   {"LC": {"rendiciones": "oculto", "planilla": "ver"}})
    assert pagina.evaluate("estado.usuario") == "LC"
    assert pagina.locator('#menu .menu-item[data-herr="rendiciones"]').count() == 0
    assert pagina.locator('#menu .menu-item[data-herr="planilla"]').count() == 1
    pagina.evaluate("abrir('rendiciones')")
    assert pagina.evaluate("!pestanaDe('rendiciones')")
    pagina.evaluate("abrir('planilla')")
    assert pagina.evaluate("soloLectura() && document.documentElement.classList.contains('solo-lectura')")
    assert pagina.evaluate("mvNoSe()")                          # lo que escribe se frena
    pagina.evaluate("abrir('planificacion')")
    assert pagina.evaluate("!soloLectura() && !document.documentElement.classList.contains('solo-lectura')")
    # Quien no administra no ve la tabla de accesos
    pagina.evaluate("abrir('conexiones')")
    assert pagina.locator("#accPanel").is_hidden()
    assert errores == []
    pagina.context.close()


def test_el_administrador_cambia_los_accesos_desde_conexiones(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, cuenta=_cuenta("Cristóbal Monzó", "cm@ejemplo.cl"))
    pagina.wait_for_function("() => acc.leido && !!rc.dir")
    assert pagina.evaluate("estado.usuario") == "CM"
    pagina.evaluate("abrir('conexiones')")
    pagina.locator("#accPanel").wait_for()
    assert "acceso total" in pagina.locator("#accEstado").inner_text()
    pagina.select_option('select[aria-label="Rendiciones · LC"]', "oculto")
    pagina.select_option('select[aria-label="Requerimientos · NB"]', "ver")
    pagina.fill('input[aria-label="Correo de la cuenta de MP"]', "Matias@Ejemplo.cl")
    pagina.click("#accGuardar")
    sobre = _esperar_archivo(pagina, "publicado/accesos.json")
    d = sobre["datos"]
    assert d["personas"] == {"LC": {"rendiciones": "oculto"}, "NB": {"planilla": "ver"}}
    assert d["cuentas"] == {"matias@ejemplo.cl": "MP"} and d["administradores"] == ["CM"] and d["por"] == "CM"
    # El administrador sigue viendo todo
    assert pagina.locator('#menu .menu-item[data-herr="rendiciones"]').count() == 1
    assert errores == []
    pagina.context.close()
