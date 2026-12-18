"""
correo_rendiciones.py -- Correo automático de cada rendición enviada desde el Portal.

Pedido del usuario (2026-11-18): «Enviar rendición» la guarda en el registro de
rendiciones y envía un correo automático, muy ejecutivo, a los destinatarios
de ``rendiciones_destinatarios.json``. El correo dice que es automático, el
monto total, el período (del documento más antiguo al más reciente) y la
persona, con nombre y apellido.

- El registro es ``publicado/rendiciones.json`` (lo escribe documentos_cc.py).
  Este paso le agrega a cada rendición ``correo`` (fecha, para y estado): el
  Portal lo muestra en «Registro de rendiciones».
- Un correo por rendición, una sola vez (``rendiciones_estado_correos.json``,
  gitignoreado). Una rendición con documentos en varias carpetas llega en
  varios mensajes: se espera hasta que lleguen todos o pasen ESPERA_INCOMPLETA
  desde que se envió; entonces sale con lo que llegó y lo dice.
- **Siempre con el PDF adjunto** (pedido del usuario, 2026-11-18: «para la revisión de Nicolás y de Gonzalo»):
  el Portal lo arma al enviar y documentos_cc.py lo deja en publicado/rendiciones/. Sin PDF el correo no
  sale: espera, y pasado ESPERA_INCOMPLETA el paso falla en estado.json con el N° de la rendición.
- Una rendición enviada hace más de DIAS_MAX días no genera correo (un equipo
  nuevo, sin el registro de lo enviado, no reenvía lo antiguo).
- Sale por Outlook de este equipo (``enviar_correo_outlook.ps1``), a cualquier
  hora: la persona espera su correo al enviar.
- **Aviso de pago** (pedido del usuario, 2026-12-18): cuando un revisor paga una
  rendición en «Pagar rendiciones» del Portal con el pantallazo de la
  transferencia, el pago lleva ``aviso.para`` (quien rindió) y aquí sale un
  correo «Rendición pagada» a esa persona y a los destinatarios de siempre, con
  el comprobante adjunto. Una vez por pago (``pagos`` del registro local y
  ``aviso.fecha`` en rendiciones.json). Las rendiciones antiguas marcadas
  pagadas sin aviso no generan correo.

Uso:
    py -3.14 correo_rendiciones.py status          # qué se enviaría ahora, sin enviar
    py -3.14 correo_rendiciones.py vista [ruta]    # escribe el próximo correo como .html, sin enviar
    py -3.14 correo_rendiciones.py enviar          # envía lo pendiente (lo hace el procesador)
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import intercambio  # noqa: E402

PUBLICACION = "rendiciones"
RUTA_REGISTRO = AQUI / "rendiciones_estado_correos.json"          # lo enviado (gitignoreado)
RUTA_DESTINATARIOS = AQUI / "rendiciones_destinatarios.json"      # a quién (gitignoreado)
DIAS_MAX = 14
ESPERA_INCOMPLETA = timedelta(hours=2)
URL_PORTAL = "https://cristobal-monzo.github.io/finanzas-quempin/portal/#/rendiciones"
TIPOS = {"vale": "Vale a rendir", "recuperacion": "Recuperación de gastos", "caja": "Caja chica"}
NARANJO, GRIS = "#ff5100", "#555555"
MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre")
_CORREO = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class ErrorCorreo(Exception):
    """No se pudo entregar el correo."""


def _leer(ruta: Path) -> dict:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def destinatarios(ruta: Path | None = None) -> list[str]:
    para = [str(x).strip() for x in _leer(ruta or RUTA_DESTINATARIOS).get("para") or [] if isinstance(x, str)]
    return [x for x in para if _CORREO.match(x)]


def _fecha(texto: str):
    try:
        return datetime.strptime(texto, "%d-%m-%Y")
    except (TypeError, ValueError):
        return None


def _momento(texto: str | None):
    """Un instante con zona horaria (sin zona = la de este equipo): se compara igual en cualquier equipo."""
    try:
        return _con_zona(datetime.fromisoformat(str(texto).replace("Z", "+00:00")))
    except (TypeError, ValueError):
        return None


def _con_zona(m: datetime) -> datetime:
    return m if m.tzinfo else m.astimezone()


def pesos(n) -> str:
    return "$ " + f"{int(round(n or 0)):,}".replace(",", ".")


def periodo(ren: dict) -> tuple[str, str] | None:
    """Del documento más antiguo al más reciente: (desde, hasta) en dd-mm-aaaa."""
    fechas = sorted(f for f in (_fecha(d.get("fecha")) for d in ren.get("documentos") or []) if f)
    if not fechas:
        return None
    return fechas[0].strftime("%d-%m-%Y"), fechas[-1].strftime("%d-%m-%Y")


def texto_periodo(ren: dict) -> str:
    p = periodo(ren)
    if not p:
        return ren.get("periodo") or "sin fecha"
    return f"el {p[0]}" if p[0] == p[1] else f"del {p[0]} al {p[1]}"


def persona(ren: dict) -> str:
    return " ".join(str(ren.get("deudor") or "").split()) or "(sin nombre)"


def por_proyecto(ren: dict) -> list[tuple[str, int, int]]:
    """(carpeta, documentos, monto) de lo que llegó, de mayor a menor monto."""
    suma: dict[str, list[int]] = {}
    for d in ren.get("documentos") or []:
        s = suma.setdefault(d.get("carpeta") or "(sin carpeta)", [0, 0])
        s[0] += 1
        s[1] += int(d.get("valor") or 0)
    return sorted(((c, n, v) for c, (n, v) in suma.items()), key=lambda x: -x[2])


def ruta_pdf(raiz: Path, ren: dict) -> Path | None:
    """El PDF de la rendición, si ya está en publicado/rendiciones/."""
    rel = str(ren.get("pdf") or "")
    if not re.match(r"^rendiciones/[^/\\]+\.pdf$", rel):
        return None
    ruta = raiz / intercambio.CARPETA_PUBLICADO / rel
    return ruta if ruta.is_file() and ruta.stat().st_size > 0 else None


def codigo_corto(numero: str) -> str:
    """El N° R-AAAAMMDD-HHMM-XX queda en MMDD-HHMM; uno escrito a mano, limpio y corto."""
    m = re.match(r"^R-\d{4}(\d{4})-(\d{4})", numero or "")
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return re.sub(r"[^\w\-]+", "", numero or "")[:12]


def mes_rendicion(ren: dict) -> str:
    """El período del Portal («Noviembre 2026»); si no viene, el mes del documento más reciente o del envío."""
    if str(ren.get("periodo") or "").strip():
        return " ".join(str(ren["periodo"]).split())
    p = periodo(ren)
    f = _fecha(p[1]) if p else _momento(ren.get("enviado"))
    return f"{MESES[f.month - 1]} {f.year}" if f else ""


_PARTICULAS = {"de", "del", "la", "las", "los", "y", "da", "van", "von"}


def iniciales(nombre: str) -> str:
    """«Nicolás Becker» → NB, «María de la Fuente» → MF: la primera letra de cada palabra, sin tilde ni partículas."""
    plano = "".join(c for c in unicodedata.normalize("NFD", nombre or "") if not unicodedata.combining(c))
    palabras = [w for w in re.findall(r"[^\W\d_]+", plano) if w.lower() not in _PARTICULAS]
    return "".join(w[0].upper() for w in palabras)[:4]


def nombre_adjunto(ren: dict) -> str:
    """El nombre del PDF en el correo (pedido del usuario, 2026-12-18): «Rendición <iniciales> <mes> <código>.pdf»."""
    partes = ["Rendición", iniciales(str(ren.get("deudor") or "")), mes_rendicion(ren),
              codigo_corto(str(ren.get("numero") or ""))]
    nombre = re.sub(r'[\\/:*?"<>|]+', "", " ".join(p for p in partes if p))
    return " ".join(nombre.split())[:120] + ".pdf"


def armar(ren: dict) -> tuple[str, str]:
    """El asunto y el cuerpo HTML del correo de una rendición (siempre va con su PDF adjunto)."""
    e = html.escape
    nombre, total = persona(ren), pesos(ren.get("total"))
    anterior = (ren.get("reemplaza") or {}).get("numero")
    asunto = f"Rendición de gastos {'corregida ' if anterior else ''}{ren.get('numero', '')} · {nombre} · {total}"
    corrige = (f'<p style="margin:0 0 12px 0;color:{NARANJO}"><b>Rendición corregida:</b> reemplaza a la rendición '
               f'{e(str(anterior))}, que queda sin efecto.</p>') if anterior else ""
    llegaron, cantidad = len(ren.get("documentos") or []), int(ren.get("cantidad") or 0)
    filas = [
        ("Persona", e(nombre)),
        ("Monto total", f"<b>{e(total)}</b>"),
        ("Período", e(texto_periodo(ren)[0].upper() + texto_periodo(ren)[1:])),
        ("Tipo", e(TIPOS.get(ren.get("tipo"), "Rendición"))),
        ("N° de rendición", e(str(ren.get("numero") or ""))),
        ("Documentos", e(str(cantidad or llegaron))),
    ]
    if ren.get("unidad"):
        filas.append(("Unidad presupuestaria", e(ren["unidad"])))
    proyectos = "<br>".join(f"{e(c)}: {e(pesos(v))} ({n} doc.)" for c, n, v in por_proyecto(ren))
    if proyectos:
        filas.append(("Por proyecto", proyectos))
    tabla = "".join(
        f'<tr><td style="padding:6px 16px 6px 0;color:{GRIS};vertical-align:top;white-space:nowrap">{k}</td>'
        f'<td style="padding:6px 0;vertical-align:top">{v}</td></tr>' for k, v in filas)
    falta = ""
    if cantidad and llegaron < cantidad:
        falta = (f'<p style="margin:12px 0 0 0;color:{NARANJO}">Llegaron {llegaron} de {cantidad} documentos al Centro '
                 f'de Costos; el resto aún no se sincroniza.</p>')
    cuerpo = f"""<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#222;max-width:600px">
  <div style="border-bottom:3px solid {NARANJO};padding-bottom:8px;margin-bottom:16px">
    <span style="font-size:18px;font-weight:bold">Rendición de gastos</span>
    <span style="color:{GRIS};font-size:12px;margin-left:8px">Correo automático · QUEMPIN</span>
  </div>
  <p style="margin:0 0 12px 0">Correo automático generado para la rendición de gastos de <b>{e(nombre)}</b>
    por un monto total de <b>{e(total)}</b>. Los gastos corresponden al período {e(texto_periodo(ren))}
    (documento más antiguo y más reciente de la rendición).</p>{corrige}
  <table style="border-collapse:collapse;font-size:14px">{tabla}</table>{falta}
  <p style="margin:12px 0 0 0">Se adjunta el PDF de la rendición para su revisión: el resumen y una página con la imagen de
    cada documento.</p>
  <p style="margin:16px 0 0 0;font-size:12px;color:{GRIS}">Los documentos quedaron en la carpeta de cada proyecto del
    Centro de Costos. Registro de rendiciones: <a href="{URL_PORTAL}" style="color:{NARANJO}">Portal QUEMPIN</a>.</p>
