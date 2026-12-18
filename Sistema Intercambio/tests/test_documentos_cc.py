# -*- coding: utf-8 -*-
"""Los documentos subidos desde el Portal llegan a la carpeta del Centro de Costos."""
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone

import pytest

import documentos_cc as dc
import intercambio


@pytest.fixture
def entorno(tmp_path):
    raiz = tmp_path / "Intercambio"
    intercambio.asegurar_carpeta(raiz)
    chile = tmp_path / "Facturas y Boletas" / "Chile"
    (chile / "280. Obra de ejemplo").mkdir(parents=True)
    (chile / "Gastos Generales").mkdir()
    return {"raiz": raiz, "raices": {"CL": chile, "PE": tmp_path / "Facturas y Boletas" / "Perú"}, "chile": chile}


def _enviar(raiz, carpeta="280. Obra de ejemplo", archivos=None, escribir=True, enviado=None, **extra):
    archivos = archivos if archivos is not None else {"Factura 1.pdf": b"%PDF-1 factura"}
    mensaje = {
        "esquema": intercambio.ESQUEMA, "id": intercambio.nuevo_id(), "tipo": dc.TIPO, "destino": dc.DESTINO,
        "origen": {"herramienta": "portal", "enviado": enviado or intercambio.ahora_iso(), "usuario": "NB"},
        "pais": "CL", "carpeta": carpeta,
        "archivos": [{"nombre": n, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()} for n, b in archivos.items()],
    }
    mensaje.update(extra)
    if escribir:
        adj = raiz / "buzon" / "adjuntos" / mensaje["id"]
        adj.mkdir(parents=True)
        for n, b in archivos.items():
            (adj / n).write_bytes(b)
    intercambio.enviar(raiz, mensaje)
    return mensaje


def _procesados(raiz):
    return [json.loads(p.read_text(encoding="utf-8")) for p in (raiz / "procesado").rglob("*.json")]


def test_copia_a_la_carpeta_del_proyecto_y_archiva(entorno):
    m = _enviar(entorno["raiz"], carpeta="280. OBRA de ejemplo")    # sin distinguir mayúsculas
    r = dc.atender(entorno["raiz"], entorno["raices"])
    assert r == {"aplicados": 1, "archivos": 1, "esperan": 0, "rechazados": 0}
    assert (entorno["chile"] / "280. Obra de ejemplo" / "Factura 1.pdf").read_bytes() == b"%PDF-1 factura"
    assert not (entorno["raiz"] / "buzon" / "adjuntos" / m["id"]).exists()
    [hecho] = _procesados(entorno["raiz"])
    assert hecho["resultado"]["estado"] == "aplicado"
    assert hecho["resultado"]["carpeta"] == "Chile/280. Obra de ejemplo"


def test_nunca_pisa_y_detecta_repetidos(entorno):
    carpeta = entorno["chile"] / "280. Obra de ejemplo"
    (carpeta / "Factura 1.pdf").write_bytes(b"otro contenido")
    (carpeta / "UMAG-001_ya_registrada.pdf").write_bytes(b"%PDF repetida")
    _enviar(entorno["raiz"], archivos={"Factura 1.pdf": b"%PDF-1 factura", "copia.pdf": b"%PDF repetida"})
    dc.atender(entorno["raiz"], entorno["raices"])
    assert (carpeta / "Factura 1.pdf").read_bytes() == b"otro contenido"
    assert (carpeta / "Factura 1 (2).pdf").read_bytes() == b"%PDF-1 factura"
    assert not (carpeta / "copia.pdf").exists()
    [hecho] = _procesados(entorno["raiz"])
    assert [a["repetido"] for a in hecho["resultado"]["archivos"]] == [False, True]


def test_espera_si_los_archivos_no_llegan_y_rechaza_a_los_7_dias(entorno):
    viejo = (datetime.now(timezone.utc) - timedelta(days=dc.DIAS_ESPERA + 1)).isoformat(timespec="seconds")
    _enviar(entorno["raiz"], escribir=False)
    _enviar(entorno["raiz"], escribir=False, enviado=viejo)
    r = dc.atender(entorno["raiz"], entorno["raices"])
    assert r["esperan"] == 1 and r["rechazados"] == 1
    assert len(list((entorno["raiz"] / "buzon").glob("*.json"))) == 1


