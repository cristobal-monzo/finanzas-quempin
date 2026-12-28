# -*- coding: utf-8 -*-
"""Portal QUEMPIN: analítica de uso y la vista «Uso del Portal» (2026-12-18, opción B del usuario: contador propio,
sin servicios externos; la vista solo la ve el administrador)."""
import pytest  # noqa: F401

from portal_comun import *  # noqa: F401,F403

SEP = "␟"


def test_uso_del_portal_en_el_registro_solo_para_el_administrador(navegador, sitio):
    reg = _registro()
    h = {x["id"]: x for x in reg["herramientas"]}["uso-portal"]
    assert h["tipo"] == "vista" and h["vista"] == "vistaUso" and h["soloAdmin"] is True and h["grupo"] == "ayuda"
    assert reg["administradores"] == ["CM"]
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    assert pagina.evaluate("accNivel('uso-portal')") == "oculto"
    assert pagina.evaluate("accNivel('uso-portal', 'CM')") == "editar"
    # No se puede configurar para otros: no está en la tabla de accesos
    assert "uso-portal" not in pagina.evaluate("accHerramientas().map((h) => h.id)")
    pagina.evaluate("abrir('uso-portal')")
    assert pagina.locator("#vistaUso").is_hidden()
    assert not errores
    pagina.context.close()


def test_se_anotan_clics_rabia_y_dialogos_sin_usuario_ni_cifras(navegador, sitio):
    """Lo que anota js/uso.js llega a publicado/uso-portal/<dispositivo>.json en 'eventos'."""
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="LC")
    _menu(pagina, "Errores y observaciones")
    boton = pagina.locator("#obsNueva")
    boton.wait_for()
    # Tres clics seguidos en el mismo lugar: una ráfaga de rabia (y tres clics); el diálogo se abre y se cancela
    caja = boton.bounding_box()
    x, y = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
    pagina.mouse.click(x, y)
    pagina.locator("#dlgObs").wait_for()
    pagina.keyboard.press("Escape")
    pagina.wait_for_function("!document.querySelector('#dlgObs').open")
    eventos = pagina.evaluate("usoEventos()")
    por = {(e["tipo"], e.get("elemento", "")): e["n"] for e in eventos}
    assert por.get(("clic", f"obsNueva{SEP}Reportar")) == 1, eventos
    abre = [k for k in por if k[0] == "abre" and k[1].startswith("dlgObs" + SEP)]
    assert abre and not [k for k in por if k[0] == "termina"], "con Escape el diálogo no se terminó"
    pagina.evaluate("""() => { const b = document.querySelector('#obsActualizar');
        for (let i = 0; i < 3; i++) b.dispatchEvent(new MouseEvent('click', { bubbles: true, screenX: 50, screenY: 50 })); }""")
    # Los clics sintéticos (no isTrusted) no cuentan: solo cuenta lo que hace una persona
    assert not [e for e in pagina.evaluate("usoEventos()") if e["tipo"] == "rabia"]
    caja = pagina.locator("#obsActualizar").bounding_box()
    for _ in range(3):
        pagina.mouse.click(caja["x"] + 5, caja["y"] + 5)
    rabia = [e for e in pagina.evaluate("usoEventos()") if e["tipo"] == "rabia"]
    assert len(rabia) == 1 and rabia[0]["n"] == 1 and rabia[0]["herramienta"] == "observaciones"
    pagina.evaluate("""() => { Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true });
        document.dispatchEvent(new Event('visibilitychange')); }""")
    sobre = _esperar_archivo(pagina, "publicado/uso-portal/" + pagina.evaluate("plDispositivo()") + ".json", lambda s: s["datos"].get("eventos"))
    texto = json.dumps(sobre["datos"], ensure_ascii=False)
    assert "LC" not in texto and "usuario" not in texto
    assert all(not any(c.isdigit() for c in e.get("elemento", "")) for e in sobre["datos"]["eventos"])
    assert not errores
    pagina.context.close()


def test_la_etiqueta_de_un_elemento_va_sin_cifras_y_una_fila_larga_es_una_fila(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio)
    r = pagina.evaluate("""() => {
        const d = document.createElement('div'); d.id = 'pruebaUso';
        d.innerHTML = '<button>Guardar 289 $1.500</button><ul>' + '<li><button>Fila</button></li>'.repeat(8) + '</ul>';
        document.body.append(d);
        const a = usoElemento(d.querySelector('button'));
        const b = usoElemento(d.querySelector('li button'));
        d.remove();
        return [a.clave, b.clave];
    }""")
    assert r == [f"pruebaUso{SEP}Guardar ### $#.###", f"pruebaUso{SEP}una fila de la lista"]
    assert not errores
    pagina.context.close()


