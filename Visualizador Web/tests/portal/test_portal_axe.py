# -*- coding: utf-8 -*-
"""axe-core dentro de la suite (pedido del usuario 2026-12-18): el Inicio y cada vista propia del Portal, en tema
claro y oscuro, sin problemas de accesibilidad. Las herramientas en marco (tableros, Formulador) quedan fuera: tienen
su propio documento. axe-core 4.14.1 (MPL-2.0) está en vendor/axe.min.js, verificado contra la integridad de npm."""
import pytest

from portal_comun import *  # noqa: F401,F403

AXE = (Path(__file__).resolve().parent / "vendor" / "axe.min.js").read_text(encoding="utf-8")

# Las vistas propias del Portal que se abren desde el menú (tipo «vista» en el registro, sin las ocultas).
VISTAS = [h["nombre"] for h in _registro()["herramientas"] if h.get("tipo") == "vista" and h.get("grupo") != "oculto"]
# Las vistas solo para el administrador («Uso del Portal», 2026-12-18) se revisan con su usuario: sin él no aparecen
SOLO_ADMIN = {h["nombre"] for h in _registro()["herramientas"] if h.get("soloAdmin")}

JS_AXE = """async () => {
    const r = await axe.run({ exclude: [['iframe']] }, {
        iframes: false,
        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'best-practice'] },
        resultTypes: ['violations'],
    });
    return r.violations.map(v => ({ regla: v.id, impacto: v.impact,
        donde: v.nodes.slice(0, 3).map(n => n.target.join(' ') + ' → ' + (n.failureSummary || '').split('\\n').slice(-1)[0]) }));
}"""


def _axe(pagina, tema):
    pagina.evaluate("t => document.documentElement.setAttribute('data-theme', t)", tema)
    pagina.wait_for_timeout(150)  # los colores con transición terminan de cambiar
    if not pagina.evaluate("typeof axe === 'object'"):
        pagina.add_script_tag(content=AXE)
    return pagina.evaluate(JS_AXE)


def _informe(problemas):
    return "\n".join(f"  [{p['impacto']}] {p['regla']}: " + " | ".join(p["donde"]) for p in problemas)


@pytest.mark.parametrize("tema", ["light", "dark"])
@pytest.mark.parametrize("vista", ["Inicio"] + VISTAS)
def test_axe_sin_problemas(navegador, sitio, vista, tema):
    pagina, errores = _portal_con_datos(navegador, sitio, usuario=_registro()["administradores"][0] if vista in SOLO_ADMIN else None)
    if vista != "Inicio":
        _menu(pagina, vista)
        pagina.wait_for_timeout(600)  # la vista termina de dibujar sus datos
    problemas = _axe(pagina, tema)
    pagina.context.close()
    assert not problemas, f"axe en «{vista}» ({tema}):\n{_informe(problemas)}"
    assert not errores
