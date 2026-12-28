"""El recorrido completo de la nube, con los dos Workers de verdad (Node, D1 de mentira) y nube.py de verdad por HTTP:
el Portal escribe en la nube → el PC lo baja a una carpeta de prueba → lo sube de vuelta y la nube queda igual que
la carpeta. Plan: Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md (etapa 3).
Se salta sin Node 22.13+ (node:sqlite)."""
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
NUBE = AQUI.parent / "nube"
sys.path.insert(0, str(AQUI.parents[1] / "Sistema Intercambio"))
sys.path.insert(0, str(AQUI))
import nube  # noqa: E402
from test_nube_worker import _node  # noqa: E402

CLAVE = "k" * 40


@pytest.fixture
def servidor():
    node = _node()
    if not node:
        pytest.skip("sin Node 22.13+")
    p = subprocess.Popen([node, "pruebas/servidor-prueba.mjs", CLAVE], cwd=NUBE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        linea = p.stdout.readline().strip()
        assert linea.startswith("puerto "), linea + p.stderr.read()
        yield f"http://127.0.0.1:{linea.split()[1]}"
    finally:
        p.kill()
        p.wait(timeout=10)


def _portal(url, metodo, ruta, cuerpo=None, tipo="application/json"):
    q = urllib.parse.quote(ruta, safe="")
    req = urllib.request.Request(f"{url}/api/archivo?ruta={q}", data=cuerpo, method=metodo, headers={"content-type": tipo})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _leer(url, ruta):
    req = urllib.request.Request(f"{url}/api/datos/archivos", data=json.dumps({"rutas": [ruta]}).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read()).get(ruta)


def _escribir(raiz, ruta, datos):
    p = raiz / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


def test_de_la_nube_a_la_carpeta_y_de_vuelta(servidor, tmp_path):
    raiz = tmp_path
    _escribir(raiz, "publicado/requerimientos.json", {"datos": {"requerimientos": [{"n": 1}]}})
    _escribir(raiz, "esquemas.json", {"publicaciones": {}})
    puerta = nube.Puerta(servidor, CLAVE)
    ahora = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)

    # 1. Primera subida: la nube tiene la carpeta
    r = nube.sincronizar(raiz, puerta, ahora)
    assert "publicado/requerimientos.json" in r["poner"] and "esquemas.json" in r["poner"]
    assert _leer(servidor, "publicado/requerimientos.json")["d"] == {"datos": {"requerimientos": [{"n": 1}]}}

    # 2. El Portal en la nube escribe: un adjunto, su mensaje y su archivo de navegador
    jpg = bytes([255, 216, 255, 0, 1, 2, 128, 254])
    _portal(servidor, "PUT", "buzon/adjuntos/rd-9/boleta.jpg", jpg, "image/jpeg")
    _portal(servidor, "PUT", "buzon/20261228-1000_portal_rendicion_rd-9.json", '{"tipo":"rendicion","n":"Ñandú"}'.encode())
    _portal(servidor, "PUT", "publicado/ejecucion/nube1234.json", b'{"datos":{"v":1}}')
    # Lo que está en la cola no lo pisa una subida
    r = nube.sincronizar(raiz, puerta, ahora, subir=False)
    assert r["bajada"]["esperan"] == 3

    # 3. El PC lo baja a la carpeta, en orden, y vuelve a subir lo que quedó
    r = nube.sincronizar(raiz, puerta, ahora)
    assert [h["ruta"] for h in r["bajada"]["aplicados"]] == [
        "buzon/adjuntos/rd-9/boleta.jpg", "buzon/20261228-1000_portal_rendicion_rd-9.json", "publicado/ejecucion/nube1234.json"]
    assert (raiz / "buzon/adjuntos/rd-9/boleta.jpg").read_bytes() == jpg
    assert json.loads((raiz / "buzon/20261228-1000_portal_rendicion_rd-9.json").read_text(encoding="utf-8"))["n"] == "Ñandú"
    assert json.loads((raiz / "publicado/ejecucion/nube1234.json").read_text(encoding="utf-8")) == {"datos": {"v": 1}}
    assert "publicado/ejecucion/nube1234.json" in r["poner"]            # ya no espera: se reemplaza por lo de la carpeta
    indice = puerta.indice()["archivos"]
    assert not any(s.startswith("nube-") or s == "aplicado" for s in indice.values())

    # 4. El procesador atiende el mensaje (sale del buzón): la nube también lo suelta
    (raiz / "buzon/20261228-1000_portal_rendicion_rd-9.json").unlink()
    r = nube.sincronizar(raiz, puerta, ahora)
    assert "buzon/20261228-1000_portal_rendicion_rd-9.json" in r["quitar"]
    assert _leer(servidor, "buzon/20261228-1000_portal_rendicion_rd-9.json") is None

    # 5. Una ruta que no es del Portal no se escribe, ni en la nube ni en la carpeta
    with pytest.raises(urllib.error.HTTPError) as e:
        _portal(servidor, "PUT", "publicado/requerimientos.json", b'{"hackeado":true}')
    assert e.value.code == 403
    assert json.loads((raiz / "publicado/requerimientos.json").read_text(encoding="utf-8")) == {"datos": {"requerimientos": [{"n": 1}]}}

    # 6. Nada pendiente: otra vuelta no baja ni sube nada
    r = nube.sincronizar(raiz, puerta, ahora)
    assert r["bajada"]["aplicados"] == [] and r["poner"] == [] and r["quitar"] == []
