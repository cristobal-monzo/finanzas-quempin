# -*- coding: utf-8 -*-
"""El selector de año de la cabecera (js/anios.js, pedido del usuario 2026-12-28): uno o varios años, estricto, el año
de un requerimiento es el de su apertura (sin ella, el de su cierre), un año nuevo empieza limpio, y desde 2027 el N°
se reinicia cada año (27001, 27002…), con la misma regla que Sistema Intercambio/planilla_escritura.py."""
import importlib.util
import json
import sys
from datetime import date

import pytest  # noqa: F401
from playwright.sync_api import expect
from portal_comun import *  # noqa: F401,F403
from portal_comun import _intercambio_de_prueba, _planilla_con_datos, _portal_con_datos, _menu, _ns

ESCRITOR = RAIZ / "Sistema Intercambio" / "planilla_escritura.py"


def _anio_de(r):
    for campo in ("apertura", "cierre"):
        if r.get(campo):
            return int(r[campo][:4])
    return 2026


def _por_anio():
    reqs = _intercambio_de_prueba()["publicado/requerimientos.json"]["datos"]["requerimientos"]
    salida = {}
    for r in reqs:
        salida.setdefault(_anio_de(r), []).append(r["numero"])
    return {a: sorted(ns, reverse=True) for a, ns in salida.items()}


def test_parte_con_el_anio_en_curso_y_la_linea_muestra_lo_demas(navegador, sitio):
    pagina, errores = _planilla_con_datos(navegador, sitio, anios=False)
    hoy = date.today().year
    por_anio = _por_anio()
    assert pagina.locator("#anioActual .an-largo").inner_text() == str(hoy)
    assert _ns(pagina) == por_anio[hoy]
    otros = {a: ns for a, ns in por_anio.items() if a != hoy}
    nota = pagina.locator("#pqAnios")
    if otros:
        expect(nota).to_be_visible()
        for a, ns in otros.items():
            assert f"{len(ns)} de {a}" in nota.inner_text()
        # «Ver también …» / «Ver todos los años»: después se ve todo y la línea se va
        nota.locator("button").click()
        expect(nota).to_be_hidden()
        assert sorted(_ns(pagina), reverse=True) == sorted((n for ns in por_anio.values() for n in ns), reverse=True)
    else:
        expect(nota).to_be_hidden()
    assert not errores


def test_varios_anios_y_todos_desde_la_lista(navegador, sitio):
    pagina, errores = _planilla_con_datos(navegador, sitio, anios=False)
    hoy = date.today().year
    por_anio = _por_anio()
    pagina.locator("#btnAnio").click()
    expect(pagina.locator("#anPanel")).to_be_visible()
    marcados = pagina.locator("#anLista input:checked").evaluate_all("xs => xs.map((x) => +x.value)")
    assert marcados == [hoy]
    for a in por_anio:
        if a != hoy:
            pagina.locator(f'#anLista input[value="{a}"]').check()
    assert sorted(_ns(pagina)) == sorted(n for ns in por_anio.values() for n in ns)
    # Desmarcar todos deja «Todos los años», nunca una vista vacía
    for a in por_anio:
        pagina.locator(f'#anLista input[value="{a}"]').uncheck()
    assert pagina.locator("#anTodos").get_attribute("aria-pressed") == "true"
    assert pagina.locator("#anioActual .an-largo").inner_text() == "Todos los años"
    # Escape cierra la lista y devuelve el foco al botón
    pagina.locator("#anPanel input").first.focus()
    pagina.keyboard.press("Escape")
    expect(pagina.locator("#anPanel")).to_be_hidden()
    assert pagina.evaluate("document.activeElement.id") == "btnAnio"
    assert not errores


def test_un_anio_nuevo_empieza_limpio(navegador, sitio):
    """Lo elegido el año pasado no sigue: el selector vuelve al año en curso."""
    pagina, errores = _portal_con_datos(navegador, sitio, anios=False)
    hoy = date.today().year
    pagina.evaluate("v => localStorage.setItem('quempin_portal_anios', v)", json.dumps({"anios": [hoy - 1, hoy - 2], "hecho": hoy - 1}))
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    assert pagina.locator("#anioActual .an-largo").inner_text() == str(hoy)
    # Lo elegido este año sí se recuerda
    pagina.evaluate("v => localStorage.setItem('quempin_portal_anios', v)", json.dumps({"anios": [hoy - 1, hoy], "hecho": hoy}))
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    assert pagina.locator("#anioActual .an-largo").inner_text() == f"{hoy - 1} + {hoy}"
    assert not errores