</div>"""
    return asunto, cuerpo


def ruta_comprobante(raiz: Path, ren: dict) -> Path | None:
    """El pantallazo de la transferencia, si ya está en publicado/rendiciones/<N°>/."""
    rel = str(((ren.get("pago") or {}).get("comprobante")) or "")
    if not re.match(r"^rendiciones/[^/\\]+/[^/\\]+$", rel):
        return None
    ruta = raiz / intercambio.CARPETA_PUBLICADO / rel
    return ruta if ruta.is_file() and ruta.stat().st_size > 0 else None


def nombre_comprobante(ren: dict, ruta: Path) -> str:
    """«Comprobante de pago NB 1118-1000.png»: como el PDF, se entiende al verlo en el correo."""
    partes = ["Comprobante de pago", iniciales(str(ren.get("deudor") or "")), codigo_corto(str(ren.get("numero") or ""))]
    nombre = re.sub(r'[\\/:*?"<>|]+', "", " ".join(p for p in partes if p))
    return " ".join(nombre.split())[:120] + ruta.suffix.lower()


def armar_pago(ren: dict) -> tuple[str, str]:
    """El asunto y el cuerpo HTML del correo que avisa el pago de una rendición (va con el comprobante adjunto)."""
    e = html.escape
    pago = ren.get("pago") or {}
    nombre, total = persona(ren), pesos(ren.get("total"))
    f = _fecha("-".join(reversed(str(pago.get("fecha") or "").split("-"))))
    fecha = f.strftime("%d-%m-%Y") if f else str(pago.get("fecha") or "")
    asunto = f"Rendición pagada {ren.get('numero', '')} · {nombre} · {total}"
    filas = [
        ("Persona", e(nombre)),
        ("Monto pagado", f"<b>{e(total)}</b>"),
        ("Fecha del pago", e(fecha)),
    ]
    if pago.get("referencia"):
        filas.append(("N° de transferencia", e(str(pago["referencia"]))))
    filas += [
        ("N° de rendición", e(str(ren.get("numero") or ""))),
        ("Período", e(texto_periodo(ren)[0].upper() + texto_periodo(ren)[1:])),
        ("Tipo", e(TIPOS.get(ren.get("tipo"), "Rendición"))),
    ]
    tabla = "".join(
        f'<tr><td style="padding:6px 16px 6px 0;color:{GRIS};vertical-align:top;white-space:nowrap">{k}</td>'
        f'<td style="padding:6px 0;vertical-align:top">{v}</td></tr>' for k, v in filas)
    cuerpo = f"""<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#222;max-width:600px">
  <div style="border-bottom:3px solid {NARANJO};padding-bottom:8px;margin-bottom:16px">
    <span style="font-size:18px;font-weight:bold">Rendición pagada</span>
    <span style="color:{GRIS};font-size:12px;margin-left:8px">Correo automático · QUEMPIN</span>
  </div>
  <p style="margin:0 0 12px 0">Correo automático: se pagó la rendición de gastos de <b>{e(nombre)}</b>
    por un monto de <b>{e(total)}</b> el {e(fecha)}.</p>
  <table style="border-collapse:collapse;font-size:14px">{tabla}</table>
  <p style="margin:12px 0 0 0">Se adjunta el comprobante de la transferencia.</p>
  <p style="margin:16px 0 0 0;font-size:12px;color:{GRIS}">Registro de rendiciones:
    <a href="{URL_PORTAL}" style="color:{NARANJO}">Portal QUEMPIN</a>.</p>
