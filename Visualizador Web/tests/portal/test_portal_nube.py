# -*- coding: utf-8 -*-
"""El Portal en la nube (Cloudflare, migración en paralelo; js/resumen.js).

Etapa 2: en la dirección de Cloudflare, el Worker entrega /api/datos/indice y /api/datos/archivos con lo que el PC
sube de la carpeta (Sistema Intercambio/nube.py). Etapa 3: el Portal también guarda (PUT y DELETE /api/archivo, la
cola que el PC baja a la carpeta). Aquí el sitio de prueba es localhost: se enciende con quempin_portal_nube = '1' y
las pruebas responden por el Worker con la carpeta de prueba."""
import hashlib
import json
import re
from urllib.parse import parse_qs, unquote, urlparse

from portal_comun import *  # noqa: F401,F403

# Las rutas que acepta el Worker (Visualizador Web/nube/src/rutas.js; sus pruebas las comparan con las de Python)
ESCRIBIBLES = [r"^buzon/[^/]+\.json$", r"^buzon/adjuntos/[^/]+/[^/]+$", r"^publicado/accesos\.json$",
               r"^publicado/(presencia|uso-portal|ejecucion|avisos|notificaciones)/[^/]+\.json$", r"^publicado/planificacion/[^/]+/[^/]+\.json$"]


class WorkerDeMentira:
    """/api/datos/* y /api/archivo sobre un diccionario {ruta: contenido}, con la marca de cambio del índice."""

    def __init__(self, archivos, revisado="2026-12-18T10:00:00-03:00"):
        self.archivos = dict(archivos)
        self.sha = {r: self._huella(c) for r, c in self.archivos.items()}
        self.revisado = revisado
        self.cambio = 1
        self.partes = []           # los índices por partes que respondió
        self.conocidas = {1: dict(self.sha)}      # n → lo que había entonces
        self.indices = []          # el ?desde= de cada pedido del índice
        self.lotes = []
        self.escritos = []         # (método, ruta, contenido)
        self.falla = None

    @staticmethod
    def _huella(c):
        return hashlib.sha256(json.dumps(c).encode()).hexdigest()[:32]

    def _json(self, route, datos, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(datos))

    def __call__(self, route):
        if self.falla:
            route.fulfill(status=self.falla, body="{}")
            return
        u = urlparse(route.request.url)
        q = parse_qs(u.query)
        if u.path == "/api/datos/indice":
            desde = (q.get("desde") or [None])[0]
            self.indices.append(desde)
            if desde == str(self.cambio):
                return self._json(route, {"igual": True, "cambio": str(self.cambio)})
            ahora = {r: self.sha[r] for r in self.archivos}
            self.conocidas[self.cambio] = ahora
            antes = self.conocidas.get(int((q.get("n") or ["0"])[0]))
            if antes is not None:
                parte = {"parcial": True, "revisado": self.revisado, "cambio": str(self.cambio), "n": self.cambio,
                         "archivos": {r: {"sha": s, "m": 1700000000000} for r, s in ahora.items() if antes.get(r) != s},
                         "quitados": [r for r in antes if r not in ahora]}
                self.partes.append(parte)
                return self._json(route, parte)
            return self._json(route, {"revisado": self.revisado, "cambio": str(self.cambio), "n": self.cambio,
                                      "archivos": {r: {"sha": self.sha[r], "m": 1700000000000} for r in self.archivos}})
        if u.path == "/api/datos/archivos" and route.request.method == "POST":
            rutas = json.loads(route.request.post_data)["rutas"]
            assert len(rutas) <= 40
            self.lotes.append(rutas)
            return self._json(route, {r: {"sha": self.sha[r], "m": 1700000000000, "d": self.archivos[r]}
                                      for r in rutas if r in self.archivos})
        if u.path == "/api/archivo":
            ruta = unquote((q.get("ruta") or [""])[0])
            metodo = route.request.method
            if metodo == "PUT":
                if not any(re.match(x, ruta) for x in ESCRIBIBLES):
                    return self._json(route, {"error": "esa ruta no se escribe desde la nube"}, 403)
                cuerpo = route.request.post_data_buffer
                self.escritos.append(("PUT", ruta, cuerpo))
                self.cambio += 1
                sha = f"nube-{len(self.escritos)}"
                if ruta.endswith(".json"):
                    self.archivos[ruta] = json.loads(cuerpo.decode("utf-8"))
                    self.sha[ruta] = sha
                return self._json(route, {"ok": True, "sha": sha})
            if metodo == "DELETE":
                self.escritos.append(("DELETE", ruta, None))
                self.cambio += 1
                for r in [r for r in self.archivos if r == ruta or r.startswith(ruta + "/")]:
                    del self.archivos[r]
                return self._json(route, {"ok": True})
        route.fulfill(status=404, body="{}")