def test_espera_si_el_archivo_llega_a_medias(entorno):
    m = _enviar(entorno["raiz"])
    (entorno["raiz"] / "buzon" / "adjuntos" / m["id"] / "Factura 1.pdf").write_bytes(b"%PDF")
    assert dc.atender(entorno["raiz"], entorno["raices"])["esperan"] == 1


def test_carpeta_inexistente_se_rechaza_salvo_nueva(entorno):
    _enviar(entorno["raiz"], carpeta="No existe")
    _enviar(entorno["raiz"], carpeta="Obra nueva", nueva=True)
    r = dc.atender(entorno["raiz"], entorno["raices"])
    assert r["rechazados"] == 1 and r["aplicados"] == 1
    assert (entorno["chile"] / "Obra nueva" / "Factura 1.pdf").is_file()
    assert not (entorno["chile"] / "No existe").exists()


def test_rechaza_rutas_y_extensiones_peligrosas(entorno):
    _enviar(entorno["raiz"], carpeta="../Excel")
    _enviar(entorno["raiz"], archivos={"planilla.xlsx": b"x"})
    r = dc.atender(entorno["raiz"], entorno["raices"])
    assert r["rechazados"] == 2
    assert not (entorno["chile"].parent / "Excel").exists()


def test_sin_el_sitio_del_cc_sincronizado_espera(entorno, tmp_path):
    _enviar(entorno["raiz"])
    r = dc.atender(entorno["raiz"], {"CL": tmp_path / "no-sincronizado"})
    assert r["esperan"] == 1
    assert len(list((entorno["raiz"] / "buzon").glob("*.json"))) == 1


def test_borra_adjuntos_huerfanos_viejos(entorno):
    base = entorno["raiz"] / "buzon" / "adjuntos"
    viejo, nuevo = base / "aaaaaaaaaaaa", base / "bbbbbbbbbbbb"
    for c in (viejo, nuevo):
        c.mkdir(parents=True)
        (c / "x.pdf").write_bytes(b"x")
    hace = time.time() - (dc.DIAS_ESPERA + 1) * 86400
    os.utime(viejo, (hace, hace))
    dc.atender(entorno["raiz"], entorno["raices"])
    assert not viejo.exists() and nuevo.exists()


def test_publica_las_carpetas(entorno):
    (entorno["chile"] / "280. Obra de ejemplo" / "f.pdf").write_bytes(b"x")
    (entorno["chile"] / "280. Obra de ejemplo" / "desktop.ini").write_bytes(b"x")
    assert dc.publicar_carpetas(entorno["raiz"], {"CL": entorno["chile"]}) == {"CL": 2}
    datos = intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION)["datos"]
    assert datos["paises"]["CL"] == [{"nombre": "280. Obra de ejemplo", "req": "280", "documentos": 1},
                                     {"nombre": "Gastos Generales", "req": None, "documentos": 0}]


# ── Rendiciones (2026-11-18) ─────────────────────────────────────────────────

def _rendicion(archivos, rid="ren0000000000001", **extra):
    docs = [{"archivo": n, "n": i + 1, "tipo": "Boleta", "numero": str(100 + i), "fecha": "02-11-2026", "detalle": "Colación", "valor": 1000 * (i + 1)}
            for i, n in enumerate(archivos)]
    r = {"id": rid, "numero": "R-20261118-1000-NB", "tipo": "recuperacion", "deudor": "Persona de Ejemplo",
         "total": 9000, "cantidad": 3, "documentos": docs}
    r.update(extra)
    return r