def test_el_recorrido_y_el_buscador_siguen_el_anio(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio, anios=False)
    _menu(pagina, "Recorrido")
    pagina.locator("#rcTablero .rc-col").first.wait_for()
    ocultas = pagina.evaluate("rc.tarjetas.filter((t) => !anTarjetaVale(t)).length")
    vistas = pagina.evaluate("rcAlcance().length")
    assert vistas == pagina.evaluate("rc.tarjetas.filter(anTarjetaVale).length")
    expect(pagina.locator("#rcAnios")).to_be_visible() if ocultas else expect(pagina.locator("#rcAnios")).to_be_hidden()
    # El buscador encuentra también lo de otros años, al final y con su año
    if ocultas:
        t = pagina.evaluate("(() => { const t = rc.tarjetas.find((x) => !anTarjetaVale(x) && x.req); return t ? [t.req, anDeTarjeta(t)] : null; })()")
        if t:
            pagina.locator("#buscar").fill(str(t[0]))
            primero = pagina.locator("#resultados [role=option]").filter(has_text=str(t[1])).first
            expect(primero).to_be_visible()
    assert not errores


def _escritor():
    spec = importlib.util.spec_from_file_location("planilla_escritura_paridad", ESCRITOR)
    sys.path.insert(0, str(ESCRITOR.parent))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_el_n_del_anio_es_el_mismo_en_el_portal_y_en_el_excel(navegador, sitio):
    pagina, errores = _portal_con_datos(navegador, sitio)
    pe = _escritor()
    casos = [([3, 353], 2026), ([3, 353], 2027), ([353, 27001, 27002, 28001], 2027), ([27999 - 1], 2027), ([353, 27004], 2028)]
    for tomados, anio in casos:
        js = pagina.evaluate("([t, a]) => anSiguienteN(new Set(t), [], a)", [tomados, anio])
        py = pe.siguiente_del_anio(set(tomados), anio) if pe.bloque_del_anio(anio) is not None else None
        assert js == py, (tomados, anio, js, py)
    # Un N° eliminado se reusa solo si es del año
    assert pagina.evaluate("anSiguienteN(new Set([353, 27001, 27002, 27003]), [150, 27002, 27005], 2027)") == 27005
    assert pagina.evaluate("anSiguienteN(new Set([353, 27001, 27003]), [150, 27002], 2027)") == 27002
    # El año de un requerimiento: el N° del año manda; si no, la apertura y después el cierre
    assert pagina.evaluate("[anDeReq({ numero: 27005, apertura: '2026-12-30' }), anDeReq({ numero: 340, apertura: '2026-12-30', cierre: '2027-01-05' }),"
                           " anDeReq({ numero: 340, cierre: '2027-01-05' }), anDeReq({ numero: 40, apertura: '03-04-2025' }), anDeFila({ numero: 41 })]") \
        == [2027, 2026, 2027, 2025, 2026]
    assert pe.ANIO_CORRELATIVO == pagina.evaluate("ANIO_CORRELATIVO") == 2027
    assert not errores


def test_el_anio_llega_a_las_herramientas_abiertas(navegador, sitio):
    """2026-12-30: cambiar el año avisa a cada pestaña (../filtro-anio.js), también a la que se abre después."""
    pagina, errores = _portal_con_datos(navegador, sitio, anios=False)
    hoy = date.today().year
    assert pagina.evaluate("anVista()") == [hoy]
    pagina.evaluate("""() => {
        window.__avisos = [];
        const real = window.ventanaDe;
        window.ventanaDe = (p) => { const w = real(p); if (w) w.QuempinAnio = { cambiar: (a) => window.__avisos.push([p.herr, a]) }; return w; };
    }""")
    _menu(pagina, "Centro de Costos")
    pagina.wait_for_function("window.__avisos.length > 0")
    assert pagina.evaluate("window.__avisos.at(-1)") == ["centro-costos", [hoy]]
    pagina.evaluate("anElegir([2025])")
    assert pagina.evaluate("window.__avisos.at(-1)") == ["centro-costos", [2025]]
    assert not errores
