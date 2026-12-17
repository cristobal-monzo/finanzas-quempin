# -*- coding: utf-8 -*-
"""Revisión de las celdas rojas desde el Portal (2026-12-17, pedido del usuario).

El KPI «Pendientes de revisión» del tablero lleva un botón «Revisar» que abre la
vista «Revisar documentos» del Portal: la lista de las celdas rojas de Master, la
imagen de cada documento con zoom y el valor para llenar a mano.

Este módulo es la parte del Centro de Costos (dueño de sus datos, regla del
Intercambio). Lo llama el procesador cada vuelta, en su propio proceso:

  1. ``atender``: aplica los mensajes ``correccion-cc`` del buzón con
     ``corregir_valor_manual`` (respaldo, azul marino, correcciones_manuales.json y
     ERRORES.md: el mismo rastro que ``/Revision_de_Errores``). Si el Excel está
     abierto, el mensaje queda en el buzón y se reintenta.
  2. ``publicar``: ``publicado/cc-revision.json`` con las celdas rojas y
     ``publicado/cc-revision/<N° Ref>-<página>.jpg`` con la imagen de cada documento
     (PDF y HEIC → JPG, a lo sumo 3 páginas). Borra las imágenes que ya no se usan.

Solo Chile: Perú tiene su propio libro y tablero.
"""

from __future__ import annotations

import os
import re
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ_FINANZAS = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(RAIZ_FINANZAS / "Sistema Intercambio"))

import auditor_centro_costos as acc  # noqa: E402
import esquemas  # noqa: E402
import intercambio  # noqa: E402

NOMBRE = "cc-revision"              # publicado/cc-revision.json
CARPETA_IMAGENES = "cc-revision"    # publicado/cc-revision/
TIPO = "correccion-cc"
DESTINO = "centro-costos"
HERRAMIENTA = "centro-costos"
MAX_PAGINAS = 3
LADO_MAX = 2000                     # px del lado mayor: se lee bien con zoom y pesa ~300 KB
SIN_NUMERO = "N/A"                  # precedente de ERRORES.md: peajes y estacionamientos sin folio
COL_N_DOCUMENTO, COL_IVA = 5, 12


# ── Lo que está pendiente ───────────────────────────────────────────────────────

