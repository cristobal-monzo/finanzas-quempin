# -*- coding: utf-8 -*-
"""
relevo.py -- Dos PC actualizan el Portal, nunca a la vez (2026-12-30).

El PC principal corre las tareas programadas; el de apoyo actualiza todo a mano (actualizar_todo.py). Dos piezas:

1. **El turno** (Worker quempin-turno, nube/): antes de escribir, cada PC lo toma; mientras lo tiene uno, el otro
   espera o se salta la vuelta. Vence solo a los 15 minutos si el PC se apaga.
2. **El paquete**: los libros y registros que viven solo en el disco del principal (CONJUNTOS) viajan en un .zip
   cifrado por la carpeta de SharePoint de las facturas, donde entra todo el equipo; la clave la da el turno. El turno guarda su huella: quien toma el turno espera a que OneDrive
   baje justo ese archivo, y nunca trabaja sobre datos viejos. Lo que cambió en los dos lados es un conflicto: se
   detiene y no pisa nada.

**Sin %LOCALAPPDATA%\\QUEMPIN\\equipo.json no hace nada**: todo corre como antes del relevo.

  py -3.14 relevo.py estado                      quién tiene el turno y qué paquete hay
  py -3.14 relevo.py configurar principal|apoyo  pide la clave del turno y activa el relevo en este PC
  py -3.14 relevo.py desactivar                  vuelve a trabajar solo (sin el turno)
  py -3.14 relevo.py resolver mio|paquete        tras un conflicto: qué versión queda (la otra se respalda)
  py -3.14 relevo.py extraer                     deja el último paquete abierto en este PC, para comparar
"""
from __future__ import annotations

import contextlib
import getpass
import hashlib
import io
import json
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
URL = "https://quempin-turno.panol-quempin.workers.dev"
VARIABLE_EN_CURSO = "QUEMPIN_RELEVO_EN_CURSO"     # un proceso hijo de quien ya tiene el turno no lo vuelve a pedir
RENOVAR_SEG = 4 * 60
LIMITE_RED_SEG = 20
PAQUETES_A_GUARDAR = 5
RESPALDOS_A_GUARDAR = 10
TOLERANCIA_SEG = 5
ATENDIDOS, ATENDIDOS_HORAS, MAX_ATENDIDOS = "atendidos", 48, 500

_CC = "Centro de Costos"
_PE = "Peru/Centro de Costos"
CARPETA_PAQUETES = f"{_CC}/Sitio de comunicación - Centro de Costos 1/.relevo"
# Lo que cambia junto se decide junto: si los dos PC tocaron el mismo conjunto, es un conflicto.
CONJUNTOS = {
    "Centro de Costos": (
        f"{_CC}/Excel/Centro de Costos.xlsx", f"{_CC}/Sistema/datos_extraidos.json",
        f"{_CC}/Sistema/correcciones_manuales.json", f"{_CC}/Sistema/errores_detectados.json",
        f"{_CC}/Sistema/ordenes_compra.json", f"{_CC}/Sistema/reconciliacion_archivos.json"),
    "Análisis Financiero": (
        "Sistema Analisis Financiero/Sistema/clientes_pendientes.json",
        "Sistema Analisis Financiero/Sistema/presupuestos_formulador.json",
        "Sistema Intercambio/formulaciones_revisadas.json"),
    "Flujo de Caja": ("Flujo de Caja/Excel/Flujo de Caja.xlsx", "Flujo de Caja/Sistema/parametros_flujo_caja.json"),
    "Perú": (
        "Peru/Análisis Financiero/Análisis de Proyectos Perú.xlsx", f"{_PE}/Excel/Centro de Costos Perú.xlsx",
        f"{_PE}/correcciones_manuales_peru.json", f"{_PE}/datos_extraidos_peru.json", f"{_PE}/errores_detectados.json",
        f"{_PE}/reconciliacion_archivos_peru.json", f"{_PE}/ordenes_compra_peru.json"),
    "Planilla": ("Sistema Intercambio/planilla_escritura_estado.json",),
}
# Aquí gana el que llega: es memoria del escritor de la Planilla, no datos del equipo.
SIN_CONFLICTO = ("Planilla",)
# Lo que cada corrida rehace desde los libros. Viaja para que el otro PC no publique una foto vieja; no gatilla paquete.
DERIVADOS = (
    f"{_CC}/Visualizador Web/data/centro-de-costos.json",
    "Sistema Analisis Financiero/Visualizador Web/data/analisis-financiero.json",
    "Cotizador Historico/Visualizador Web/data/cotizador-historico.json",
    "Flujo de Caja/Visualizador Web/data/flujo-caja.json",
)
# Cachés de consultas: solo le sirven al apoyo (el principal tiene las suyas, más nuevas).
SOLO_AL_APOYO = (
    "Sistema Intercambio/mercado_publico_estado.json", "Sistema Intercambio/oportunidades_estado.json",
    "Sistema Intercambio/Visualizador Web/data/oportunidades.json",
    "Cotizador Historico/Sistema/uf_cache.json", "Cotizador Historico/Sistema/uf_ultima.json",
)
# Quedan fuera a propósito: procesador_estado.json (cada PC lleva sus firmas) y los registros de correos y de carpetas
# movidas (solo el principal hace eso; una copia vieja de vuelta repetiría correos).