def _portal_nube(navegador, sitio, archivos, clave=False, encendido=True):
    pagina, errores = _abrir_portal(navegador, sitio, clave=clave)
    worker = WorkerDeMentira(archivos)
    pagina.route("**/api/**", worker)
    if encendido:
        pagina.evaluate("localStorage.setItem('quempin_portal_nube', '1')")
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    return pagina, errores, worker


def _archivos():
    a = dict(_intercambio_de_prueba())
    a.pop("esquemas.json", None)
    return a


EN_LA_NUBE = "() => rc.dir && rc.dir.nbPrefijo === ''"


def test_en_la_nube_lee_y_puede_guardar_sin_la_carpeta_ni_la_contrasena(navegador, sitio):
    archivos = _archivos()
    pagina, errores, worker = _portal_nube(navegador, sitio, archivos)
    pagina.wait_for_function("() => rc.datos && rc.datos.requerimientos.length > 0 && rc.dir && rc.dir.nbPrefijo === ''")
    assert {r for lote in worker.lotes for r in lote} == set(archivos)
    # Se puede guardar: no es solo lectura y la franja del teléfono no aparece
    assert pagina.evaluate("rcEscribe() && !soloLectura() && !mv.activo")
    assert pagina.locator("#mvFranja").is_hidden()
    # Otra lectura pregunta con la marca y no baja nada: el Worker dice «igual»
    lotes = len(worker.lotes)
    pagina.evaluate("nb.leido = 0; rcCargar(true)")
    pagina.wait_for_function("() => !rc.leyendo")
    assert worker.indices[-1] == str(worker.cambio) and len(worker.lotes) == lotes
    assert errores == []
    pagina.context.close()


def test_el_indice_por_partes_trae_lo_nuevo_y_suelta_lo_quitado(navegador, sitio):
    archivos = _archivos()
    pagina, errores, worker = _portal_nube(navegador, sitio, archivos)
    pagina.wait_for_function("() => rc.datos && rc.dir && rc.dir.nbPrefijo === '' && !rc.leyendo")
    total = pagina.evaluate("nb.archivos.size")
    lotes = len(worker.lotes)
    # Otra persona deja un archivo y quita otro
    worker.archivos["publicado/avisos/otro.json"] = {"datos": {"v": 7}}
    worker.sha["publicado/avisos/otro.json"] = "a" * 32
    quitada = next(r for r in archivos if r.startswith("publicado/") and r != "publicado/requerimientos.json")
    del worker.archivos[quitada]
    worker.cambio += 1
    assert pagina.evaluate("nbTraer()") is True
    assert set(worker.partes[-1]["archivos"]) >= {"publicado/avisos/otro.json"} and quitada in worker.partes[-1]["quitados"]
    assert all(set(l) <= set(worker.partes[-1]["archivos"]) for l in worker.lotes[lotes:])      # no baja lo demás
    assert pagina.evaluate("nb.archivos.get('publicado/avisos/otro.json').d.datos.v") == 7
    assert pagina.evaluate("(r) => nb.archivos.has(r)", quitada) is False
    assert pagina.evaluate("nb.archivos.size") >= total      # lo que no cambió sigue ahí
    # Nada más que la hora de revisión: parcial y vacío, no es una falla
    worker.cambio += 1
    assert pagina.evaluate("nbTraer()") is True
    assert errores == []
    pagina.context.close()


