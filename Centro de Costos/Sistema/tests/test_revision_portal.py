"""«Revisar documentos» del Portal (2026-12-17): publicar las celdas rojas con su imagen y aplicar los correccion-cc."""
import json
from pathlib import Path

import openpyxl
import pytest

import auditor_centro_costos as acc
import revision_portal as rp
import intercambio


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    docs = tmp_path / "Facturas y Boletas" / "Chile"
    (docs / "Obra").mkdir(parents=True)
    ruta_excel = tmp_path / "Centro de Costos.xlsx"
    monkeypatch.setattr(acc, "RUTA_EXCEL", ruta_excel)
    monkeypatch.setattr(acc, "RAIZ_DOCS", docs)
    monkeypatch.setattr(acc, "RUTA_RECONCILIACION", tmp_path / "reconciliacion.json")
    monkeypatch.setattr(acc, "RUTA_CORRECCIONES", tmp_path / "correcciones_manuales.json")
    monkeypatch.setattr(acc, "RUTA_ERRORES_MD", tmp_path / "ERRORES.md")
    monkeypatch.setattr(acc, "RUTA_BACKUPS", tmp_path / "Respaldos")
    (tmp_path / "ERRORES.md").write_text("# Errores\n", encoding="utf-8")
    raiz = tmp_path / "Intercambio"
    intercambio.asegurar_carpeta(raiz)

    # Un PDF de 2 páginas para el documento del N° ilegible
    import fitz
    with fitz.open() as pdf:
        for _ in range(2):
            pdf.new_page(width=300, height=400).insert_text((40, 60), "BOLETA 4711")
        pdf.save(str(docs / "Obra" / "900-001_Peaje_01-12-2026.pdf"))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master"
    for c, h in enumerate(acc.ENCABEZADOS_MASTER, 1):
        ws.cell(row=1, column=c, value=h)
    filas = [
        ("900-001", "S/N (peaje)", "Boleta", 0, "Obra\\900-001_Peaje_01-12-2026.pdf", 5),
        ("900-002", "777", "Factura", 999, "Obra\\no-existe.pdf", 12),
        ("900-003", "888", "Factura", 190, "Obra\\otro.pdf", None),       # sin celda roja: no aparece
    ]
    for r, (ref, ndoc, tipo, iva, archivo, roja) in enumerate(filas, 2):
        ws.cell(row=r, column=1, value=ref)
        ws.cell(row=r, column=2, value="Obra")
        ws.cell(row=r, column=4, value="01-12-2026")
        ws.cell(row=r, column=5, value=ndoc)
        ws.cell(row=r, column=6, value=tipo)
        ws.cell(row=r, column=7, value="Prov")
        ws.cell(row=r, column=8, value="Proveedor SpA")
        ws.cell(row=r, column=12, value=iva)
        ws.cell(row=r, column=15, value=archivo)
        if roja:
            ws.cell(row=r, column=roja).font = acc.ROJO_FONT
    wd = wb.create_sheet("Detalle")
    for c, h in enumerate(acc.ENCABEZADOS_DETALLE, 1):
        wd.cell(row=1, column=c, value=h)
    for r, (ref, total) in enumerate([("900-001", 3000), ("900-002", 1000), ("900-002", 4000)], 2):
        wd.cell(row=r, column=1, value=ref)
        wd.cell(row=r, column=10, value=total)
    wb.save(str(ruta_excel))
    return raiz


def _publicar(raiz):
    return rp.publicar(raiz, openpyxl.load_workbook(str(acc.RUTA_EXCEL)))


def _datos(raiz):
    return intercambio.leer_publicacion(raiz, rp.NOMBRE)["datos"]["pendientes"]


def _mensaje(raiz, **cuerpo):
    m = {"esquema": "quempin.intercambio/1", "id": intercambio.nuevo_id(), "tipo": rp.TIPO, "destino": rp.DESTINO,
         "origen": {"herramienta": "portal", "usuario": "NB", "enviado": intercambio.ahora_iso()}, **cuerpo}
    intercambio.enviar(raiz, m)
    return m


def _procesados(raiz):
    return [json.loads(p.read_text(encoding="utf-8")) for p in (raiz / "procesado").rglob("*.json")]