class Espera(Exception):
    """Ahora no se puede: el otro PC trabaja, o falta que OneDrive baje algo. Se reintenta después."""


class Conflicto(Exception):
    """Los dos PC cambiaron lo mismo: decide una persona (relevo.py resolver)."""


# ── CONFIGURACIÓN DE ESTE PC ─────────────────────────────────────────────────
def carpeta_local() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "QUEMPIN"


def _ruta_config() -> Path:
    return carpeta_local() / "equipo.json"


def _leer(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def _escribir(ruta: Path, datos) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporal, ruta)


def config() -> dict | None:
    """{rol, clave, url?, onedrive?} o None si el relevo no está activo aquí. Un archivo roto no es «sin relevo»:
    en el PC de apoyo eso dejaría escribir sin turno."""
    ruta = _ruta_config()
    if not ruta.exists():
        return None
    c = _leer(ruta, None)
    if not isinstance(c, dict) or c.get("rol") not in ("principal", "apoyo") or not c.get("clave"):
        raise RuntimeError(f"{ruta} está dañado: corre «relevo.py configurar principal|apoyo»")
    return c


def es_apoyo() -> bool:
    return (config() or {}).get("rol") == "apoyo"


# ── LA PUERTA ────────────────────────────────────────────────────────────────
class SinTurno(Exception):
    def __init__(self, codigo: int, datos: dict):
        super().__init__(datos.get("error") or f"el turno respondió {codigo}")
        self.codigo, self.datos = codigo, datos


def pedir(c: dict, ruta: str, cuerpo: dict | None = None) -> dict:
    req = urllib.request.Request((c.get("url") or URL).rstrip("/") + ruta, method="GET" if cuerpo is None else "POST",
                                 data=None if cuerpo is None else json.dumps(cuerpo).encode("utf-8"),
                                 headers={"x-clave-turno": c["clave"], "content-type": "application/json",
                                          "user-agent": "QUEMPIN-relevo"})
    try:
        with urllib.request.urlopen(req, timeout=LIMITE_RED_SEG) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            datos = json.loads(e.read().decode("utf-8"))
        except (ValueError, OSError):
            datos = {}
        if e.code >= 500:                         # la base o Cloudflare caídos: igual que sin red
            raise ConnectionError(f"el turno no responde ({e.code})") from None
        raise SinTurno(e.code, datos) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise ConnectionError(f"sin conexión con el turno ({e})") from None


# ── EL PAQUETE ───────────────────────────────────────────────────────────────
def _sha(ruta: Path) -> str | None:
    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def huellas(raiz: Path) -> dict[str, str]:
    salida = {}
    for rutas in CONJUNTOS.values():
        for r in rutas:
            s = _sha(raiz / r)
            if s:
                salida[r] = s
    return salida


