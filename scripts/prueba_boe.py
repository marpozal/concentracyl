#!/usr/bin/env python3
"""Prueba (issue #5): ¿la API de datos abiertos del BOE da los sumarios de
1953-1983 y en ellos aparecen los decretos de concentración parcelaria?
Solo lee y escribe avisos en el registro de GitHub Actions; no guarda nada."""
import json
import time
import unicodedata
import urllib.request

API = "https://www.boe.es/datosabiertos/api/boe/sumario/{}"
FECHAS = ["19530605", "19581105", "19641124", "19641205", "19650101", "19661010",
          "19691001", "19710104", "19750301", "19801015", "19830301"]


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def items(nodo):
    if isinstance(nodo, dict):
        if "titulo" in nodo and "identificador" in nodo:
            yield nodo
        for v in nodo.values():
            yield from items(v)
    elif isinstance(nodo, list):
        for v in nodo:
            yield from items(v)


for f in FECHAS:
    req = urllib.request.Request(API.format(f), headers={"Accept": "application/json",
                                                          "User-Agent": "concentracyl-prueba"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            datos = json.load(r)
        todos = list(items(datos))
        cp = [i for i in todos if "concentracion parcelaria" in sin_tildes(i["titulo"])]
        print(f"::notice title=BOE {f}::{len(todos)} disposiciones, {len(cp)} de concentración parcelaria")
        for i in cp[:6]:
            urls = {k: v for k, v in i.items() if k.startswith("url")}
            print(f"::notice title=BOE {f} {i['identificador']}::{i['titulo'][:300]} | {json.dumps(urls)[:300]}")
    except Exception as e:  # noqa: BLE001
        print(f"::warning title=BOE {f}::{type(e).__name__}: {e}")
    time.sleep(2)