def test_publica_las_celdas_rojas_con_neto_iva_esperado_e_imagenes(entorno):
    r = _publicar(entorno)
    assert r["pendientes"] == 2 and r["renderizadas"] == 1
    lista = {p["nRef"]: p for p in _datos(entorno)}
    assert set(lista) == {"900-001", "900-002"}
    peaje = lista["900-001"]
    assert peaje["campo"] == "n-documento" and peaje["valor"] == "S/N (peaje)"
    assert peaje["imagenes"] == ["900-001-1.jpg", "900-001-2.jpg"]
    assert all((entorno / "publicado" / "cc-revision" / n).stat().st_size > 0 for n in peaje["imagenes"])
    assert "ivaEsperado" not in peaje            # una boleta no lleva IVA esperado
    fac = lista["900-002"]
    assert fac["campo"] == "iva" and fac["neto"] == 5000 and fac["iva"] == 999 and fac["ivaEsperado"] == 950
    assert fac["total"] == 5999 and fac["imagenes"] == []     # el archivo no está: la lista sigue igual


def test_la_segunda_vuelta_no_rehace_las_imagenes_y_borra_las_que_sobran(entorno):
    _publicar(entorno)
    sobra = entorno / "publicado" / "cc-revision" / "viejo-1.jpg"
    sobra.write_bytes(b"x")
    r = _publicar(entorno)
    assert r["renderizadas"] == 0 and r["borradas"] == 1 and not sobra.exists()


def test_aplica_el_n_de_documento_con_rastro_y_lo_saca_de_la_lista(entorno):
    _publicar(entorno)
    _mensaje(entorno, nRef="900-001", campo="n-documento", valor="4711", valorAnterior="S/N (peaje)")
    r = rp.atender(entorno)
    assert r["aplicados"] == 1
    ws = openpyxl.load_workbook(str(acc.RUTA_EXCEL))["Master"]
    assert ws.cell(row=2, column=5).value == "4711"
    assert ws.cell(row=2, column=5).font.color.rgb.upper().endswith(acc.NAVY_OSCURO)
    assert "Corregido desde el Portal (NB)" in ws.cell(row=2, column=5).comment.text
    assert json.loads(acc.RUTA_CORRECCIONES.read_text(encoding="utf-8"))[0]["valor_corregido"] == "4711"
    assert _procesados(entorno)[0]["resultado"]["estado"] == "aplicado"
    _publicar(entorno)
    assert [p["nRef"] for p in _datos(entorno)] == ["900-002"]
    assert not list((entorno / "publicado" / "cc-revision").glob("900-001-*.jpg"))


def test_sin_numero_escribe_na(entorno):
    _mensaje(entorno, nRef="900-001", campo="n-documento", sinNumero=True)
    assert rp.atender(entorno)["aplicados"] == 1
    assert openpyxl.load_workbook(str(acc.RUTA_EXCEL))["Master"].cell(row=2, column=5).value == "N/A"


def test_el_iva_se_escribe_como_entero(entorno):
    _mensaje(entorno, nRef="900-002", campo="iva", valor="1.000")
    assert rp.atender(entorno)["aplicados"] == 1
    assert openpyxl.load_workbook(str(acc.RUTA_EXCEL))["Master"].cell(row=3, column=12).value == 1000


@pytest.mark.parametrize("cuerpo,motivo", [
    ({"nRef": "900-001", "campo": "n-documento", "valor": ""}, "falta el N°"),
    ({"nRef": "900-001", "campo": "n-documento", "valor": "S/N (otro)"}, "sigue siendo S/N"),
    ({"nRef": "900-002", "campo": "iva", "valor": "mil"}, "monto entero"),
    ({"nRef": "999-001", "campo": "iva", "valor": "100"}, "no existe"),
])
def test_rechaza_lo_que_no_sirve_sin_tocar_el_excel(entorno, cuerpo, motivo):
    antes = acc.RUTA_EXCEL.read_bytes()
    _mensaje(entorno, **cuerpo)
    assert rp.atender(entorno)["rechazados"] == 1
    assert acc.RUTA_EXCEL.read_bytes() == antes
    res = _procesados(entorno)[0]["resultado"]
    assert res["estado"] == "rechazado" and motivo in " ".join(res["detalle"])


def test_una_celda_ya_revisada_queda_sin_cambios(entorno):
    _mensaje(entorno, nRef="900-003", campo="n-documento", valor="123")
    assert rp.atender(entorno)["sinCambios"] == 1
    assert openpyxl.load_workbook(str(acc.RUTA_EXCEL))["Master"].cell(row=4, column=5).value == "888"


def test_con_el_excel_abierto_el_mensaje_espera_en_el_buzon(entorno, monkeypatch):
    monkeypatch.setattr(acc, "excel_esta_bloqueado", lambda ruta: True)
    _mensaje(entorno, nRef="900-001", campo="n-documento", valor="4711")
    assert rp.atender(entorno)["esperan"] == 1
    assert len(intercambio.leer_buzon(entorno, destino=rp.DESTINO, tipo=rp.TIPO)[0]) == 1
    assert not _procesados(entorno)