def _ruta_base() -> Path:
    return carpeta_local() / "relevo-base.json"


def _base() -> dict:
    """El último paquete que este PC publicó o aplicó: {n, huellas}. Contra esto se sabe quién cambió qué."""
    return _leer(_ruta_base(), {"n": 0, "huellas": {}})


def cifrar(datos: bytes, clave: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return nonce + AESGCM(bytes.fromhex(clave)).encrypt(nonce, datos, None)


def descifrar(datos: bytes, clave: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        return AESGCM(bytes.fromhex(clave)).decrypt(datos[:12], datos[12:], None)
    except InvalidTag:
        raise RuntimeError("el paquete no abre con la clave del turno (¿se cambió CLAVE_PAQUETE?)") from None


def armar(raiz: Path, clave: str) -> tuple[Path, str, dict]:
    """Escribe el paquete cifrado en la carpeta compartida. Devuelve (ruta, sha, huellas)."""
    destino = raiz / CARPETA_PAQUETES
    if not destino.parent.is_dir():
        raise RuntimeError(f"no está la carpeta compartida: {destino.parent}")
    destino.mkdir(exist_ok=True)
    trabajo = carpeta_local() / "paquete.tmp"
    trabajo.parent.mkdir(parents=True, exist_ok=True)
    hechas, tiempos = {}, {}
    criticas = [r for rutas in CONJUNTOS.values() for r in rutas]
    memoria = io.BytesIO()                        # sin cifrar no toca el disco
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        for r in (*criticas, *DERIVADOS, *SOLO_AL_APOYO):
            try:
                datos = (raiz / r).read_bytes()
                tiempos[r] = (raiz / r).stat().st_mtime
            except FileNotFoundError:
                continue
            z.writestr(r, datos)
            if r in criticas:
                hechas[r] = hashlib.sha256(datos).hexdigest()
        z.writestr("paquete.json", json.dumps({"huellas": hechas, "tiempos": tiempos}, ensure_ascii=False))
    trabajo.write_bytes(cifrar(memoria.getvalue(), clave))
    sha = _sha(trabajo)
    final = destino / f"paquete-{datetime.now():%Y%m%d-%H%M%S}-{sha[:8]}.cifrado"
    shutil.move(str(trabajo), str(final))
    return final, sha, hechas


def _podar(carpeta: Path, patron: str, cuantos: int) -> None:
    for viejo in sorted(carpeta.glob(patron), reverse=True)[cuantos:]:
        with contextlib.suppress(OSError):
            shutil.rmtree(viejo) if viejo.is_dir() else viejo.unlink()


def publicar_si_cambio(c: dict, t: dict, raiz: Path) -> int | None:
    """Un paquete nuevo si algún libro o registro cambió desde el último. Devuelve su número, o None."""
    base = _base()
    if huellas(raiz) == base["huellas"]:
        return None
    if len(pedir(c, "/estado")["usos"]) > 1:      # otra tarea de este PC sigue escribiendo: lo publica la última
        return None
    ruta, sha, hechas = armar(raiz, t["clavePaquete"])
    try:
        n = pedir(c, "/paquete", {"id": t["id"], "base": base["n"], "sha": sha, "nombre": ruta.name})["n"]
    except Exception:
        ruta.unlink(missing_ok=True)
        raise
    _escribir(_ruta_base(), {"n": n, "huellas": hechas})
    _podar(ruta.parent, "paquete-*.cifrado", PAQUETES_A_GUARDAR)
    return n


def _respaldar(raiz: Path, rutas) -> Path:
    destino = carpeta_local() / "relevo-respaldos" / f"{datetime.now():%Y%m%d-%H%M%S-%f}"
    for r in rutas:
        if (raiz / r).is_file():
            (destino / r).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(raiz / r, destino / r)
    destino.mkdir(parents=True, exist_ok=True)
    _podar(destino.parent, "*", RESPALDOS_A_GUARDAR)
    return destino


def _abrir_paquete(raiz: Path, paquete: dict, clave: str) -> zipfile.ZipFile:
    ruta = raiz / CARPETA_PAQUETES / paquete["nombre"]
    try:
        if _sha(ruta) == paquete["sha"]:
            return zipfile.ZipFile(io.BytesIO(descifrar(ruta.read_bytes(), clave)))
    except OSError:
        pass
    raise Espera(f"OneDrive todavía no baja el paquete {paquete['n']} ({paquete['nombre']})")


def aplicar(raiz: Path, paquete: dict, rol: str, clave: str, forzar: bool = False) -> list[str]:
    """Deja en este PC lo que cambió el otro. Todo o nada: si un libro está abierto o algo falla, queda como estaba."""
    abierto = _abrir_paquete(raiz, paquete, clave)
    base, locales = _base()["huellas"], huellas(raiz)
    with abierto as z:
        ficha = json.loads(z.read("paquete.json").decode("utf-8"))
        nuevas, dentro = ficha["huellas"], set(z.namelist())
        poner, en_conflicto, propios = [], [], False
        for nombre, rutas in CONJUNTOS.items():
            llega = [r for r in rutas if r in nuevas and nuevas[r] != base.get(r)]
            mio = [r for r in rutas if locales.get(r) != base.get(r) and locales.get(r) != nuevas.get(r)
                   and (r in locales or r in base)]
            if mio and not forzar and nombre not in SIN_CONFLICTO:
                propios = True
                if llega:
                    en_conflicto.append(nombre)
                continue                          # solo lo cambió este PC: se queda y va en el próximo paquete
            poner += [r for r in rutas if r in nuevas and locales.get(r) != nuevas[r]]
        if en_conflicto:
            raise Conflicto("los dos PC cambiaron: " + ", ".join(en_conflicto) + ". No se tocó nada. "
                            "Decide con «relevo.py resolver mio» o «relevo.py resolver paquete».")
        if not propios:
            poner += [r for r in DERIVADOS if r in dentro]
        if rol == "apoyo":
            poner += [r for r in SOLO_AL_APOYO if r in dentro]
        for r in poner:                           # un Excel abierto no se deja reemplazar: mejor saberlo antes
            if (raiz / r).is_file():
                try:
                    with open(raiz / r, "r+b"):
                        pass
                except OSError:
                    raise Espera(f"cierra «{Path(r).name}»: está abierto en este PC") from None
        respaldo = _respaldar(raiz, poner)
        hechos = []
        try:
            for r in poner:
                final = raiz / r
                final.parent.mkdir(parents=True, exist_ok=True)
                temporal = final.with_name(final.name + ".relevo")
                temporal.write_bytes(z.read(r))
                if ficha["tiempos"].get(r):
                    os.utime(temporal, (ficha["tiempos"][r],) * 2)
                hechos.append(r)
                os.replace(temporal, final)
        except OSError as e:
            for r in hechos:
                (raiz / (r + ".relevo")).unlink(missing_ok=True)
                if (respaldo / r).is_file():
                    with contextlib.suppress(OSError):
                        shutil.copy2(respaldo / r, raiz / r)
                else:
                    with contextlib.suppress(OSError):
                        (raiz / r).unlink(missing_ok=True)
            raise Espera(f"no se pudo escribir ({e}); quedó todo como estaba") from None
    _escribir(_ruta_base(), {"n": paquete["n"], "huellas": nuevas})
    return poner


# ── ¿ONEDRIVE ESTÁ AL DÍA? ───────────────────────────────────────────────────
def _archivos_mojon(raiz: Path) -> dict[str, Path]:
    """Archivos compartidos que no van en el paquete: su hora dice si este PC ya tiene lo último del otro."""
    salida = {"Análisis de Proyectos": raiz / "Análisis Financiero" / "Análisis de Proyectos 2026.xlsx"}
    if str(RAIZ / "Sistema Intercambio") not in sys.path:
        sys.path.append(str(RAIZ / "Sistema Intercambio"))
    import ubicacion
    inter, planilla = ubicacion.ubicar_intercambio(), ubicacion.ubicar_planilla()
    if inter:
        salida["Intercambio"] = Path(inter) / "publicado" / "estado.json"
    if planilla:
        salida["Planilla de Ingreso"] = Path(planilla)
    return salida


def _carpeta_intercambio() -> Path | None:
    ruta = _archivos_mojon(RAIZ).get("Intercambio")
    return ruta.parents[1] if ruta else None


def _atendidos(inter: Path | None) -> list[str]:
    """Los mensajes del buzón que ya se atendieron en las últimas horas. Si el otro PC todavía los ve en su buzón,
    OneDrive no le ha contado: atenderlos otra vez duplicaría una factura o un requerimiento."""
    if not inter:
        return []
    desde, salida = time.time() - ATENDIDOS_HORAS * 3600, []
    for p in (inter / "procesado").glob("*/*.json"):
        with contextlib.suppress(OSError):
            t = p.stat().st_mtime
            if t >= desde:
                salida.append((t, p.name))
    return [n for _, n in sorted(salida, reverse=True)[:MAX_ATENDIDOS]]


def mojones(raiz: Path) -> dict:
    salida = {ATENDIDOS: _atendidos(_carpeta_intercambio())}
    for nombre, ruta in _archivos_mojon(raiz).items():
        with contextlib.suppress(OSError):
            salida[nombre] = ruta.stat().st_mtime
    return salida


def _revisar_mojones(raiz: Path, ultimo: dict | None, rol: str) -> None:
    if not ultimo or ultimo.get("equipo") == rol or os.environ.get("QUEMPIN_RELEVO_SIN_MOJONES") == "1":
        return
    aqui, alla = mojones(raiz), dict(ultimo.get("mojones") or {})
    atendidos, inter = alla.pop(ATENDIDOS, []), _carpeta_intercambio()
    faltan = [n for n, t in alla.items() if aqui.get(n, 0) < t - TOLERANCIA_SEG]
    if inter and any((inter / "buzon" / n).exists() for n in atendidos):
        faltan.append("el buzón (mensajes que el otro PC ya atendió)")
    if faltan:
        raise Espera("OneDrive todavía no baja la última versión de: " + ", ".join(faltan))


# ── EL TURNO ─────────────────────────────────────────────────────────────────
def _tomar(c: dict, motivo: str, raiz: Path) -> dict:
    try:
        t = pedir(c, "/tomar", {"motivo": motivo})
    except SinTurno as e:
        if e.codigo == 409:
            o = e.datos.get("ocupado") or {}
            _escribir(carpeta_local() / "relevo-ocupado.json", o)
            raise Espera(f"el PC {o.get('equipo', 'otro')} está actualizando ({o.get('motivo', '')})") from None
        raise RuntimeError(f"el turno rechazó a este PC: {e}") from None
    (carpeta_local() / "relevo-ocupado.json").unlink(missing_ok=True)
    try:
        paquete = t.get("paquete")
        if c["rol"] == "apoyo" and not paquete:
            raise Espera("el PC principal todavía no publica su primer paquete")
        if paquete and paquete["n"] != _base()["n"]:
            hechos = aplicar(raiz, paquete, c["rol"], t["clavePaquete"])
            print(f"[RELEVO] paquete {paquete['n']} del PC {paquete['equipo']}: {len(hechos)} archivo(s) al día.")
        _revisar_mojones(raiz, t.get("ultimo"), c["rol"])
    except BaseException:
        with contextlib.suppress(Exception):
            pedir(c, "/soltar", {"id": t["id"]})
        raise
    return t


def _latir(c: dict, turno_id: str, parar: threading.Event) -> None:
    while not parar.wait(RENOVAR_SEG):
        try:
            pedir(c, "/renovar", {"id": turno_id})
        except SinTurno:
            print("[RELEVO] [AVISO] el turno venció mientras se trabajaba.", file=sys.stderr)
            return
        except ConnectionError:
            continue                              # vence a los 15 minutos: queda margen para reintentar


@contextlib.contextmanager
def turno(motivo: str, esperar_seg: float = 0, raiz: Path = RAIZ, dormir=time.sleep):
    """Trabajar con el turno tomado y los datos al día. Levanta Espera o Conflicto si no se puede; no hace nada si el
    relevo no está activo en este PC o si un proceso padre ya lo tiene."""
    c = None if os.environ.get(VARIABLE_EN_CURSO) == "1" else config()
    if c is None:
        yield None
        return
    limite, avisado = time.monotonic() + esperar_seg, ""
    while True:
        try:
            t = _tomar(c, motivo, raiz)
            break
        except ConnectionError as e:
            # Sin red el principal sigue como siempre (nadie más llega al turno por él), salvo que lo último que
            # supo es que el apoyo trabajaba. El apoyo, nunca.
            o = _leer(carpeta_local() / "relevo-ocupado.json", {})
            if c["rol"] == "principal" and not o.get("vence", 0) > time.time() * 1000:
                print(f"[RELEVO] [AVISO] {e}: este PC sigue solo.", file=sys.stderr)
                t = None
                break
            razon = Espera(str(e))
        except Espera as e:
            razon = e
        if time.monotonic() >= limite:
            raise razon
        if str(razon) != avisado:
            avisado = str(razon)
            print(f"[RELEVO] Espero: {avisado}.", flush=True)
        dormir(10)
    os.environ[VARIABLE_EN_CURSO] = "1"
    parar = threading.Event()
    if t:
        threading.Thread(target=_latir, args=(c, t["id"], parar), daemon=True).start()
    try:
        yield t
    finally:
        # También si el trabajo falló: lo que alcanzó a escribir tiene que llegarle al otro PC.
        parar.set()
        os.environ.pop(VARIABLE_EN_CURSO, None)
        if t:
            try:
                n = publicar_si_cambio(c, t, raiz)
                if n:
                    print(f"[RELEVO] paquete {n} publicado para el otro PC.")
            except Exception as e:  # noqa: BLE001 -- el trabajo ya está hecho; se publica en la vuelta siguiente
                print(f"[RELEVO] [AVISO] no se pudo publicar el paquete: {e}", file=sys.stderr)
                _anotar(f"paquete sin publicar: {e}")
            with contextlib.suppress(Exception):
                pedir(c, "/soltar", {"id": t["id"], "mojones": mojones(raiz)})


def _anotar(texto: str) -> None:
    """logs/relevo_AAAA-MM.log; lo mismo dos veces seguidas se anota una."""
    try:
        marca = carpeta_local() / "relevo-ultimo.txt"
        if marca.is_file() and marca.read_text(encoding="utf-8") == texto:
            return
        marca.write_text(texto, encoding="utf-8")
        (RAIZ / "logs").mkdir(exist_ok=True)
        with open(RAIZ / "logs" / f"relevo_{datetime.now():%Y-%m}.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {texto}\n")
    except OSError:
        pass


def con_turno(motivo: str, funcion, esperar_seg: float = 0, si_no: int = 0) -> int:
    """funcion() con el turno tomado. Si no se puede, lo dice y devuelve si_no: la usan los programas de cada tarea."""
    try:
        with turno(motivo, esperar_seg):
            return funcion()
    except (Espera, Conflicto) as e:
        print(f"[RELEVO] {motivo}: {e}")
        if isinstance(e, Conflicto):
            _anotar(f"CONFLICTO: {e}")
        return si_no


# ── ÓRDENES ──────────────────────────────────────────────────────────────────
def cmd_configurar(rol: str, clave: str | None = None) -> int:
    clave = (clave or getpass.getpass(f"Clave del turno para el PC {rol} (no se ve al escribir): ")).strip()
    c = {**(_leer(_ruta_config(), {}) or {}), "rol": rol, "clave": clave}
    try:
        pedir(c, "/estado")
    except (SinTurno, ConnectionError) as e:
        print(f"[ERROR] {e}. No se guardó nada.")
        return 1
    _escribir(_ruta_config(), c)
    print(f"[OK] relevo activo: este PC es el {rol}.")
    return 0


def cmd_estado() -> int:
    c = config()
    if c is None:
        print("El relevo no está activo en este PC: trabaja solo.")
        return 0
    e = pedir(c, "/estado")
    print(f"Este PC: {c['rol']} · último paquete aplicado o publicado aquí: {_base()['n']}")
    for u in e["usos"]:
        print(f"  Trabajando ahora: PC {u['equipo']} ({u['motivo']}), desde {datetime.fromtimestamp(u['desde'] / 1000):%H:%M}")
    if not e["usos"]:
        print("  Nadie está actualizando.")
    p = e["paquete"]
    print(f"  Último paquete: {p['n']}, del PC {p['equipo']}, {datetime.fromtimestamp(p['creado'] / 1000):%d-%m %H:%M}"
          if p else "  Todavía no hay paquetes.")
    return 0


def cmd_resolver(cual: str, raiz: Path = RAIZ) -> int:
    c = config()
    if c is None:
        print("El relevo no está activo en este PC.")
        return 1
    t = pedir(c, "/tomar", {"motivo": "resolver conflicto"})
    try:
        p = t["paquete"]
        if not p or p["n"] == _base()["n"]:
            print("No hay ningún conflicto.")
            return 0
        if cual == "paquete":
            print(f"[OK] quedó lo del PC {p['equipo']}: {len(aplicar(raiz, p, c['rol'], t['clavePaquete'], forzar=True))} archivo(s). "
                  f"Lo de este PC está en {carpeta_local() / 'relevo-respaldos'}.")
            return 0
        with _abrir_paquete(raiz, p, t["clavePaquete"]) as z:
            nuevas = json.loads(z.read("paquete.json").decode("utf-8"))["huellas"]
        _escribir(_ruta_base(), {"n": p["n"], "huellas": nuevas})
        n = publicar_si_cambio(c, t, raiz)
        print(f"[OK] quedó lo de este PC (paquete {n or p['n']}). Lo del otro sigue en {p['nombre']}, en {CARPETA_PAQUETES}.")
        return 0
    finally:
        pedir(c, "/soltar", {"id": t["id"], "mojones": mojones(raiz)})


def cmd_extraer(raiz: Path = RAIZ) -> int:
    c = config()
    if c is None:
        print("El relevo no está activo en este PC.")
        return 1
    t = pedir(c, "/tomar", {"motivo": "mirar el paquete"})
    try:
        if not t["paquete"]:
            print("Todavía no hay paquetes.")
            return 1
        destino = carpeta_local() / "relevo-extraido"
        shutil.rmtree(destino, ignore_errors=True)
        with _abrir_paquete(raiz, t["paquete"], t["clavePaquete"]) as z:
            z.extractall(destino)
        print(f"[OK] paquete {t['paquete']['n']}, del PC {t['paquete']['equipo']}, en {destino}. Bórralo cuando termines.")
        return 0
    finally:
        pedir(c, "/soltar", {"id": t["id"]})      # sin mojones: solo miró


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        if argv[:1] == ["configurar"] and argv[1:2] and argv[1] in ("principal", "apoyo"):
            return cmd_configurar(argv[1])
        if argv[:1] == ["desactivar"]:
            _ruta_config().unlink(missing_ok=True)
            print("[OK] este PC vuelve a trabajar solo. No actualices desde el otro mientras siga así.")
            return 0
        if argv[:1] == ["resolver"] and argv[1:2] and argv[1] in ("mio", "paquete"):
            return cmd_resolver(argv[1])
        if argv[:1] == ["extraer"]:
            return cmd_extraer()
        if argv[:1] == ["estado"]:
            return cmd_estado()
    except (SinTurno, ConnectionError, Espera, Conflicto, RuntimeError) as e:
        print(f"[ERROR] {e}")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
