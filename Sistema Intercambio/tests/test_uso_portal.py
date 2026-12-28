# -*- coding: utf-8 -*-
"""uso_portal.py: suma lo que cada navegador anotó. Datos ficticios en tmp_path."""
import json
from datetime import date

import uso_portal


def _escribir(raiz, nombre, dias):
    carpeta = raiz / "publicado" / "uso-portal"
    carpeta.mkdir(parents=True, exist_ok=True)
    sobre = {"esquema": "quempin.intercambio/1", "herramienta": "portal", "generado": "2026-11-09T10:00:00-03:00",
             "datos": {"dispositivo": nombre, "dias": dias}}
    (carpeta / f"{nombre}.json").write_text(json.dumps(sobre), encoding="utf-8")


def test_suma_aperturas_y_cuenta_navegadores_desde_una_fecha(tmp_path):
    _escribir(tmp_path, "aaaaaaaa", [{"fecha": "2026-11-09", "herramienta": "planilla", "aperturas": 3},
                                     {"fecha": "2026-09-01", "herramienta": "planilla", "aperturas": 50}])
    _escribir(tmp_path, "bbbbbbbb", [{"fecha": "2026-11-08", "herramienta": "planilla", "aperturas": 1},
                                     {"fecha": "2026-11-08", "herramienta": "formulador", "aperturas": 2}])
    (tmp_path / "publicado" / "uso-portal" / "roto.json").write_text("{a medio", encoding="utf-8")
    r = uso_portal.resumen(uso_portal.leer(tmp_path), date(2026, 11, 1))
    assert r["aperturas"] == {"planilla": 4, "formulador": 2}
    assert r["navegadores"] == {"planilla": 2, "formulador": 1}
    assert r["total"] == 6 and r["activos"] == 2


def test_sin_carpeta_no_hay_datos(tmp_path):
    assert uso_portal.leer(tmp_path) == []


# ---- Analítica de uso (2026-12-18) -------------------------------------------------------------------------------

def _ev(fecha, herr, tipo, n, elemento=""):
    e = {"fecha": fecha, "herramienta": herr, "tipo": tipo, "n": n}
    if elemento:
        e["elemento"] = elemento
    return e


def test_el_resumen_semanal_suma_y_escribe_los_problemas():
    """Opción B del usuario: con los eventos de cada navegador salen los problemas para arreglar, ya escritos y
    ordenados (el más grave primero). Datos ficticios."""
    hoy = date(2026, 12, 18)
    nav1 = {"dias": [{"fecha": "2026-12-18", "herramienta": "planilla", "aperturas": 4},
                     {"fecha": "2026-12-01", "herramienta": "conexiones", "aperturas": 12},
                     {"fecha": "2026-10-01", "herramienta": "flujo-caja", "aperturas": 1}],
            "eventos": [_ev("2026-12-17", "planilla", "abre", 10, "dlgPlanilla␟Nuevo requerimiento"),
                        _ev("2026-12-17", "planilla", "termina", 3, "dlgPlanilla␟Nuevo requerimiento"),
                        _ev("2026-12-17", "ejecucion", "clic", 30, "ejGuardar␟Guardar"),
                        _ev("2026-12-17", "ejecucion", "rabia", 4, "ejGuardar␟Guardar"),
                        _ev("2026-12-16", "planilla", "muerto", 6, "pqTabla␟ficha N°"),
                        _ev("2026-12-16", "planilla", "segundos", 300),
                        _ev("2026-12-10", "planilla", "segundos", 100),
                        _ev("2026-12-16", "formulador", "carga", 3),
                        _ev("2026-12-16", "formulador", "carga-ms", 18000),
                        _ev("2026-10-01", "planilla", "rabia", 50, "viejo␟Viejo")]}       # fuera de los 28 días
    nav2 = {"dias": [{"fecha": "2026-12-15", "herramienta": "planilla", "aperturas": 1}], "eventos": []}
    errores = [{"firma": "portal|x|base.js|1", "herramienta": "portal", "mensaje": "x is undefined", "veces": 2, "personas": 1}]
    d = uso_portal.resumen_semanal([nav1, nav2], hoy, errores, {"planilla": "Requerimientos", "ejecucion": "Proyectos en ejecución"})
    v = {x["herramienta"]: x for x in d["vistas"]}
    assert v["planilla"]["aperturas7"] == 5 and v["planilla"]["aperturas28"] == 5 and v["planilla"]["navegadores28"] == 2
    assert v["planilla"]["segundos7"] == 300 and v["planilla"]["segundos28"] == 400
    assert v["formulador"]["cargaMs"] == 6000
    assert d["sinUso"] == ["flujo-caja"] and d["navegadores"] == 2
    tipos = [p["tipo"] for p in d["problemas"]]
    assert tipos[0] == "error", "un error de JavaScript va primero"
    # Conexiones: 12 aperturas en un solo día (instalación o pruebas) no es un problema: se cuentan días
    assert set(tipos) == {"error", "dialogo", "rabia", "muerto", "carga", "sin-uso"}
    titulos = {p["tipo"]: p["titulo"] for p in d["problemas"]}
    assert titulos["dialogo"] == "70 % deja «Nuevo requerimiento» sin terminar"
    assert titulos["rabia"] == "4 clics de rabia en «Guardar»"
    assert titulos["carga"] == "«formulador» tarda 6,0 s en abrir"
    assert "El Portal en general" in titulos["error"]
    assert not any("Viejo" in p["titulo"] for p in d["problemas"])
    pesos = [p["peso"] for p in d["problemas"]]
    assert pesos == sorted(pesos, reverse=True)


