# -*- coding: utf-8 -*-
"""Portal QUEMPIN: la Planificación por meses (vista «Meses», js/meses.js, 2026-12-04).

Pedido del usuario: planificar por meses («que X proyectos se trabajarán durante ese mes»). Eligió una fila por persona y
una columna por mes con la ventanita de la semana (A4·1), el proyecto resaltado en todas las filas y una fila que resume
cada mes (A4·2), y las casillas libres en verde con cuántos quedan libres por mes (A4·5)."""
import pytest  # noqa: F401

from portal_comun import *  # noqa: F401,F403

# Las casillas de cada persona: [[proyectos del mes 0], [mes 1], …] (una ausencia, con su nombre)
JS_MESES = """() => Object.fromEntries([...document.querySelectorAll('#plMeses tbody tr[data-persona]')].map((tr) => [tr.dataset.persona,
    [...tr.querySelectorAll('td[data-dia]')].map((td) => [...td.querySelectorAll('.pl-chip .t, .pl-aus')].map((e) => (e.querySelector('.cf-nom') || e).textContent))]))"""
JS_LIBRES = """() => [...document.querySelectorAll('#plMeses thead th[data-dia] .pm-libres')].map((e) => e.textContent)"""
JS_RESUMEN = """() => [...document.querySelectorAll('#plMeses tfoot td[data-dia]')].map((td) =>
    [...td.querySelectorAll('.pm-res-p')].map((b) => (b.querySelector('.t .cf-nom') || b.querySelector('.t')).textContent + ' ' + b.querySelector('.n').textContent))"""
PERSONAL = ["NB", "ES", "LC", "CM", "MP", "EV", "RL"]


