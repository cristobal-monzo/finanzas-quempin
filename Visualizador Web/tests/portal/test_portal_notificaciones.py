# -*- coding: utf-8 -*-
"""Portal QUEMPIN: la campana de notificaciones (2026-12-28, pedido del usuario el 2026-12-18).

Avisos al equipo (los dan CM, NB y ES) y lo de los proyectos que cada persona tiene a cargo: fechas de los próximos 2
días, datos por revisar del Recorrido, lo asignado y lo que otro cambió. Leídas por persona, en la carpeta del equipo
(publicado/notificaciones/<dispositivo>.json). En los datos de prueba, LC lleva el 900 (cierra en 2 días a las 15:00,
visita mañana) y el 904 (cierra mañana)."""
import pytest  # noqa: F401

from portal_comun import *  # noqa: F401,F403

LEIDAS = f"publicado/notificaciones/{DISPOSITIVO}.json"
AVISOS = f"publicado/avisos/{DISPOSITIVO}.json"


def _aviso(id_, texto, por="NB", para=(), dias=5, importante=False, activo=True, seg=-60):
    return {"id": id_, "texto": texto, "para": list(para), "hasta": _dia(dias), "importante": importante, "activo": activo,
            "creado": _instante(seg), "t": _instante(seg), "por": por}


def _sobre_avisos(avisos, dispositivo="otronav0001"):
    return {"esquema": "quempin.intercambio/1", "herramienta": "portal", "tipo": "avisos-equipo", "generado": _instante(0),
            "autor": "NB", "datos": {"dispositivo": dispositivo, "avisos": avisos}}


def _sobre_leidas(leidas, dispositivo="otronav0001"):
    return {"esquema": "quempin.intercambio/1", "herramienta": "portal", "tipo": "notificaciones-leidas", "generado": _instante(0),
            "autor": "LC", "datos": {"dispositivo": dispositivo, "leidas": [{"usuario": u, "id": i, "t": _instante(-30)} for u, i in leidas]}}


def _campana(navegador, sitio, usuario="LC", extra=None, **kw):
    """El Portal con la carpeta de prueba (y lo que se agregue), este navegador como DISPOSITIVO, ya con la campana armada."""
    # Sin usuario hasta la carga final: si no, esa primera carga ya anotaría lo que tiene a cargo (ntBase)
    pagina, errores = _portal_con_datos(navegador, sitio, None, **kw)
    if extra:
        pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, extra)
    pagina.evaluate("""([d, u]) => {
        localStorage.setItem('quempin_portal_dispositivo', d);
        if (u) localStorage.setItem('quempin_usuario', u); else localStorage.removeItem('quempin_usuario');
    }""", [DISPOSITIVO, usuario])
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    pagina.wait_for_function("rc.leido > 0 && nt.leida > 0 && !nt.leyendo")
    return pagina, errores


def _ids(pagina):
    return pagina.evaluate("nt.lista.map((n) => n.id)")


def _sin_leer(pagina):
    return pagina.evaluate("nt.lista.filter((n) => !n.leida).map((n) => n.id)")


def test_esquemas_y_registro_de_la_campana():
    reg = _registro()
    assert reg["avisan"] == ["CM", "NB", "ES"]
    assert set(reg["avisan"]) <= set(reg["usuarios"])
    e = _esquemas()
    assert e.validar_publicacion("avisos-equipo", _sobre_avisos([_aviso("abc123", "Hola")])) == []
    assert e.validar_publicacion("avisos-equipo", _sobre_avisos([_aviso("abc123", "")])) != []
    assert e.validar_publicacion("notificaciones-leidas", _sobre_leidas([("LC", "aviso:abc123")])) == []


def test_las_fechas_de_mis_proyectos_llegan_urgentes_y_lo_que_ya_tenia_a_cargo_no_avisa(navegador, sitio):
    pagina, errores = _campana(navegador, sitio, "LC")
    ids = _ids(pagina)
    cierre = [i for i in ids if i.startswith("fecha:cierre:")]
    assert any(":req-900:" in i for i in cierre) and any(":req-904:" in i for i in cierre), ids
    assert any(i.startswith("fecha:visita:") and ":req-900:" in i for i in ids), ids
    # Solo los de LC: el 901 y el 902 son de CM
    assert not any(":req-901" in i or ":req-902" in i for i in ids), ids
    # La primera vez, quedar a cargo de lo que ya llevaba no es nuevo: queda leído en su archivo
    cargo = pagina.evaluate("rc.tarjetas.filter((t) => rcMia(t) && !t.antiguo && t.etapa !== 'cierre').map((t) => 'cargo:' + t.clave)")
    assert cargo and not any(i.startswith("cargo:") for i in ids), ids      # leídas y fuera de la lista
    sobre = _esperar_archivo(pagina, LEIDAS, lambda s: len(s["datos"]["leidas"]) >= len(cargo))
    assert {(x["usuario"], x["id"]) for x in sobre["datos"]["leidas"]} >= {("LC", i) for i in cargo}
    assert _esquemas().validar_publicacion("notificaciones-leidas", sobre) == []
    # La campana: cuántas sin leer, en rojo por lo urgente
    n = len(_sin_leer(pagina))
    assert pagina.locator("#ntCuenta").inner_text() == str(n)
    assert "urgente" in pagina.locator("#btnNotif").get_attribute("class")
    pagina.locator("#btnNotif").click()
    panel = pagina.locator("#ntPanel")
    assert panel.is_visible()
    assert panel.locator(".pop-grupo").first.text_content() == "Urgente"
    assert "Cierra mañana" in panel.locator(".nt-item.urgente").all_inner_texts().__str__()
    # LC no da avisos al equipo
    assert pagina.locator("#ntNuevo").is_hidden()
    assert not errores
    pagina.context.close()


