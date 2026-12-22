#!/usr/bin/env python3
"""Municipio de una zona a partir de lo leído en su plano (prueba del issue 8).

Los planos no se descargan con programas (el robots.txt de la Junta lo prohíbe):
Alberto los baja a mano y lo leído se pasa aquí.

1. Cajetín: «Término municipal de X» → X, si existe en la provincia (NGMEP).
   Un pueblo que fue municipio («término municipal de Riego del Camino») se
   resuelve a su municipio actual.
2. Si no hay cajetín: los términos limítrofes escritos en los bordes del plano.
   La zona está en el municipio que linda con todos ellos (límites del IGN,
   fuentes/limites/vecinos.json). Si hay varios candidatos, no se decide.

Uso: python3 scripts/planos.py PROV "cajetín" "lindero 1" "lindero 2" ...
     (cajetín vacío "" si no se lee)
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vincular import cargar_indice, norm  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def codigos(prov, nombre, indice, todas=False):
    """Municipios con ese nombre (o con un pueblo de ese nombre si todas=True)."""
    filas = indice.get((prov, norm(nombre)), [])
    mun = {r["codmun"] for r in filas if r["tipo"] == "Municipio"}
    return mun or ({r["codmun"] for r in filas} if todas else set())


def leer(prov, cajetin, linderos):
    municipios, indice = cargar_indice()
    vecinos = json.load(open(os.path.join(RAIZ, "fuentes", "limites", "vecinos.json")))
    if cajetin:
        c = codigos(prov, cajetin, indice, todas=True)
        if len(c) == 1:
            m = c.pop()
            return {"metodo": "cajetín", "municipio": municipios[m], "codmun": m}
    # Un lindero puede estar en otra provincia: se busca en todas.
    provs = {k[0] for k in indice}
    sets = []
    for n in linderos:
        c = set().union(*(codigos(p, n, indice) for p in provs))
        if c:
            sets.append((n, c))
    if not sets:
        return {"metodo": "linderos", "municipio": None, "motivo": "ningún lindero leído es un municipio"}
    cand = None
    for _, c in sets:
        lindan = set().union(*(set(vecinos.get(x, [])) for x in c))
        cand = lindan if cand is None else cand & lindan
    cand = {x for x in cand if x[:2] == prov}
    nombres = sorted(municipios.get(x, x) for x in cand)
    if len(cand) == 1:
        m = cand.pop()
        return {"metodo": "linderos", "municipio": municipios[m], "codmun": m, "linderos": [n for n, _ in sets]}
    return {"metodo": "linderos", "municipio": None, "candidatos": nombres, "linderos": [n for n, _ in sets]}


if __name__ == "__main__":
    print(json.dumps(leer(sys.argv[1], sys.argv[2], sys.argv[3:]), ensure_ascii=False, indent=1))