def _meses(desde, n=4):
    from datetime import date
    r = []
    a, m = desde.year, desde.month
    for _ in range(n):
        r.append(f"{a}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return r


def _abrir_meses(navegador, sitio, usuario="LC"):
    pagina, errores = _plan_con_datos(navegador, sitio, usuario=usuario, vista="personal")
    pagina.locator('#plVistas .pl-vista[data-vista="meses"]').click()
    pagina.locator("#plMeses tbody tr[data-persona]").first.wait_for()
    return pagina, errores


def _casilla(pagina, persona, i):
    return pagina.locator(f'#plMeses tr[data-persona="{persona}"] td[data-dia="{i}"] .pl-celda')


def _sobre_meses(dispositivo, asignaciones=(), ausencias=(), proyectos=None):
    return {"esquema": "quempin.intercambio/1", "herramienta": "planificacion", "tipo": "planificacion-meses",
            "generado": _instante(0), "autor": "NB",
            "datos": {"dispositivo": dispositivo, "asignaciones": list(asignaciones), "ausencias": list(ausencias), "proyectos": proyectos or {}}}


def test_meses_una_fila_por_persona_asignar_en_la_ventanita_y_queda_en_la_carpeta(navegador, sitio):
    from datetime import date
    pagina, errores = _abrir_meses(navegador, sitio)
    meses = _meses(date.today())
    archivo = f"publicado/planificacion/meses/{DISPOSITIVO}.json"
    # Cuatro meses desde el de hoy, todos libres; la barra dice los meses y esconde lo que es solo de la semana
    assert list(pagina.evaluate(JS_MESES)) == PERSONAL
    assert pagina.evaluate(JS_LIBRES) == ["7 libres"] * 4
    assert pagina.locator("#plHoy").inner_text() == "Este mes" and pagina.locator("#plHoy").is_disabled()
    assert pagina.locator("#plAgregar").is_hidden() and pagina.locator("#plMas").is_hidden()
    assert pagina.locator("#plResumen").is_hidden() and pagina.locator("#plPersonal").is_hidden()
    assert _casilla(pagina, "LC", 0).inner_text().strip().startswith("Libre")
    # «Sin mes»: los tres proyectos activos
    assert sorted(pagina.locator("#plMeses .pm-sinmes .pm-sm .t").all_inner_texts()) == sorted(ACTIVOS_VISTOS)
    # A4·1: la casilla abre la ventanita con «Qué meses»; marcar en dos meses es una tanda
    _casilla(pagina, "LC", 0).click()
    pop = pagina.locator("#plPop")
    assert pop.is_visible() and pagina.locator("#plPopTit").inner_text().startswith("LC · ")
    assert pagina.locator("#plPopSub").inner_text() == "0 proyectos este mes"
    pop.locator(f'button[data-op="d|{meses[1]}"]').click()
    assert pagina.locator("#plPopSub").inner_text().startswith("Lo que marques vale en ")
    pop.locator('input[data-op="c|req:908"]').check()
    p = pagina.evaluate(JS_MESES)
    assert p["LC"] == [["En obra"], ["En obra"], [], []]
    assert "LC trabaja en En obra en " in pagina.locator("#aviso").inner_text()
    assert pagina.evaluate(JS_LIBRES)[:2] == ["6 libres", "6 libres"]
    assert pagina.evaluate(JS_RESUMEN)[:2] == [["En obra 1"], ["En obra 1"]]
    # Queda en la carpeta, en el archivo de este navegador, y cumple el esquema del catálogo
    sobre = _esperar_archivo(pagina, archivo, lambda s: len(s["datos"]["asignaciones"]) == 2)
    d = sobre["datos"]
    assert sobre["tipo"] == "planificacion-meses" and d["dispositivo"] == DISPOSITIVO
    assert sorted((x["mes"], x["persona"], x["proyecto"], x["activa"], x["por"]) for x in d["asignaciones"]) == [
        (meses[0], "LC", "req:908", True, "LC"), (meses[1], "LC", "req:908", True, "LC")]
    assert d["proyectos"]["req:908"]["titulo"] == "En obra"
    assert _esquemas().validar_publicacion("planificacion-meses", sobre) == []
    pagina.keyboard.press("Escape")
    assert pop.is_hidden()
    # Desde 3 proyectos en un mes, la casilla avisa en naranjo (sin impedirlo)
    _casilla(pagina, "LC", 0).click()
    pop.locator('input[data-op="c|req:907"]').check()
    pop.locator('input[data-op="c|tag:SOLO"]').check()
    assert "3 proyectos este mes" in _casilla(pagina, "LC", 0).inner_text()
    assert "mucho" in _casilla(pagina, "LC", 0).get_attribute("class")
    # Una ausencia de todo el mes saca a la persona de sus proyectos de ese mes; Ctrl Z lo deshace
    pop.locator('button[data-op="a|vacaciones"]').click()
    assert pagina.evaluate(JS_MESES)["LC"][0] == ["Vacaciones"]
    pagina.keyboard.press("Escape")
    pagina.locator("body").press("Control+z")
    assert sorted(pagina.evaluate(JS_MESES)["LC"][0]) == sorted(ACTIVOS.values())
    # La ✕ quita un proyecto con un toque
    chip = _casilla(pagina, "LC", 1).locator(".pl-chip").first
    chip.hover()
    chip.locator(".pl-quitar").click()
    assert pagina.evaluate(JS_MESES)["LC"][1] == []
    assert pop.is_hidden()
    # Al volver a abrir el portal sigue ahí (y abre en «Meses»)
    sobre = _esperar_archivo(pagina, archivo, lambda s: any(x["mes"] == meses[1] and not x["activa"] for x in s["datos"]["asignaciones"]))
    pagina.reload()
    pagina.locator('#plMeses tr[data-persona="LC"] .pl-chip').first.wait_for()
    assert sorted(pagina.evaluate(JS_MESES)["LC"][0]) == sorted(ACTIVOS.values())
    # Moverse de mes: los mismos cuatro, corridos
    pagina.locator("#plDespues").click()
    assert pagina.evaluate(JS_MESES)["LC"][0] == []
    assert not pagina.locator("#plHoy").is_disabled()
    pagina.locator("#plHoy").click()
    assert sorted(pagina.evaluate(JS_MESES)["LC"][0]) == sorted(ACTIVOS.values())
    assert not errores
    pagina.context.close()


def test_meses_resaltar_un_proyecto_arrastrar_y_lo_de_otro_computador(navegador, sitio):
    from datetime import date, timedelta
    pagina, errores = _abrir_meses(navegador, sitio, usuario="NB")
    meses = _meses(date.today())
    # Otro computador planificó: ES y MP en En obra el primer mes, ES también el segundo; RL de licencia el tercero
    pagina.evaluate(JS_ESCRIBIR_INTERCAMBIO, {"publicado/planificacion/meses/otro0001.json": _sobre_meses("otro0001", [
        {"mes": meses[0], "persona": "ES", "proyecto": "req:908", "activa": True, "t": _instante(-60), "por": "CM"},
        {"mes": meses[0], "persona": "MP", "proyecto": "tag:DEMO", "activa": True, "t": _instante(-60), "por": "CM"},
        {"mes": meses[1], "persona": "ES", "proyecto": "req:908", "activa": True, "t": _instante(-60), "por": "CM"},
        {"mes": meses[1], "persona": "XX", "proyecto": "req:908", "activa": True, "t": _instante(-60), "por": "CM"},
    ], [{"mes": meses[2], "persona": "RL", "motivo": "licencia", "t": _instante(-60), "por": "CM"}])})
    pagina.locator("#plActualizar").click()
    pagina.locator('#plMeses tr[data-persona="MP"] .pl-chip').wait_for()
    p = pagina.evaluate(JS_MESES)
    # La ficha DEMO es la del N° 908: el mismo proyecto
    assert p["ES"][:2] == [["En obra"], ["En obra"]] and p["MP"][0] == ["En obra"] and p["RL"][2] == ["Licencia médica"]
    assert "XX" not in p
    assert pagina.evaluate(JS_RESUMEN)[:2] == [["En obra 2"], ["En obra 1"]]
    assert pagina.evaluate(JS_LIBRES)[:3] == ["5 libres", "6 libres", "6 libres"]
    assert "En obra" not in pagina.locator("#plMeses .pm-sinmes").inner_text()
    # A4·2: tocar el proyecto abajo lo resalta en todas las filas y dice en qué meses y con quiénes
    pagina.locator(f'#plMeses tfoot td[data-dia="0"] .pm-res-p[data-clave="req:908"]').click()
    foco = pagina.locator("#plMeses .pm-foco")
    assert "En obra" in foco.inner_text() and "(ES y MP)" in foco.inner_text()
    assert pagina.locator("#plMeses.pm-con-foco").count() == 1
    assert pagina.locator("#plMeses .pl-chip.pm-brilla").count() == 3
    foco.locator("button").click()
    assert pagina.locator("#plMeses .pm-foco").count() == 0
    # A4·5: arrastrar un proyecto de «Sin mes» a una casilla libre lo asigna
    pagina.locator('#plMeses .pm-sinmes .pm-sm[data-clave="tag:SOLO"]').drag_to(_casilla(pagina, "NB", 1))
    assert pagina.evaluate(JS_MESES)["NB"][1] == ["Obra sin número"]
    # …y arrastrar desde una casilla lo mueve
    _casilla(pagina, "NB", 1).locator(".pl-chip").drag_to(_casilla(pagina, "CM", 2))
    p = pagina.evaluate(JS_MESES)
    assert p["NB"][1] == [] and p["CM"][2] == ["Obra sin número"]
    assert "CM trabaja en Obra sin número en " in pagina.locator("#aviso").inner_text()
    # Tocar uno de «Sin mes» y después las casillas
    pagina.locator('#plMeses .pm-sinmes .pm-sm[data-clave="req:907"]').click()
    assert pagina.locator("#plMeses .pm-sinmes .pl-arr-colocando").is_visible()
    _casilla(pagina, "LC", 0).click()
    _casilla(pagina, "LC", 3).click()
    assert pagina.locator("#plPop").is_hidden()
    assert pagina.evaluate(JS_MESES)["LC"] == [["Adjudicada sin ficha"], [], [], ["Adjudicada sin ficha"]]
    pagina.locator("#plMeses .pl-arr-listo").click()
    # En la semana, los proyectos del mes de una persona van primero en su ventanita
    pagina.locator('#plVistas .pl-vista[data-vista="personal"]').click()
    hoy = date.today()
    dia = min(hoy.weekday(), 4) if hoy.weekday() < 5 else 0
    _celda_personal(pagina, "ES", dia).click()
    primero = pagina.locator("#plPop .pl-ops li").first
    if (_semana_de(hoy)[1] + timedelta(days=dia)).strftime("%Y-%m") == meses[0]:
        assert primero.locator(".t").first.inner_text() == "En obra"
        assert "En su plan de " in primero.inner_text()
    assert not errores
    pagina.context.close()


def test_meses_en_el_telefono_un_mes_a_la_vez(navegador, sitio):
    pagina, errores = _plan_con_datos(navegador, sitio, usuario="LC", vista="personal", ancho=360, alto=740)
    pagina.locator('#plVistas .pl-vista[data-vista="meses"]').click()
    pagina.locator("#plMeses tbody tr[data-persona]").first.wait_for()
    assert pagina.locator("#plDiasMovil .pl-dia-tab").count() == 4
    vis = lambda: pagina.evaluate("""() => [...document.querySelectorAll('#plMeses thead th[data-dia]')].filter((th) => th.getClientRects().length).map((th) => th.dataset.dia)""")
    assert vis() == ["0"]
    pagina.locator("#plDiasMovil .pl-dia-tab").nth(2).click()
    assert vis() == ["2"]
    ancho = pagina.evaluate("() => [document.getElementById('vistaPlan').scrollWidth, document.getElementById('vistaPlan').clientWidth]")
    assert ancho[0] <= ancho[1], "nada se desliza de lado"
    assert not errores
    pagina.context.close()