def test_tocar_una_notificacion_la_marca_leida_en_la_carpeta_y_lleva_al_proyecto(navegador, sitio):
    pagina, errores = _campana(navegador, sitio, "LC")
    antes = len(_sin_leer(pagina))
    pagina.locator("#btnNotif").click()
    item = pagina.locator("#ntPanel .nt-item.urgente").first
    item.locator(".nt-ir").click()
    assert pagina.locator("#ntPanel").is_hidden()
    pagina.wait_for_function("n => nt.lista.filter((x) => !x.leida).length === n", arg=antes - 1)
    leida = pagina.evaluate("nt.lista.find((n) => n.urgente && n.leida).id")
    _esperar_archivo(pagina, LEIDAS, lambda s: any(x["id"] == leida and x["usuario"] == "LC" for x in s["datos"]["leidas"]))
    # Leída para LC, nueva para otra persona
    assert pagina.evaluate("id => ntLeida(id, 'LC') && !ntLeida(id, 'NB')", leida)
    # «Marcar todo leído» deja la campana sin número
    pagina.locator("#btnNotif").click()
    pagina.locator("#ntTodo").click()
    pagina.wait_for_function("document.querySelector('#ntCuenta').hidden")
    assert not errores
    pagina.context.close()


def test_lo_leido_en_otro_computador_tampoco_es_nuevo_aqui(navegador, sitio):
    pagina, _ = _campana(navegador, sitio, "LC")
    urgentes = pagina.evaluate("nt.lista.filter((n) => n.urgente).map((n) => n.id)")
    pagina.context.close()
    pagina, errores = _campana(navegador, sitio, "LC", extra={
        "publicado/notificaciones/otronav0001.json": _sobre_leidas([("LC", i) for i in urgentes])})
    assert not set(urgentes) & set(_sin_leer(pagina))
    assert "urgente" not in (pagina.locator("#btnNotif").get_attribute("class") or "")
    assert not errores
    pagina.context.close()


def test_avisos_al_equipo_solo_de_quien_puede_darlos_y_para_quien_van(navegador, sitio):
    avisos = [
        _aviso("todos00001", "Inventario del pañol el viernes", importante=True),
        _aviso("paramp0001", "Solo para MP", para=["MP"]),
        _aviso("paralc0001", "Para LC y MP", por="ES", para=["LC", "MP"]),
        _aviso("delc000001", "LC no da avisos", por="LC"),
        _aviso("vencido001", "Ya pasó", dias=-1),
        _aviso("quitado001", "Lo quitaron", activo=False),
    ]
    pagina, errores = _campana(navegador, sitio, "LC", extra={"publicado/avisos/otronav0001.json": _sobre_avisos(avisos)})
    equipo = pagina.evaluate("nt.lista.filter((n) => n.tipo === 'equipo').map((n) => n.id)")
    assert sorted(equipo) == ["aviso:paralc0001", "aviso:todos00001"]
    # El importante, en la franja bajo la cabecera; «Entendido» lo marca leído para LC
    franja = pagina.locator("#ntFranja")
    assert franja.is_visible() and "Inventario del pañol" in franja.inner_text() and "NB:" in franja.inner_text()
    pagina.locator("#ntFranjaOk").click()
    assert franja.is_hidden()
    _esperar_archivo(pagina, LEIDAS, lambda s: any(x["id"] == "aviso:todos00001" for x in s["datos"]["leidas"]))
    # En el panel, el aviso va arriba, con quién lo dio
    pagina.locator("#btnNotif").click()
    assert "ES · para LC y MP" in pagina.locator("#ntPanel .nt-item.equipo").first.inner_text()
    assert pagina.locator("#ntPanel .nt-item.equipo .nt-mini").count() == 0      # LC no los cambia ni los quita
    assert not errores
    pagina.context.close()


