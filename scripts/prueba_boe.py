#!/usr/bin/env python3
"""Prueba (issue #5), segunda parte: ¿el texto de cada decreto (XML del BOE)
trae el perímetro de la zona? ¿Desde qué año hay sumarios en la API?
Solo lee y escribe en el registro de GitHub Actions; no guarda nada."""
import re
import time
import urllib.request

UA = {"User-Agent": "concentracyl-prueba"}
IDS = ["BOE-A-1964-23393", "BOE-A-1964-20835", "BOE-A-1964-20840", "BOE-A-1964-20836"]
for i in IDS:
    url = f"https://www.boe.es/diario_boe/xml.php?id={i}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            x = r.read().decode("utf-8", "replace")
        texto = re.sub(r"<[^>]+>", " ", x.split("<texto>", 1)[-1])
        texto = re.sub(r"\s+", " ", texto)
        m = re.search(r"[^.]*per[ií]metro[^.]*\.", texto)
        print(f"PERIMETRO {i}: {m.group(0).strip() if m else 'NO ENCONTRADO'} || INICIO: {texto[:400]}")
    except Exception as e:  # noqa: BLE001
        print(f"ERROR {i}: {e}")
    time.sleep(2)

for f in ["19591231", "19600102", "19600104", "19600105", "19600107"]:
    req = urllib.request.Request(f"https://www.boe.es/datosabiertos/api/boe/sumario/{f}",
                                 headers={"Accept": "application/json", **UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"SUMARIO {f}: OK {len(r.read())} bytes")
    except Exception as e:  # noqa: BLE001
        print(f"SUMARIO {f}: {e}")
    time.sleep(2)