def test_rendicion_publica_los_datos_revisados_con_el_nombre_en_la_carpeta(entorno):
    """Una rendición con documentos de dos proyectos llega en dos mensajes con el mismo id: rendiciones.json la junta,
    con el nombre con que quedó cada archivo (« (2)» si estaba ocupado) y su carpeta."""
    carpeta = entorno["chile"] / "280. Obra de ejemplo"
    (carpeta / "R - 1 Boleta 100.jpg").write_bytes(b"otra foto con el mismo nombre")
    a = {"R - 1 Boleta 100.jpg": b"\xff\xd8 foto 1", "R - 2 Boleta 101.pdf": b"%PDF boleta 2"}
    b = {"R - 3 Factura 7.jpg": b"\xff\xd8 foto 3"}
    ra = _rendicion(list(a))
    rb = _rendicion(list(b))
    rb["documentos"][0].update(n=3, tipo="Factura", numero="7", proveedor="Ferretería Ejemplo SpA", rut="76.111.111-6", valor=6000)
    _enviar(entorno["raiz"], archivos=a, rendicion=ra)
    _enviar(entorno["raiz"], carpeta="Gastos Generales", archivos=b, rendicion=rb)
    r = dc.atender(entorno["raiz"], entorno["raices"])
    assert r == {"aplicados": 2, "archivos": 3, "esperan": 0, "rechazados": 0}
    pub = intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES)
    [ren] = pub["datos"]["rendiciones"]
    assert ren["id"] == "ren0000000000001" and ren["total"] == 9000 and ren["usuario"] == "NB" and ren["deudor"] == "Persona de Ejemplo"
    docs = {d["n"]: d for d in ren["documentos"]}
    assert docs[1]["archivo"] == "R - 1 Boleta 100 (2).jpg" and docs[1]["carpeta"] == "280. Obra de ejemplo"
    assert (carpeta / docs[1]["archivo"]).read_bytes() == b"\xff\xd8 foto 1"
    assert docs[3]["carpeta"] == "Gastos Generales" and docs[3]["proveedor"] == "Ferretería Ejemplo SpA" and docs[3]["valor"] == 6000
    assert [d["n"] for d in ren["documentos"]] == [1, 2, 3]

    # Reenviada (el Portal falló a medias y se envió otra vez): los archivos salen repetidos y no se duplica nada
    _enviar(entorno["raiz"], archivos=a, rendicion=_rendicion(list(a)))
    assert dc.atender(entorno["raiz"], entorno["raices"])["archivos"] == 0
    [ren2] = intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES)["datos"]["rendiciones"]
    assert len(ren2["documentos"]) == 3


def test_rendicion_con_un_documento_que_no_viene_se_rechaza(entorno):
    _enviar(entorno["raiz"], archivos={"boleta.jpg": b"\xff\xd8 foto"}, rendicion=_rendicion(["otra.jpg"]))
    r = dc.atender(entorno["raiz"], entorno["raices"])
    assert r["rechazados"] == 1
    [hecho] = _procesados(entorno["raiz"])
    assert "no vienen en el envío" in hecho["resultado"]["detalle"][0]
    assert intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES) is None


def test_rendicion_que_no_cumple_el_esquema_se_rechaza(entorno):
    malo = _rendicion(["boleta.jpg"])
    malo["documentos"][0]["fecha"] = "2026-11-02"           # el Centro de Costos usa DD-MM-AAAA
    _enviar(entorno["raiz"], archivos={"boleta.jpg": b"\xff\xd8 foto"}, rendicion=malo)
    assert dc.atender(entorno["raiz"], entorno["raices"])["rechazados"] == 1


def test_sin_rendicion_no_se_publica_rendiciones(entorno):
    _enviar(entorno["raiz"])
    dc.atender(entorno["raiz"], entorno["raices"])
    assert intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES) is None


def test_rendicion_con_su_pdf_lo_deja_en_publicado_y_no_en_la_carpeta(entorno):
    """El PDF de la rendición (va adjunto en el correo, 2026-11-18): viaja con un mensaje, espera si aún no llega, queda
    en publicado/rendiciones/<N°>.pdf y no se copia a la carpeta del proyecto (no es un documento a registrar)."""
    pdf = b"%PDF-1.4 rendicion completa"
    meta = {"nombre": "Recuperación de Gastos Persona - Nov.pdf", "bytes": len(pdf), "sha256": hashlib.sha256(pdf).hexdigest()}
    a = {"R - 1 Boleta 100.jpg": b"\xff\xd8 foto 1"}
    m = _enviar(entorno["raiz"], archivos=a, rendicion=_rendicion(list(a), cantidad=1, total=1000, pdf=meta))
    # El PDF aún no sincroniza: el mensaje espera
    assert dc.atender(entorno["raiz"], entorno["raices"])["esperan"] == 1
    (entorno["raiz"] / "buzon" / "adjuntos" / m["id"] / meta["nombre"]).write_bytes(pdf)
    assert dc.atender(entorno["raiz"], entorno["raices"])["aplicados"] == 1
    [ren] = intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES)["datos"]["rendiciones"]
    assert ren["pdf"] == "rendiciones/R-20261118-1000-NB.pdf"
    assert (entorno["raiz"] / "publicado" / ren["pdf"]).read_bytes() == pdf
    assert not list((entorno["chile"] / "280. Obra de ejemplo").glob("*.pdf"))