def test_cm_da_un_aviso_importante_y_le_llega_al_equipo(navegador, sitio):
    pagina, errores = _campana(navegador, sitio, "CM")
    pagina.locator("#btnNotif").click()
    pagina.locator("#ntNuevo").click()
    dlg = pagina.locator("#dlgNtAviso")
    assert dlg.is_visible()
    # Sin mensaje no se envía
    pagina.locator("#ntEnviar").click()
    assert dlg.is_visible()
    pagina.locator("#ntTexto").fill("Mañana se entrega la planilla de horas")
    pagina.locator("#ntImportante").check()
    pagina.locator("#ntEnviar").click()
    assert dlg.is_hidden()
    sobre = _esperar_archivo(pagina, AVISOS, lambda s: len(s["datos"]["avisos"]) == 1)
    a = sobre["datos"]["avisos"][0]
    assert a["por"] == "CM" and a["para"] == [] and a["importante"] is True and a["activo"] is True
    assert _esquemas().validar_publicacion("avisos-equipo", sobre) == []
    # Quien lo da ya lo leyó: no ve la franja; LC sí
    assert pagina.locator("#ntFranja").is_hidden()
    pagina.evaluate("elegirUsuario('LC')")
    pagina.wait_for_function("!document.querySelector('#ntFranja').hidden")
    assert "Mañana se entrega" in pagina.locator("#ntFranja").inner_text()
    # CM lo quita: desaparece para todos
    pagina.evaluate("elegirUsuario('CM')")
    pagina.on("dialog", lambda d: d.accept())
    pagina.locator("#btnNotif").click()
    pagina.locator("#ntPanel .nt-item.equipo .nt-mini", has_text="Quitar").click()
    _esperar_archivo(pagina, AVISOS, lambda s: s["datos"]["avisos"][0]["activo"] is False)
    pagina.evaluate("elegirUsuario('LC')")
    assert pagina.locator("#ntFranja").is_hidden()
    assert not errores
    pagina.context.close()


def test_pendientes_y_cambios_de_otros_en_mis_proyectos(navegador, sitio):
    items = [
        {"id": "pend000001", "proyecto": "req:908", "tipo": "pendiente", "texto": "Pedir el certificado de soldadura",
         "responsable": "LC", "listo": False, "t": _instante(-600), "por": "NB"},
        {"id": "pend000002", "proyecto": "req:908", "tipo": "pendiente", "texto": "Ya hecho", "responsable": "LC", "listo": True,
         "t": _instante(-500), "por": "NB"},
        {"id": "nota000001", "proyecto": "req:908", "tipo": "nota", "texto": "Se cambió el proveedor", "t": _instante(-400), "por": "ES"},
        {"id": "nota000002", "proyecto": "req:908", "tipo": "nota", "texto": "Otra nota", "t": _instante(-300), "por": "ES"},
        {"id": "nota000003", "proyecto": "req:908", "tipo": "nota", "texto": "Lo mío no avisa", "t": _instante(-200), "por": "LC"},
    ]
    sobre = {"esquema": "quempin.intercambio/1", "herramienta": "ejecucion", "tipo": "ejecucion-proyectos", "generado": _instante(0),
             "autor": "NB", "datos": {"dispositivo": "otronav0001", "items": items}}
    pagina, errores = _campana(navegador, sitio, "LC", extra={"publicado/ejecucion/otronav0001.json": sobre})
    pagina.wait_for_function("nt.lista.some((n) => n.id === 'pend:pend000001')")
    ids = _ids(pagina)
    assert "pend:pend000002" not in ids
    cambios = pagina.evaluate("nt.lista.filter((n) => n.tipo === 'cambio').map((n) => [n.quien, n.texto])")
    assert [q for q, _ in cambios] == ["ES"] or sorted(q for q, _ in cambios) == ["ES", "NB"], cambios
    assert any("ES hizo 2 cambios en Proyectos en ejecución" == t for q, t in cambios), cambios
    pend = pagina.evaluate("nt.lista.find((n) => n.id === 'pend:pend000001').texto")
    assert pend == "NB te pidió: «Pedir el certificado de soldadura»"
    assert not errores
    pagina.context.close()


def test_sin_usuario_solo_los_avisos_al_equipo(navegador, sitio):
    pagina, errores = _campana(navegador, sitio, None, extra={"publicado/avisos/otronav0001.json": _sobre_avisos([_aviso("todos00001", "Para todos")])})
    assert _ids(pagina) == ["aviso:todos00001"]
    pagina.locator("#btnNotif").click()
    assert pagina.locator("#ntSinUsuario").is_visible() and pagina.locator("#ntTodo").is_hidden()
    assert not errores
    pagina.context.close()


def test_quedar_a_cargo_de_un_proyecto_nuevo_avisa(navegador, sitio):
    """Con la base ya anotada (LC ya vio la campana), un proyecto que no estaba en ella llega como «Quedaste a cargo»."""
    pagina, _ = _campana(navegador, sitio, "LC")
    cargo = pagina.evaluate("rc.tarjetas.filter((t) => rcMia(t) && !t.antiguo && t.etapa !== 'cierre').map((t) => 'cargo:' + t.clave)")
    pagina.context.close()
    nuevo = "cargo:req-900"
    assert nuevo in cargo
    pagina, errores = _campana(navegador, sitio, "LC", extra={
        "publicado/notificaciones/otronav0001.json": _sobre_leidas([("LC", i) for i in cargo if i != nuevo])})
    assert nuevo in _sin_leer(pagina)
    assert pagina.evaluate("n => nt.lista.find((x) => x.id === n).texto", nuevo) == "Quedaste a cargo de este proyecto"
    assert not errores
    pagina.context.close()
