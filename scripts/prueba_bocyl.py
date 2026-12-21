#!/usr/bin/env python3
"""Prueba (issue #5): ¿el dataset de disposiciones del BOCyL (datos abiertos,
CC BY 4.0) sirve para encontrar los acuerdos de concentración parcelaria?
Solo lee y escribe en el registro de GitHub Actions; no guarda nada."""
import csv
import io
import json
import re
import unicodedata
import urllib.parse
import urllib.request
import urllib.robotparser

UA = "concentracyl-prueba"
CSV_URL = "https://datosabiertos.jcyl.es/web/jcyl/risp/es/sector-publico/bocyl/1284948181134.csv"
ODS = "https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets?where=search(%22bocyl%22)&limit=20"


def permitido(url):
    p = urllib.parse.urlparse(url)
    rp = urllib.robotparser.RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        rp.read()
    except Exception as e:  # noqa: BLE001
        print(f"ROBOTS {p.netloc}: no se pudo leer ({e})")
        return True
    ok = rp.can_fetch(UA, url)
    print(f"ROBOTS {p.netloc}: {'permitido' if ok else 'PROHIBIDO'} {p.path}")
    return ok


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:
        return r.read()


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


# 1. Catálogo Opendatasoft: ¿hay un dataset del BOCyL con API?
if permitido(ODS):
    try:
        d = json.loads(get(ODS))
        for r in d.get("results", []):
            print(f"ODS DATASET: {r.get('dataset_id')} | {r.get('metas', {}).get('default', {}).get('title')} | "
                  f"registros {r.get('metas', {}).get('default', {}).get('records_count')}")
    except Exception as e:  # noqa: BLE001
        print(f"ODS ERROR: {e}")

# 2. CSV de datos.gob.es
if permitido(CSV_URL):
    try:
        raw = get(CSV_URL)
        print(f"CSV: {len(raw)} bytes")
        texto = raw.decode("utf-8", "replace")
        if texto.count("\ufffd") > 50:
            texto = raw.decode("latin-1")
        sep = ";" if texto[:2000].count(";") > texto[:2000].count(",") else ","
        filas = list(csv.reader(io.StringIO(texto), delimiter=sep))
        cab = filas[0]
        print(f"CSV COLUMNAS ({len(cab)}): {cab}")
        print(f"CSV FILAS: {len(filas) - 1}")
        print(f"CSV EJEMPLO: {filas[1][:12]}")
        fechas = sorted(m.group(0) for f in filas[1:] for c in f[:6] for m in [re.search(r"(19|20)\d\d-\d\d-\d\d|\d\d/\d\d/(19|20)\d\d", c)] if m)
        if fechas:
            print(f"CSV FECHAS: de {fechas[0]} a {fechas[-1]}")
        cp = [f for f in filas[1:] if "concentracion parcelaria" in sin_tildes(" ".join(f))]
        print(f"CSV CONCENTRACION PARCELARIA: {len(cp)} filas")
        for f in cp[:8]:
            print(f"CSV CP: {' | '.join(c[:250] for c in f)}")
        for f in cp[-4:]:
            print(f"CSV CP (final): {' | '.join(c[:250] for c in f)}")
    except Exception as e:  # noqa: BLE001
        print(f"CSV ERROR: {e}")