def test_guardar_y_retirar_un_mensaje_del_buzon(navegador, sitio):
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    leido = pagina.evaluate("""async () => {
        const buzon = await rc.dir.getDirectoryHandle('buzon', { create: true });
        const w = await (await buzon.getFileHandle('20261228-prueba_portal_x.json', { create: true })).createWritable();
        await w.write(JSON.stringify({ tipo: 'prueba', texto: 'Café' }, null, 1));
        await w.close();
        // Lo guardado se ve al tiro, también al listar la carpeta
        const nombres = []; for await (const [n] of buzon.entries()) nombres.push(n);
        const f = await (await buzon.getFileHandle('20261228-prueba_portal_x.json')).getFile();
        const d = JSON.parse(await f.text());
        await buzon.removeEntry('20261228-prueba_portal_x.json');
        let despues = true; try { await buzon.getFileHandle('20261228-prueba_portal_x.json'); } catch (e) { despues = e.name; }
        return { nombres, d, despues };
    }""")
    assert "20261228-prueba_portal_x.json" in leido["nombres"]
    assert leido["d"] == {"tipo": "prueba", "texto": "Café"}
    assert leido["despues"] == "NotFoundError"
    metodo, ruta, cuerpo = worker.escritos[0]
    assert (metodo, ruta) == ("PUT", "buzon/20261228-prueba_portal_x.json")
    assert json.loads(cuerpo.decode("utf-8")) == {"tipo": "prueba", "texto": "Café"}
    assert worker.escritos[1][:2] == ("DELETE", "buzon/20261228-prueba_portal_x.json")
    assert errores == []
    pagina.context.close()


def test_un_adjunto_binario_va_tal_cual(navegador, sitio):
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    pagina.evaluate("""async () => {
        const c = await (await (await rc.dir.getDirectoryHandle('buzon', { create: true }))
            .getDirectoryHandle('adjuntos', { create: true })).getDirectoryHandle('rd-1', { create: true });
        const w = await (await c.getFileHandle('boleta.jpg', { create: true })).createWritable();
        await w.write(new Blob([new Uint8Array([255, 216, 255, 0, 128])], { type: 'image/jpeg' }));
        await w.close();
    }""")
    metodo, ruta, cuerpo = worker.escritos[0]
    assert (metodo, ruta) == ("PUT", "buzon/adjuntos/rd-1/boleta.jpg") and cuerpo == bytes([255, 216, 255, 0, 128])
    assert errores == []
    pagina.context.close()


def test_el_uso_del_portal_se_guarda_en_la_nube(navegador, sitio):
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    pagina.evaluate("usoGuardar()")
    pagina.wait_for_function("() => !uso.guardando")
    rutas = [r for m, r, _ in worker.escritos if m == "PUT"]
    assert any(re.match(r"^publicado/uso-portal/[a-z0-9]+\.json$", r) for r in rutas), rutas
    assert errores == []
    pagina.context.close()


def test_una_ruta_que_la_nube_no_acepta_falla_con_un_error(navegador, sitio):
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    nombre = pagina.evaluate("""async () => {
        const pub = await rc.dir.getDirectoryHandle('publicado');
        const w = await (await pub.getFileHandle('requerimientos.json', { create: true })).createWritable();
        await w.write('{}');
        try { await w.close(); return 'guardó'; } catch (e) { return e.name; }
    }""")
    assert nombre == "NotAllowedError"
    assert ("PUT", "publicado/requerimientos.json") not in [(m, r) for m, r, _ in worker.escritos]
    assert errores == []
    pagina.context.close()


def test_en_github_no_llama_a_la_nube(navegador, sitio):
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos(), clave=True, encendido=False)
    pagina.wait_for_function("() => !rc.leyendo")
    assert worker.indices == [] and worker.lotes == [] and worker.escritos == []
    assert errores == []
    pagina.context.close()


def test_si_la_nube_no_responde_sigue_como_antes(navegador, sitio):
    pagina, errores = _abrir_portal(navegador, sitio, clave=False)
    worker = WorkerDeMentira(_archivos())
    worker.falla = 500
    pagina.route("**/api/**", worker)
    pagina.evaluate("localStorage.setItem('quempin_portal_nube', '1')")
    pagina.reload()
    pagina.locator("#vistaInicio").wait_for()
    pagina.wait_for_function("() => !rc.leyendo && rc.sinDatos")
    assert not pagina.evaluate("mv.activo") and not pagina.evaluate("rcEscribe()")
    assert errores == []
    pagina.context.close()