# ── El pago de una rendición (2026-12-09) ────────────────────────────────────

def _rendicion_publicada(entorno):
    a = {"R - 1 Boleta 100.jpg": b"\xff\xd8 foto 1"}
    _enviar(entorno["raiz"], archivos=a, rendicion=_rendicion(list(a), cantidad=1, total=1000))
    dc.atender(entorno["raiz"], entorno["raices"])
    return "ren0000000000001"


def _pago(raiz, rid="ren0000000000001", usuario="NB", enviado=None, **cuerpo):
    cuerpo.setdefault("pago", {"fecha": "2026-12-09", "referencia": "  Transf. 123  "})
    m = {"esquema": intercambio.ESQUEMA, "id": intercambio.nuevo_id(), "tipo": dc.TIPO_PAGO, "destino": dc.DESTINO,
         "origen": {"herramienta": "portal", "enviado": enviado or intercambio.ahora_iso(), "usuario": usuario},
         "rendicion": {"id": rid}}
    m.update(cuerpo)
    if cuerpo.get("anula"):
        m.pop("pago", None)
    intercambio.enviar(raiz, m)
    return m


def _ren(raiz):
    return intercambio.leer_publicacion(raiz, dc.PUBLICACION_RENDICIONES)["datos"]["rendiciones"][0]


def test_un_revisor_registra_el_pago_y_queda_en_el_registro(entorno):
    rid = _rendicion_publicada(entorno)
    _pago(entorno["raiz"], rid)
    assert dc.atender_pagos(entorno["raiz"]) == {"aplicados": 1, "esperan": 0, "rechazados": 0}
    pago = _ren(entorno["raiz"])["pago"]
    assert pago["fecha"] == "2026-12-09" and pago["usuario"] == "NB" and pago["referencia"] == "Transf. 123" and pago["registrado"]
    assert [h["resultado"]["estado"] for h in _procesados(entorno["raiz"]) if h["tipo"] == dc.TIPO_PAGO] == ["aplicado"]


def test_pagar_dos_veces_no_cambia_el_primer_pago(entorno):
    rid = _rendicion_publicada(entorno)
    _pago(entorno["raiz"], rid)
    dc.atender_pagos(entorno["raiz"])
    _pago(entorno["raiz"], rid, pago={"fecha": "2026-12-15"})
    dc.atender_pagos(entorno["raiz"])
    assert _ren(entorno["raiz"])["pago"]["fecha"] == "2026-12-09"
    estados = sorted(h["resultado"]["estado"] for h in _procesados(entorno["raiz"]) if h["tipo"] == dc.TIPO_PAGO)
    assert estados == ["aplicado", "sin-cambios"]


def test_quien_no_es_revisor_no_registra_pagos(entorno):
    rid = _rendicion_publicada(entorno)
    _pago(entorno["raiz"], rid, usuario="LC")
    assert dc.atender_pagos(entorno["raiz"])["rechazados"] == 1
    assert "pago" not in _ren(entorno["raiz"])


def test_anular_el_pago_lo_quita_y_sin_pago_no_hay_nada_que_anular(entorno):
    rid = _rendicion_publicada(entorno)
    _pago(entorno["raiz"], rid, anula=True)
    dc.atender_pagos(entorno["raiz"])
    assert "pago" not in _ren(entorno["raiz"])        # sin-cambios: no tenía
    _pago(entorno["raiz"], rid)
    dc.atender_pagos(entorno["raiz"])
    assert "pago" in _ren(entorno["raiz"])
    _pago(entorno["raiz"], rid, anula=True)
    assert dc.atender_pagos(entorno["raiz"])["aplicados"] == 1
    assert "pago" not in _ren(entorno["raiz"])