def _numero(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    return None


def _fecha(v) -> str:
    if isinstance(v, datetime):
        return v.strftime("%d-%m-%Y")
    return str(v or "").strip()


def _netos_por_documento(ws_detalle) -> dict[str, float]:
    """Neto de cada documento sumando Detalle (Master guarda fórmulas sin valor: CLAUDE.md del tablero)."""
    netos: dict[str, float] = {}
    if ws_detalle is None:
        return netos
    for r in range(2, acc.ultima_fila_datos(ws_detalle) + 1):
        n_ref = ws_detalle.cell(row=r, column=1).value
        if not isinstance(n_ref, str) or not acc.PATRON_NREF.match(n_ref):
            continue
        total = _numero(ws_detalle.cell(row=r, column=10).value)
        if total is None:
            cant = _numero(ws_detalle.cell(row=r, column=8).value)
            precio = _numero(ws_detalle.cell(row=r, column=9).value)
            total = (cant or 0) * (precio or 0)
        netos[n_ref] = netos.get(n_ref, 0) + total
    return netos


def pendientes(wb) -> list[dict]:
    """Una entrada por celda roja de Master (``acc.listar_celdas_rojas``, la misma fuente
    que el KPI del tablero), con lo que hace falta para revisarla y la ruta de su foto."""
    ws = wb["Master"]
    celdas = acc.listar_celdas_rojas(ws)
    if not celdas:
        return []
    reconciliacion_inversa = acc.construir_reconciliacion_inversa(acc.cargar_reconciliacion())
    filas, _, _ = acc.leer_master(ws)
    por_ref = {f["n_ref"]: f for f in filas}
    netos = _netos_por_documento(wb["Detalle"] if "Detalle" in wb.sheetnames else None)
    salida = []
    for c in celdas:
        r = c["fila"]
        fila = por_ref.get(c["n_ref"])
        ruta = None
        if fila:
            relativa = acc.resolver_ruta_actual(fila, reconciliacion_inversa)
            if relativa and "\\" in relativa:
                carpeta, nombre = relativa.split("\\", 1)
                candidata = acc.RAIZ_DOCS / carpeta / nombre
                ruta = candidata if candidata.exists() else None
        neto = netos.get(c["n_ref"])
        iva = _numero(ws.cell(row=r, column=COL_IVA).value)
        tipo_doc = str(ws.cell(row=r, column=6).value or "").strip()
        entrada = {
            "id": f"{c['n_ref']}-{c['columna']}",
            "nRef": c["n_ref"],
            "proyecto": str(c["proyecto"] or "").strip(),
            "campo": "n-documento" if c["columna"] == COL_N_DOCUMENTO else "iva",
            "nombreCampo": c["campo"],
            "valor": "" if c["valor_actual"] is None else str(c["valor_actual"]),
            "tipoDocumento": tipo_doc,
            "proveedor": str(ws.cell(row=r, column=8).value or ws.cell(row=r, column=7).value or "").strip(),
            "fecha": _fecha(ws.cell(row=r, column=4).value),
            "archivo": ruta.name if ruta else str(c["archivo_origen"] or ""),
            "_ruta": ruta,
        }
        if neto is not None:
            entrada["neto"] = round(neto)
            if iva is not None:
                entrada["total"] = round(neto + iva)
            if acc.es_documento_afecto(tipo_doc):
                entrada["ivaEsperado"] = round(neto * acc.TASA_IMPUESTO)
        if iva is not None:
            entrada["iva"] = round(iva)
        salida.append(entrada)
    return salida


# ── Imágenes ─────────────────────────────────────────────────────────────────

def _guardar_jpg(img, destino: Path) -> None:
    from PIL import Image
    img = img.convert("RGB")
    img.thumbnail((LADO_MAX, LADO_MAX), Image.LANCZOS)
    temporal = destino.with_name(f".{destino.name}.tmp")
    img.save(temporal, "JPEG", quality=82, optimize=True)
    os.replace(temporal, destino)


def renderizar(ruta: Path, carpeta: Path, base: str) -> list[str]:
    """El documento como JPG (cada página de un PDF, hasta MAX_PAGINAS). Devuelve los nombres."""
    carpeta.mkdir(parents=True, exist_ok=True)
    nombres = []
    ext = ruta.suffix.lower()
    if ext == ".pdf":
        import fitz
        from PIL import Image
        with fitz.open(ruta) as doc:
            for i, pagina in enumerate(doc):
                if i >= MAX_PAGINAS:
                    break
                rect = pagina.rect
                zoom = min(3.0, LADO_MAX / max(rect.width, rect.height, 1))
                pix = pagina.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                nombre = f"{base}-{i + 1}.jpg"
                _guardar_jpg(Image.frombytes("RGB", (pix.width, pix.height), pix.samples), carpeta / nombre)
                nombres.append(nombre)
    else:
        from PIL import Image, ImageOps
        if ext == ".heic":
            import pillow_heif
            pillow_heif.register_heif_opener()
        with Image.open(ruta) as img:
            nombre = f"{base}-1.jpg"
            _guardar_jpg(ImageOps.exif_transpose(img), carpeta / nombre)
            nombres.append(nombre)
    return nombres


def _firma(ruta: Path | None) -> str:
    if not ruta:
        return ""
    try:
        st = ruta.stat()
    except OSError:
        return ""
    return f"{int(st.st_mtime)}-{st.st_size}"


def _base_imagen(n_ref: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", n_ref)


# ── Publicar ────────────────────────────────────────────────────────────────

def publicar(raiz: Path, wb) -> dict:
    """Publica la lista y deja las imágenes al día. Reusa la imagen de un documento que no cambió."""
    raiz = Path(raiz)
    carpeta = raiz / intercambio.CARPETA_PUBLICADO / CARPETA_IMAGENES
    previo = intercambio.leer_publicacion(raiz, NOMBRE)
    previas = {p.get("nRef"): p for p in (((previo or {}).get("datos") or {}).get("pendientes") or [])}
    lista = pendientes(wb)
    usadas: set[str] = set()
    renderizadas = 0
    for p in lista:
        ruta = p.pop("_ruta")
        firma = _firma(ruta)
        anterior = previas.get(p["nRef"]) or {}
        imagenes = list(anterior.get("imagenes") or [])
        if not (firma and anterior.get("firmaArchivo") == firma and imagenes
                and all((carpeta / n).exists() for n in imagenes)):
            imagenes = []
            if ruta:
                try:
                    imagenes = renderizar(ruta, carpeta, _base_imagen(p["nRef"]))
                    renderizadas += 1
                except Exception as error:  # una foto dañada no frena la lista
                    print(f"[WARN] {p['nRef']}: no se pudo convertir {ruta.name}: {error}")
        p["imagenes"] = imagenes
        p["firmaArchivo"] = firma
        usadas.update(imagenes)
    intercambio.publicar(raiz, NOMBRE, HERRAMIENTA, {"pendientes": lista})
    borradas = 0
    if carpeta.is_dir():
        for f in carpeta.iterdir():
            if f.is_file() and f.name not in usadas:
                try:
                    f.unlink()
                    borradas += 1
                except OSError:
                    pass
    return {"pendientes": len(lista), "renderizadas": renderizadas, "borradas": borradas}


# ── Atender las correcciones del Portal ───────────────────────────────────────────

def _valor(m: dict):
    """El valor a escribir, o (None, motivo) si no sirve."""
    campo = m["campo"]
    if campo == "n-documento":
        if m.get("sinNumero"):
            return SIN_NUMERO, None
        v = str(m.get("valor") or "").strip()
        if not v:
            return None, "falta el N° de documento"
        if v.upper().startswith("S/N"):
            return None, "el N° sigue siendo S/N: marca «No tiene N°» o escribe el número"
        return v, None
    v = re.sub(r"[.,$\s]", "", str(m.get("valor") or ""))      # un IVA en pesos no lleva decimales
    if not re.fullmatch(r"\d{1,12}", v):
        return None, "el IVA debe ser un monto entero en pesos"
    return int(v), None


def _nota(m: dict) -> str:
    quien = (m.get("origen") or {}).get("usuario") or "sin usuario"
    texto = f"Corregido desde el Portal ({quien})"
    if m.get("sinNumero"):
        texto += ": el documento no tiene N°"
    extra = str(m.get("nota") or "").strip()
    return f"{texto}. {extra}" if extra else texto


def atender(raiz: Path) -> dict:
    """Aplica los correccion-cc del buzón. Devuelve {'aplicados', 'esperan', 'rechazados', 'sinCambios'}."""
    raiz = Path(raiz)
    mensajes, _ = intercambio.leer_buzon(raiz, destino=DESTINO, tipo=TIPO)
    r = {"aplicados": 0, "esperan": 0, "rechazados": 0, "sinCambios": 0}
    if not mensajes:
        return r
    import openpyxl
    for m in mensajes:
        errores = esquemas.validar_mensaje(m)
        if errores:
            intercambio.archivar(raiz, m, "rechazado", ["mensaje inválido: " + "; ".join(errores[:3])])
            r["rechazados"] += 1
            continue
        valor, motivo = _valor(m)
        if motivo:
            intercambio.archivar(raiz, m, "rechazado", [motivo])
            r["rechazados"] += 1
            continue
        columna = COL_N_DOCUMENTO if m["campo"] == "n-documento" else COL_IVA
        if acc.excel_esta_bloqueado(acc.RUTA_EXCEL):
            r["esperan"] += 1          # alguien tiene el Excel abierto: se reintenta la vuelta siguiente
            continue
        wb = openpyxl.load_workbook(str(acc.RUTA_EXCEL), data_only=False)
        fila = acc._mapa_filas_por_n_ref(wb["Master"]).get(m["nRef"])
        if fila is None:
            intercambio.archivar(raiz, m, "rechazado", [f"{m['nRef']} no existe en el Centro de Costos"])
            r["rechazados"] += 1
            continue
        if not acc._celda_es_roja(wb["Master"].cell(row=fila, column=columna)):
            intercambio.archivar(raiz, m, "sin-cambios", [f"{m['nRef']} ya estaba revisado"])
            r["sinCambios"] += 1
            continue
        entrada = acc.corregir_valor_manual(m["nRef"], columna, valor, nota=_nota(m))
        if entrada is None:
            r["esperan"] += 1          # no se pudo guardar (Excel abierto a mitad): sigue en el buzón
            continue
        intercambio.archivar(raiz, m, "aplicado",
                             [f"{m['nRef']} / {entrada['campo']}: {entrada['valor_anterior']} → {entrada['valor_corregido']}"])
        r["aplicados"] += 1
    return r


def ejecutar(raiz: Path) -> dict:
    """Lo que corre el procesador: atender, reflejar si hubo cambios y publicar."""
    import openpyxl
    acc.configurar_pais("CL")
    r = atender(raiz)
    if r["aplicados"]:
        acc.reflejar_a_sitio_comunicacion()
    if not acc.RUTA_EXCEL.exists():
        return {**r, "pendientes": 0, "renderizadas": 0, "borradas": 0}
    wb = openpyxl.load_workbook(str(acc.RUTA_EXCEL), data_only=False)
    return {**r, **publicar(raiz, wb)}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    import ubicacion
    raiz = Path(argv[0]) if argv else ubicacion.ubicar_intercambio()
    if raiz is None:
        print("[ERROR] No se encontró la carpeta de Intercambio.")
        return 1
    r = ejecutar(raiz)
    print(f"correcciones del Portal: {r['aplicados']} aplicada(s), {r['esperan']} esperan, "
          f"{r['rechazados']} rechazada(s), {r['sinCambios']} ya revisada(s); "
          f"{r['pendientes']} pendiente(s) publicadas, {r['renderizadas']} imagen(es) nuevas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