# ---- Etapa 4: lo que la revisión de paridad encontró (2026-12-28) ------------------------------------------------------

def test_una_lectura_que_se_cruza_con_un_guardado_no_borra_lo_guardado(navegador, sitio):
    """El índice que pidió una lectura antes de un guardado no sabe de él: antes borraba de nb.archivos lo recién
    guardado (por 10 s un mensaje propio desaparecía y se podía mandar dos veces)."""
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    quedo = pagina.evaluate("""async () => {
        let soltar; const espera = new Promise((r) => { soltar = r; });
        const original = window.fetch;
        window.fetch = async (u, op) => { const r = await original(u, op); if (String(u).includes('/api/datos/indice')) await espera; return r; };
        nb.leido = 0; nb.cambio = null;
        const lectura = nbTraer();
        const otra = nbTraer();                                   // una sola lectura a la vez
        await new Promise((r) => setTimeout(r, 200));             // el índice viejo ya llegó y espera
        await nbGuardar('buzon/20261228-cruce_portal_x.json', new Blob(['{"tipo":"x"}']));
        soltar();
        await lectura;
        window.fetch = original;
        return { mismo: lectura === otra, esta: nb.archivos.has('buzon/20261228-cruce_portal_x.json'), leido: nb.leido };
    }""")
    assert quedo == {"mismo": True, "esta": True, "leido": 0}
    assert errores == []
    pagina.context.close()


def test_en_la_nube_se_reporta_una_observacion_y_salen_los_errores(navegador, sitio):
    """Antes el diálogo «Reportar» pedía conectar la carpeta y los errores automáticos nunca salían del navegador."""
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    assert pagina.evaluate("async () => { await obsPreparar(); return obs.acceso + ' ' + nbEsNube(obs.dir); }") == "listo true"
    _lanzar(pagina, "Falla de prueba en la nube")
    pagina.wait_for_function("() => er.tomados > 0 && !er.enviando")    # erTomar lo envía solo
    rutas = [r for m, r, _ in worker.escritos if m == "PUT"]
    assert any(re.match(r"^buzon/\d{8}-\d{6}_portal_observacion_[a-z0-9]+\.json$", r) for r in rutas), rutas
    assert errores and all("Falla de prueba en la nube" in e for e in errores)
    pagina.context.close()


def test_conexiones_dice_que_lee_y_guarda_en_la_nube(navegador, sitio):
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    pagina.evaluate("abrir('conexiones')")
    e = _estado_cx(pagina, {"biblioteca": "ok"})
    assert "nube" in e["biblioteca"][1].lower()
    assert pagina.evaluate("nbPorSharepoint()") is True          # con la cuenta, lo que la nube no guarda viene de SharePoint
    assert errores == []
    pagina.context.close()


def test_un_adjunto_con_tildes_se_guarda_en_la_nube(navegador, sitio):
    """El PDF de una rendición se llama «Rendición NB Diciembre 2026 1218-1530.pdf»: la regla de la nube lo acepta."""
    pagina, errores, worker = _portal_nube(navegador, sitio, _archivos())
    pagina.wait_for_function(EN_LA_NUBE)
    pagina.evaluate("""async () => {
        const c = await (await (await rc.dir.getDirectoryHandle('buzon', { create: true }))
            .getDirectoryHandle('adjuntos', { create: true })).getDirectoryHandle('rd-2', { create: true });
        const w = await (await c.getFileHandle('Rendición NB Diciembre 2026 1218-1530.pdf', { create: true })).createWritable();
        await w.write(new Blob([new Uint8Array([37, 80, 68, 70])]));
        await w.close();
    }""")
    assert worker.escritos[-1][:2] == ("PUT", "buzon/adjuntos/rd-2/Rendición NB Diciembre 2026 1218-1530.pdf")
    assert errores == []
    pagina.context.close()
