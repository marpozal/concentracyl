#!/usr/bin/env python3
"""Prueba corta (issue #5): cómo es el índice diario del BOE en 1960 (/boe/dias/).
Lee tres días y muestra la estructura del HTML. No guarda nada."""
import re
import sys
import time
import urllib.request
import urllib.robotparser

UA = "concentracyl (https://github.com/marpozal/concentracyl)"
rp = urllib.robotparser.RobotFileParser("https://www.boe.es/robots.txt")
rp.read()
for u in ["https://www.boe.es/boe/dias/1960/05/30/", "https://www.boe.es/boe/dias/1960/05/30/index.php?s=c",
          "https://www.boe.es/boe/dias/1960/10/12/"]:
    print("=" * 20, u, "permitido:", rp.can_fetch(UA, u))
    if not rp.can_fetch(UA, u):
        continue
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
            print("estado", r.status, r.geturl())
            h = r.read().decode("utf-8", "replace")
    except Exception as e:
        print("error", e)
        continue
    print("tamaño", len(h), "| pdf:", len(re.findall(r"\.pdf", h)), "| <li:", h.count("<li"),
          "| concentraci:", len(re.findall(r"(?i)concentraci", h)))
    for m in list(re.finditer(r"(?i)concentraci", h))[:2]:
        print("--- contexto:", re.sub(r"\s+", " ", h[max(0, m.start() - 600):m.end() + 600]))
    i = h.find(".pdf")
    print("--- primer pdf:", re.sub(r"\s+", " ", h[max(0, i - 800):i + 100]))
    time.sleep(3)
sys.exit(0)
