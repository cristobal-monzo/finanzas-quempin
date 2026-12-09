# -*- coding: utf-8 -*-
"""El cálculo que la Calculadora Técnica guarda en un proyecto cumple el contrato (2026-12-09).

La Calculadora es otro repositorio (publica por `git push` a su rama `main`) y arma su sobre con `armarCalculo`
(`assets/proyecto-calculos.js`). Este test corre esa función con node y valida lo que sale con el esquema
`calculos-proyecto` de aquí: si uno de los dos cambia sin el otro, falla. Se salta si no está el repositorio al lado o node
(el CI solo tiene este repositorio). `QUEMPIN_CALCULADORA` apunta a otra copia (por ejemplo, un worktree)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import esquemas

AQUI = Path(__file__).resolve()
CANDIDATOS = [Path(os.environ["QUEMPIN_CALCULADORA"])] if os.environ.get("QUEMPIN_CALCULADORA") else []
CANDIDATOS += [AQUI.parents[3] / "Calculadora Técnica", AQUI.parents[5] / "Calculadora Técnica",
               Path.home() / "OneDrive - QUEMPIN SPA" / "Escritorio" / "Proyectos Claude" / "Calculadora Técnica"]
MODULO = next((c / "assets" / "proyecto-calculos.js" for c in CANDIDATOS if (c / "assets" / "proyecto-calculos.js").is_file()), None)

pytestmark = pytest.mark.skipif(MODULO is None or not shutil.which("node"), reason="falta el repositorio de la Calculadora o node")


def _armar(**extra):
    args = {"id": "k3j4h5q2x9", "req": 908, "modulo": "hidrogeno", "nombre": "Tubería del estanque", "entradas": {"flujo": "{}"},
            "resumen": {"veredicto": "revisar", "kpis": [{"etiqueta": "Diámetro", "valor": "1/2 in"}]}, "por": "NB"}
    args.update(extra)
    js = ("import { armarCalculo } from %s; const a = JSON.parse(process.argv[1]); a.ahora = new Date('2026-12-09T18:00:00.000Z');"
          " console.log(JSON.stringify(armarCalculo(a)));") % json.dumps(MODULO.as_uri())
    salida = subprocess.run(["node", "--input-type=module", "-e", js, json.dumps(args)], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(salida.stdout)


def test_lo_que_arma_la_calculadora_cumple_el_esquema():
    assert esquemas.validar_publicacion("calculos-proyecto", _armar()) == []


@pytest.mark.parametrize("modulo", ["hidrogeno", "gn-glp", "otros-gases", "diametro"])
def test_cada_modulo_de_la_calculadora_es_uno_del_esquema(modulo):
    assert esquemas.validar_publicacion("calculos-proyecto", _armar(modulo=modulo)) == []


def test_sin_resumen_ni_autor_tambien_cumple():
    sobre = _armar(resumen={}, por="")
    assert esquemas.validar_publicacion("calculos-proyecto", sobre) == []
    assert "por" not in sobre["datos"]


def test_un_n_que_no_es_de_la_planilla_no_cumple():
    assert esquemas.validar_publicacion("calculos-proyecto", _armar(req="N-908")) != []