def test_poco_uso_no_es_un_problema():
    """Con 5 personas, pocos casos son ruido: un diálogo abierto 4 veces o 2 clics de rabia no se marcan."""
    nav = {"dias": [{"fecha": "2026-12-18", "herramienta": "planilla", "aperturas": 40}],
           "eventos": [_ev("2026-12-18", "planilla", "abre", 4, "d␟D"), _ev("2026-12-18", "planilla", "rabia", 2, "b␟B"),
                       _ev("2026-12-18", "planilla", "muerto", 4, "b␟B")]}
    assert uso_portal.resumen_semanal([nav], date(2026, 12, 18))["problemas"] == []


def test_publicar_cumple_el_esquema_y_no_lleva_usuario(tmp_path):
    _escribir(tmp_path, "aaaaaaaa", [{"fecha": date.today().isoformat(), "herramienta": "planilla", "aperturas": 2}])
    uso_portal.publicar(tmp_path)
    sobre = json.loads((tmp_path / "publicado" / "uso-portal-resumen.json").read_text(encoding="utf-8"))
    assert sobre["herramienta"] == "procesador" and sobre["datos"]["vistas"][0]["herramienta"] == "planilla"
    assert "usuario" not in json.dumps(sobre["datos"])


def test_los_nombres_salen_del_registro_del_portal():
    nombres = uso_portal.nombres_del_registro()
    assert nombres.get("planilla") and nombres.get("uso-portal") == "Uso del Portal"


def test_conexiones_cuenta_dias_distintos_y_no_aperturas():
    """2026-12-28: Conexiones salía como problema por días de instalación (25-11: 37 aperturas, 04-12: 38). Ahora
    pesa en cuántos días distintos (por navegador) se abre."""
    hoy = date(2026, 12, 18)
    un_dia = {"dias": [{"fecha": "2026-12-04", "herramienta": "conexiones", "aperturas": 38}]}
    assert not [p for p in uso_portal.resumen_semanal([un_dia], hoy)["problemas"] if p["tipo"] == "conexiones"]
    seguido = {"dias": [{"fecha": f"2026-12-{d:02d}", "herramienta": "conexiones", "aperturas": 1} for d in range(1, 9)]}
    p = [p for p in uso_portal.resumen_semanal([seguido], hoy)["problemas"] if p["tipo"] == "conexiones"]
    assert p and p[0]["titulo"] == "Conexiones se abrió en 8 días distintos"


def test_sin_uso_solo_lo_que_hoy_es_una_herramienta():
    """2026-12-28: «sin uso» traía un id viejo («proyectos») e «Ingresar avance», que vive dentro del Análisis
    Financiero (alias). Con el registro, quedan fuera."""
    nav = {"dias": [{"fecha": "2026-10-01", "herramienta": h, "aperturas": 1} for h in ("proyectos", "ingresar", "gas")]}
    registro = {"ingresar": {"alias": True}, "gas": {"nombre": "Gas natural / GLP"}}
    assert uso_portal.resumen_semanal([nav], date(2026, 12, 18), registro=registro)["sinUso"] == ["gas"]
    assert uso_portal.resumen_semanal([nav], date(2026, 12, 18))["sinUso"] == ["gas", "ingresar", "proyectos"]