</div>"""
    return asunto, cuerpo


def decidir_pagos(lista: list[dict], registro: dict, ahora: datetime) -> list[dict]:
    """Los pagos que piden aviso y aún no lo tienen: una vez por pago (id + cuándo se registró), de los últimos DIAS_MAX días."""
    ahora = _con_zona(ahora)
    ya = {(x.get("id"), x.get("registrado")) for x in registro.get("pagos") or []}
    salida = []
    for ren in lista:
        pago = ren.get("pago") or {}
        aviso = pago.get("aviso") or {}
        if not aviso.get("para") or aviso.get("fecha") or (ren.get("id"), pago.get("registrado")) in ya:
            continue
        cuando = _momento(pago.get("registrado"))
        if cuando and ahora - cuando > timedelta(days=DIAS_MAX):
            continue
        salida.append(ren)
    return salida


def _unir_correos(*listas) -> list[str]:
    salida, vistos = [], set()
    for lista in listas:
        for c in lista or []:
            c = str(c).strip()
            if _CORREO.match(c) and c.lower() not in vistos:
                vistos.add(c.lower())
                salida.append(c)
    return salida


def decidir(lista: list[dict], registro: dict, ahora: datetime, con_pdf=lambda ren: True) -> dict:
    """Qué rendiciones llevan correo ahora: completas (o que ya esperaron ESPERA_INCOMPLETA), con su PDF, no enviadas
    antes y de los últimos DIAS_MAX días. Sin PDF esperan; pasado ESPERA_INCOMPLETA van a 'sinPdf'."""
    ahora = _con_zona(ahora)
    ya = {x.get("id") for x in registro.get("enviados") or []}
    enviar, esperan, sin_pdf = [], [], []
    for ren in lista:
        if ren.get("id") in ya or ren.get("correo"):
            continue
        cuando = _momento(ren.get("enviado"))
        if cuando and ahora - cuando > timedelta(days=DIAS_MAX):
            continue
        completa = len(ren.get("documentos") or []) >= int(ren.get("cantidad") or 0)
        reciente = bool(cuando) and ahora - cuando < ESPERA_INCOMPLETA
        if (not completa or not con_pdf(ren)) and reciente:
            esperan.append(ren)
            continue
        if not con_pdf(ren):
            sin_pdf.append(ren)
            continue
        enviar.append(ren)
    return {"enviar": enviar, "esperan": esperan, "sinPdf": sin_pdf}


def remitente_outlook(para: list[str], asunto: str, cuerpo: str, adjuntos: list[Path]) -> str:
    import alertas_oportunidades  # solo al enviar de verdad: abre Outlook
    try:
        return alertas_oportunidades.entregar_outlook(para, asunto, cuerpo, adjuntos)
    except alertas_oportunidades.ErrorCorreo as error:
        raise ErrorCorreo(str(error)) from error


def ejecutar(raiz: Path, enviar: bool = True, remitente=None, ahora: datetime | None = None,
             ruta_registro: Path | None = None, ruta_destinatarios: Path | None = None) -> dict:
    """Envía el correo de cada rendición que lo necesita y lo anota en rendiciones.json y en el registro local.
    Devuelve {enviados: [N°], esperan: [N°], errores: [texto]}."""
    remitente = remitente or remitente_outlook
    ruta_registro = ruta_registro or RUTA_REGISTRO
    ahora = _con_zona(ahora or datetime.now())
    pub = intercambio.leer_publicacion(raiz, PUBLICACION)
    lista = list(((pub or {}).get("datos") or {}).get("rendiciones") or [])
    registro = _leer(ruta_registro)
    d = decidir(lista, registro, ahora, con_pdf=lambda ren: ruta_pdf(raiz, ren) is not None)
    pagos = decidir_pagos(lista, registro, ahora)
    salida = {"enviados": [], "esperan": [r.get("numero") for r in d["esperan"]], "pagos": [],
              "errores": [f"{r.get('numero')}: no llegó su PDF; el correo no sale sin él (reenvíala desde el Portal)"
                          for r in d["sinPdf"]]}
    if not enviar or not (d["enviar"] or pagos):
        salida["pendientes"] = [r.get("numero") for r in d["enviar"]]
        salida["pagosPendientes"] = [r.get("numero") for r in pagos]
        return salida
    para = destinatarios(ruta_destinatarios)
    if not para:
        salida["errores"].append(f"sin destinatarios en {(ruta_destinatarios or RUTA_DESTINATARIOS).name}")
        return salida
    cambio = False
    for ren in d["enviar"]:
        asunto, cuerpo = armar(ren)
        pdf = ruta_pdf(raiz, ren)
        if pdf is None:          # se borró entre decidir y enviar: nunca sale sin él
            salida["errores"].append(f"{ren.get('numero')}: no está su PDF")
            continue
        try:
            # El archivo guardado sigue como <N°>.pdf; en el correo va con un nombre que se entiende
            with tempfile.TemporaryDirectory() as tmp:
                adjunto = Path(tmp) / nombre_adjunto(ren)
                shutil.copyfile(pdf, adjunto)
                estado = remitente(para, asunto, cuerpo, [adjunto])
        except Exception as error:  # noqa: BLE001 — un correo que no sale no frena al procesador; se reintenta
            salida["errores"].append(f"{ren.get('numero')}: {error}")
            continue
        momento = ahora.isoformat(timespec="seconds")
        registro.setdefault("enviados", []).append({"id": ren.get("id"), "numero": ren.get("numero"), "fecha": momento,
                                                    "estado": estado})
        intercambio._escribir_json_atomico(ruta_registro, registro)
        ren["correo"] = {"fecha": momento, "para": para, "estado": estado, "adjunto": nombre_adjunto(ren)}
        salida["enviados"].append(ren.get("numero"))
        cambio = True
    for ren in pagos:
        pago = ren["pago"]
        comprobante = ruta_comprobante(raiz, ren)
        if comprobante is None:      # el aviso siempre lleva el comprobante
            salida["errores"].append(f"{ren.get('numero')}: no está el comprobante del pago; el aviso no sale sin él")
            continue
        a_quien = _unir_correos(pago["aviso"]["para"], para)
        asunto, cuerpo = armar_pago(ren)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                adjunto = Path(tmp) / nombre_comprobante(ren, comprobante)
                shutil.copyfile(comprobante, adjunto)
                estado = remitente(a_quien, asunto, cuerpo, [adjunto])
        except Exception as error:  # noqa: BLE001 — se reintenta en la próxima vuelta
            salida["errores"].append(f"{ren.get('numero')} (aviso de pago): {error}")
            continue
        momento = ahora.isoformat(timespec="seconds")
        registro.setdefault("pagos", []).append({"id": ren.get("id"), "numero": ren.get("numero"),
                                                 "registrado": pago.get("registrado"), "fecha": momento, "estado": estado})
        intercambio._escribir_json_atomico(ruta_registro, registro)
        pago["aviso"].update({"fecha": momento, "estado": estado, "enviadoA": a_quien})
        salida["pagos"].append(ren.get("numero"))
        cambio = True
    if cambio:
        # Se relee justo antes: documentos_cc pudo agregar documentos o pagos; solo se pone lo enviado
        actual = intercambio.leer_publicacion(raiz, PUBLICACION)
        nueva = list(((actual or {}).get("datos") or {}).get("rendiciones") or [])
        correos = {r["id"]: r["correo"] for r in lista if r.get("correo")}
        avisos = {(r["id"], r["pago"].get("registrado")): r["pago"]["aviso"] for r in pagos
                  if (r["pago"].get("aviso") or {}).get("fecha")}
        for r in nueva:
            if r.get("id") in correos and not r.get("correo"):
                r["correo"] = correos[r["id"]]
            pago = r.get("pago") or {}
            aviso = avisos.get((r.get("id"), pago.get("registrado")))
            if aviso and pago.get("aviso") and not pago["aviso"].get("fecha"):
                pago["aviso"] = aviso
        intercambio.publicar(raiz, PUBLICACION, "procesador", {"rendiciones": nueva})
    return salida

def main(argv: list[str]) -> int:
    orden = argv[0] if argv else "status"
    import ubicacion
    raiz = ubicacion.ubicar_intercambio(AQUI)
    if raiz is None:
        print("No encuentro la carpeta de Intercambio en este equipo.")
        return 1
    if orden == "status":
        print(json.dumps(ejecutar(raiz, enviar=False), ensure_ascii=False, indent=2))
        return 0
    if orden == "vista":
        pub = intercambio.leer_publicacion(raiz, PUBLICACION)
        lista = ((pub or {}).get("datos") or {}).get("rendiciones") or []
        if not lista:
            print("No hay rendiciones publicadas.")
            return 0
        asunto, cuerpo = armar(lista[0])
        ruta = Path(argv[1]) if len(argv) > 1 else Path("correo_rendicion.html")
        ruta.write_text(f"<h3>{html.escape(asunto)}</h3>{cuerpo}", encoding="utf-8")
        print(f"Escrito {ruta}")
        return 0
    if orden == "enviar":
        print(json.dumps(ejecutar(raiz), ensure_ascii=False, indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
