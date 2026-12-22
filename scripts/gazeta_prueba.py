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
import subprocess, tempfile
for u in ["https://www.boe.es/boe/dias/1960/05/30/pdfs/BOE-S-1960-129.pdf",
          "https://www.boe.es/gazeta/dias/1960/05/30/pdfs/BOE-1960-129.pdf",
          "https://www.boe.es/boe/dias/1960/05/30/pdfs/A07289-07290.pdf",
          "https://www.boe.es/gazeta/dias/1960/01/30/pdfs/BOE-1960-26.pdf"]:
    print("=" * 20, u, "permitido:", rp.can_fetch(UA, u))
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
            raw = r.read()
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(raw); f.flush()
            t = subprocess.run(["pdftotext", "-q", f.name, "-"], capture_output=True, text=True).stdout
        print("bytes", len(raw), "páginas", t.count("\f"), "| concentraci:", len(re.findall(r"(?i)concentraci", t)))
        print(re.sub(r"\s+", " ", t[:700]))
        for m in list(re.finditer(r"(?i)parcelaria", t))[:2]:
            print("--- contexto:", re.sub(r"\s+", " ", t[max(0, m.start() - 300):m.end() + 200]))
    except Exception as e:
        print("error", e)
    time.sleep(3)
sys.exit(0)