def _resumen(elementos=None):
    return _sobre("procesador", {
        "hasta": "2026-12-18", "navegadores": 3,
        "vistas": [{"herramienta": "observaciones", "nombre": "Errores y observaciones", "aperturas7": 4, "aperturas28": 9,
                    "navegadores28": 2, "segundos7": 120, "segundos28": 600, "cargaMs": None}],
        "sinUso": ["flujo-caja"],
        "dialogos": [{"herramienta": "observaciones", "dialogo": f"dlgObs{SEP}Reportar", "nombre": "Reportar", "abiertos": 10, "terminados": 3}],
        "elementos": elementos if elementos is not None else [
            {"herramienta": "observaciones", "elemento": f"obsNueva{SEP}Reportar", "nombre": "Reportar", "clics": 12, "rabia": 4, "muertos": 0}],
        "errores": [],
        "problemas": [
            {"tipo": "rabia", "herramienta": "observaciones", "elemento": f"obsNueva{SEP}Reportar",
             "titulo": "4 clics de rabia en «Reportar»", "detalle": "En Errores y observaciones.", "peso": 20},
            {"tipo": "dialogo", "herramienta": "observaciones", "elemento": f"dlgObs{SEP}Reportar",
             "titulo": "70 % deja «Reportar» sin terminar", "detalle": "7 de 10 veces en 28 días.", "peso": 21}]})


def test_la_vista_muestra_lo_que_hay_que_arreglar_y_el_mapa_de_clics(navegador, sitio):
    """Maqueta B como entrada, C (diálogos) y D (mapa sobre la pantalla real) como detalle."""
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="CM")
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/uso-portal-resumen.json": _resumen()})
    _menu(pagina, "Uso del Portal")
    pagina.locator("#upCuerpo .up-prob").first.wait_for()
    assert pagina.locator("#upCuerpo .up-prob-tit").all_inner_texts() == [
        "4 clics de rabia en «Reportar»", "70 % deja «Reportar» sin terminar"]
    assert "30 % · 3 de 10" in pagina.locator("#upCuerpo .up-dlg").first.inner_text()
    assert "Flujo de Caja" in pagina.locator("#upCuerpo .up-sin-uso").inner_text()
    # «Ver en la pantalla»: abre la vista con el halo y la marca encima del botón
    pagina.locator("#upCuerpo .up-prob").first.get_by_role("button", name="Ver en la pantalla →").click()
    pagina.locator("#vistaObservaciones").wait_for()
    pagina.locator("#upCapa .up-marca.rabia").wait_for()
    assert pagina.locator("#upCapa .up-marca").first.inner_text() == "12 · 4 rabia"
    assert "1 de 1 elementos a la vista" in pagina.locator("#upMapaTxt").inner_text()
    marca = pagina.locator("#upCapa .up-halo.foco").bounding_box()
    boton = pagina.locator("#obsNueva").bounding_box()
    cx, cy = marca["x"] + marca["width"] / 2, marca["y"] + marca["height"] / 2
    assert abs(cx - (boton["x"] + boton["width"] / 2)) < 2 and abs(cy - (boton["y"] + boton["height"] / 2)) < 2
    # La capa no se toca: el botón de abajo sigue funcionando
    assert pagina.evaluate("getComputedStyle(document.querySelector('#upCapa')).pointerEvents") == "none"
    pagina.get_by_role("button", name="Cerrar el mapa").click()
    pagina.locator("#vistaUso").wait_for()
    assert pagina.locator("#upCapa").count() == 0
    # Al ir a otra herramienta, el mapa se cierra solo
    pagina.locator("#upCuerpo .up-vis-mapa").first.click()
    pagina.locator("#upCapa").wait_for(state="attached")
    _menu(pagina, "Recorrido de proyectos")
    assert pagina.locator("#upCapa").count() == 0
    assert not errores
    pagina.context.close()


def test_la_vista_sin_resumen_lo_dice(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario="CM")
    _menu(pagina, "Uso del Portal")
    pagina.wait_for_function("document.querySelector('#upCuerpo').textContent.includes('una vez por hora')")
    assert not errores
    pagina.context.close()


