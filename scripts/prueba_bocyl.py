#!/usr/bin/env python3
"""Prueba (issue #5), BOCyL segunda parte: ¿el XML de un acuerdo trae el
perímetro en texto? ¿bocyl.jcyl.es permite leer boletines antiguos (1983-2019)?
Solo lee y escribe en el registro de GitHub Actions; no guarda nada."""
import re
import urllib.parse
import urllib.request
import urllib.robotparser

UA = "concentracyl-prueba"
URLS = [
    "http://bocyl.jcyl.es/boletines/2020/02/03/xml/BOCYL-D-03022020-13.xml",  # Rabanales 2020
    "https://bocyl.jcyl.es/boletines/1990/01/02/",
    "https://bocyl.jcyl.es/boletin.do?fechaBoletin=02/01/1990",
    "https://bocyl.jcyl.es/busquedaAvanzada.do",
]
rp = urllib.robotparser.RobotFileParser("https://bocyl.jcyl.es/robots.txt")
try:
    rp.read()
    print("ROBOTS bocyl:", urllib.request.urlopen(urllib.request.Request("https://bocyl.jcyl.es/robots.txt", headers={"User-Agent": UA}), timeout=60).read().decode("utf-8", "replace")[:800].replace("\n", " / "))
except Exception as e:  # noqa: BLE001
    print("ROBOTS bocyl: error", e)
for u in URLS:
    print(f"URL {u}: robots {'permitido' if rp.can_fetch(UA, u) else 'PROHIBIDO'}")
    if not rp.can_fetch(UA, u):
        continue
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
            x = r.read().decode("utf-8", "replace")
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x))
        m = re.search(r"[^.]{0,200}(per[ií]metro|t[ée]rminos? municipal)[^.]{0,400}", t)
        print(f"URL {u}: {len(x)} bytes | {m.group(0) if m else 'sin perímetro'} | INICIO {t[:300]}")
    except Exception as e:  # noqa: BLE001
        print(f"URL {u}: error {e}")