def test_el_pago_de_una_rendicion_aun_no_publicada_espera_y_a_los_7_dias_se_rechaza(entorno):
    _pago(entorno["raiz"], "ren-que-no-llega")
    assert dc.atender_pagos(entorno["raiz"]) == {"aplicados": 0, "esperan": 1, "rechazados": 0}
    viejo = datetime.now(timezone.utc) + timedelta(days=8)
    assert dc.atender_pagos(entorno["raiz"], ahora=viejo)["rechazados"] == 1


def test_el_correo_y_un_reenvio_conservan_el_pago(entorno):
    rid = _rendicion_publicada(entorno)
    _pago(entorno["raiz"], rid)
    dc.atender_pagos(entorno["raiz"])
    a = {"R - 1 Boleta 100.jpg": b"\xff\xd8 foto 1"}
    _enviar(entorno["raiz"], archivos=a, rendicion=_rendicion(list(a), cantidad=1, total=1000))
    dc.atender(entorno["raiz"], entorno["raices"])
    assert _ren(entorno["raiz"])["pago"]["fecha"] == "2026-12-09"


# ── Pagar con el comprobante y aviso por correo (2026-12-18, «Pagar rendiciones» del Portal) ─────────────────────

def _pago_con_comprobante(raiz, rid, datos=b"\x89PNG pantallazo", escribir=True, usuario="CM"):
    meta = {"nombre": "comprobante.png", "bytes": len(datos), "sha256": hashlib.sha256(datos).hexdigest()}
    m = _pago(raiz, rid, usuario=usuario, pago={"fecha": "2026-12-18", "referencia": "778899"}, comprobante=meta,
              aviso={"para": ["persona@ejemplo.cl"]})
    if escribir:
        adj = raiz / "buzon" / "adjuntos" / m["id"]
        adj.mkdir(parents=True, exist_ok=True)
        (adj / meta["nombre"]).write_bytes(datos)
    return m


def test_cm_es_revisor_de_pagos():
    assert "CM" in dc.REVISORES_PAGO and "NB" in dc.REVISORES_PAGO


def test_el_pago_con_comprobante_espera_el_archivo_y_lo_guarda_con_el_aviso(entorno):
    rid = _rendicion_publicada(entorno)
    m = _pago_con_comprobante(entorno["raiz"], rid, escribir=False)
    assert dc.atender_pagos(entorno["raiz"]) == {"aplicados": 0, "esperan": 1, "rechazados": 0}   # OneDrive aún no lo baja
    adj = entorno["raiz"] / "buzon" / "adjuntos" / m["id"]
    adj.mkdir(parents=True)
    (adj / "comprobante.png").write_bytes(b"\x89PNG pantallazo")
    assert dc.atender_pagos(entorno["raiz"]) == {"aplicados": 1, "esperan": 0, "rechazados": 0}
    pago = _ren(entorno["raiz"])["pago"]
    assert pago["usuario"] == "CM" and pago["aviso"] == {"para": ["persona@ejemplo.cl"]}
    assert pago["comprobante"] == "rendiciones/R-20261118-1000-NB/comprobante-pago.png"
    assert (entorno["raiz"] / "publicado" / pago["comprobante"]).read_bytes() == b"\x89PNG pantallazo"
    assert not adj.exists()                     # el adjunto se borra al atenderlo


def test_sin_comprobante_a_los_7_dias_se_rechaza_y_quien_no_es_revisor_no_deja_adjuntos(entorno):
    rid = _rendicion_publicada(entorno)
    _pago_con_comprobante(entorno["raiz"], rid, escribir=False)
    viejo = datetime.now(timezone.utc) + timedelta(days=8)
    assert dc.atender_pagos(entorno["raiz"], ahora=viejo)["rechazados"] == 1
    m = _pago_con_comprobante(entorno["raiz"], rid, usuario="LC")
    assert dc.atender_pagos(entorno["raiz"])["rechazados"] == 1
    assert not (entorno["raiz"] / "buzon" / "adjuntos" / m["id"]).exists()
    assert "pago" not in _ren(entorno["raiz"])


# ── Editar una rendición que aún no se paga (2026-12-09): versión nueva que reemplaza a la anterior ─────────────────

def _version_nueva(entorno, rid="ren0000000000002", reemplaza_id="ren0000000000001", valor_extra=0):
    a = {"R2 - 1 Boleta 100.jpg": b"\xff\xd8 foto corregida"}
    ren = _rendicion(list(a), rid=rid, numero="R-20261210-0900-NB", cantidad=1, total=1000 + valor_extra,
                     reemplaza={"id": reemplaza_id, "numero": "R-20261118-1000-NB"})
    ren["documentos"][0]["valor"] = 1000 + valor_extra
    return _enviar(entorno["raiz"], archivos=a, rendicion=ren)