def test_clic_sin_respuesta_y_dialogo_terminado(navegador, sitio):
    """Un texto corto que parece botón y no hace nada = clic sin respuesta; un botón que sí cambia algo, no. Un
    diálogo cerrado con un botón que no es Cancelar ni Cerrar = terminado."""
    pagina, errores = _portal_con_datos(navegador, sitio)
    pagina.evaluate("""() => {
        const d = document.createElement('div'); d.id = 'pruebaUso';
        d.style.cssText = 'position:fixed;top:100px;left:100px;z-index:5000;background:#fff';
        d.innerHTML = '<span id="pruebaFicha">289</span> <button id="pruebaHace" type="button">Hace algo</button>' +
          '<dialog id="dlgPrueba" aria-labelledby="dlgPruebaTit"><h2 id="dlgPruebaTit">Prueba</h2>' +
          '<button id="pruebaGuardar" type="button">Guardar</button></dialog>';
        document.body.append(d);
        d.querySelector('#pruebaHace').addEventListener('click', (e) => { e.target.textContent = 'Hecho'; });
        d.querySelector('#pruebaGuardar').addEventListener('click', () => d.querySelector('dialog').close());
    }""")
    pagina.locator("#pruebaFicha").click()
    pagina.wait_for_timeout(900)          # lo que cambia otro clic dentro de la espera sí cuenta como respuesta
    pagina.locator("#pruebaHace").click()
    pagina.wait_for_timeout(900)
    tipos = {(e["tipo"], e.get("elemento", "")) for e in pagina.evaluate("usoEventos()")}
    assert ("muerto", f"pruebaFicha{SEP}###") in tipos
    assert not [t for t in tipos if t[0] == "muerto" and "pruebaHace" in t[1]]
    pagina.evaluate("document.querySelector('#dlgPrueba').showModal()")
    pagina.locator("#pruebaGuardar").click()
    pagina.wait_for_function("!document.querySelector('#dlgPrueba').open")
    pagina.wait_for_timeout(100)
    tipos = {(e["tipo"], e.get("elemento", "")) for e in pagina.evaluate("usoEventos()")}
    assert ("abre", f"dlgPrueba{SEP}Prueba") in tipos and ("termina", f"dlgPrueba{SEP}Prueba") in tipos
    assert not errores
    pagina.context.close()


def test_menus_y_filas_con_datos_se_nombran_sin_su_contenido(navegador, sitio):
    """2026-12-28, con los datos reales: un menú desplegable juntaba el texto de todas sus opciones
    («EvaluaciónOfertadoAdjudicado…») y los ítems de una lista con datos que no es tr ni li salían con su texto
    («P# Mtto Preventiva…»). Una acción igual en cada fila («Marcar P# …») conserva su nombre."""
    pagina, errores = _portal_con_datos(navegador, sitio)
    r = pagina.evaluate("""() => {
        const d = document.createElement('div'); d.id = 'pruebaUso';
        d.innerHTML = '<label for="pruebaSel">Estado</label><select id="pruebaSel"><option>Evaluación</option><option>Ofertado</option></select>' +
          '<select name="tipo"><option>Uno</option></select>' +
          '<div class="pop">' + ['Mtto calderas', 'Visita técnica', 'Emisiones', 'Pintura'].map((n, i) => '<button class="op">P' + (i + 1) + ' ' + n + '</button>').join('') + '</div>' +
          '<div class="pop2">' + [1, 2, 3, 4].map((i) => '<button class="op">Marcar P' + i + ' para dividir</button>').join('') + '</div>' +
          '<div class="pop3">' + ['Eliminar', 'Duplicar', 'Subir', 'Bajar'].map((t) => '<button class="op">' + t + '</button>').join('') + '</div>';
        document.body.append(d);
        const c = (s) => usoElemento(d.querySelector(s)).clave.split('\\u241f')[1];
        const r = [c('#pruebaSel'), c('select[name]'), c('.pop .op'), c('.pop2 .op'), c('.pop3 .op')];
        d.remove();
        return r;
    }""")
    assert r == ["Estado", "tipo", "una fila de la lista", "Marcar P# para dividir", "Eliminar"]
    assert not errores
    pagina.context.close()


def test_una_recarga_no_cuenta_como_abrir_la_pestana(navegador, sitio):
    """2026-12-28: al recargar (F5 o el Portal que se pone al día solo) se vuelve a abrir la pestaña que estaba a la
    vista; eso no es abrirla. Conexiones sumaba así una apertura en cada recarga."""
    from datetime import date
    pagina, errores = _portal_con_datos(navegador, sitio)
    _menu(pagina, "Configuración y conexiones")
    hoy = date.today().isoformat()
    cuenta = lambda: (json.loads(pagina.evaluate("localStorage.getItem('quempin_portal_uso')") or "{}").get(hoy) or {}).get("conexiones", 0)
    assert cuenta() == 1
    pagina.reload()
    pagina.locator("#vistaConexiones").wait_for()
    assert pagina.evaluate("USO_RECARGA") is True and pagina.evaluate("uso.ultima") == "conexiones"
    assert cuenta() == 1, "la recarga no suma"
    _menu(pagina, "Recorrido de proyectos")
    _menu(pagina, "Configuración y conexiones")
    assert cuenta() == 2, "volver a abrirla después de la recarga sí suma"
    assert not errores
    pagina.context.close()
