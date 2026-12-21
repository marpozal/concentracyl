#!/usr/bin/env python3
"""Prueba (issue #5): estructura HTML de los sumarios antiguos del BOCyL."""
import re
import time
import urllib.request

UA = {"User-Agent": "concentracyl-prueba"}
for f in ["02/01/1990", "15/03/1995", "04/06/2005", "01/02/1984"]:
    u = f"https://bocyl.jcyl.es/boletin.do?fechaBoletin={f}"
    try:
        x = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        try:
            h = x.decode("utf-8")
        except UnicodeDecodeError:
            h = x.decode("latin-1")
        hrefs = re.findall(r'href="([^"]+)"', h)
        docs = [a for a in hrefs if re.search(r"\.(pdf|do|xml)", a) and "boletin" in a.lower() or "BOCYL-D" in a]
        print(f"SUM {f}: {len(h)} chars, {len(docs)} enlaces de documentos; ejemplos {docs[:4]}")
        i = h.find(docs[0]) if docs else -1
        print(f"HTML {f}: {re.sub(r'\s+', ' ', h[max(0, i - 1500):i + 400])}")
    except Exception as e:  # noqa: BLE001
        print(f"SUM {f}: error {e}")
    time.sleep(2)