def _lista(raiz):
    return {r["id"]: r for r in intercambio.leer_publicacion(raiz, dc.PUBLICACION_RENDICIONES)["datos"]["rendiciones"]}


def test_cada_documento_deja_una_copia_para_poder_corregir_la_rendicion(entorno):
    _rendicion_publicada(entorno)
    [doc] = _ren(entorno["raiz"])["documentos"]
    assert doc["copia"] == "rendiciones/R-20261118-1000-NB/R - 1 Boleta 100.jpg"
    assert (entorno["raiz"] / "publicado" / doc["copia"]).read_bytes() == b"\xff\xd8 foto 1"


def test_la_version_corregida_reemplaza_a_la_anterior(entorno):
    _rendicion_publicada(entorno)
    _version_nueva(entorno, valor_extra=500)
    assert dc.atender(entorno["raiz"], entorno["raices"])["aplicados"] == 1
    lista = _lista(entorno["raiz"])
    nueva, vieja = lista["ren0000000000002"], lista["ren0000000000001"]
    assert nueva["reemplaza"] == {"id": "ren0000000000001", "numero": "R-20261118-1000-NB"} and "reemplazada" not in nueva
    assert vieja["reemplazada"]["id"] == "ren0000000000002" and vieja["reemplazada"]["numero"] == "R-20261210-0900-NB"


def test_no_se_puede_reemplazar_una_rendicion_pagada_ni_dos_veces(entorno):
    _rendicion_publicada(entorno)
    _pago(entorno["raiz"])
    dc.atender_pagos(entorno["raiz"])
    _version_nueva(entorno)
    assert dc.atender(entorno["raiz"], entorno["raices"])["rechazados"] == 1
    [rechazado] = [h for h in _procesados(entorno["raiz"]) if h["tipo"] == dc.TIPO and h["resultado"]["estado"] == "rechazado"]
    assert "ya está pagada" in rechazado["resultado"]["detalle"][0]
    assert "ren0000000000002" not in _lista(entorno["raiz"])
    # Sin pago: una versión la reemplaza; otra versión distinta de la misma rendición ya no puede
    _pago(entorno["raiz"], anula=True)
    dc.atender_pagos(entorno["raiz"])
    _version_nueva(entorno)
    assert dc.atender(entorno["raiz"], entorno["raices"])["aplicados"] == 1
    _version_nueva(entorno, rid="ren0000000000003")
    assert dc.atender(entorno["raiz"], entorno["raices"])["rechazados"] == 1


def test_completar_copias_de_las_rendiciones_anteriores_desde_la_carpeta_del_cc(entorno):
    _rendicion_publicada(entorno)
    # Una rendición de antes de las copias: sin «copia» en su documento
    pub = intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES)["datos"]
    del pub["rendiciones"][0]["documentos"][0]["copia"]
    intercambio.publicar(entorno["raiz"], dc.PUBLICACION_RENDICIONES, "procesador", pub)
    import shutil
    shutil.rmtree(entorno["raiz"] / "publicado" / "rendiciones")
    assert dc.completar_copias(entorno["raiz"], entorno["raices"]) == 1
    [doc] = _ren(entorno["raiz"])["documentos"]
    assert (entorno["raiz"] / "publicado" / doc["copia"]).read_bytes() == b"\xff\xd8 foto 1"
    assert dc.completar_copias(entorno["raiz"], entorno["raices"]) == 0          # idempotente


def test_completar_copias_deja_las_pagadas_como_estan(entorno):
    _rendicion_publicada(entorno)
    _pago(entorno["raiz"])
    dc.atender_pagos(entorno["raiz"])
    pub = intercambio.leer_publicacion(entorno["raiz"], dc.PUBLICACION_RENDICIONES)["datos"]
    del pub["rendiciones"][0]["documentos"][0]["copia"]
    intercambio.publicar(entorno["raiz"], dc.PUBLICACION_RENDICIONES, "procesador", pub)
    assert dc.completar_copias(entorno["raiz"], entorno["raices"]) == 0
