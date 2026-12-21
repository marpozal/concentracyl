#!/usr/bin/env python3
"""Prueba (issue #5): ¿se puede leer el BOE anterior a septiembre de 1960?
Lee el robots.txt de boe.es, mira el buscador de la colección histórica y
comprueba si un PDF diario de 1955 tiene texto. No descarga nada en masa."""
import io
import re
import sys
import urllib.parse
import urllib.request
import urllib.robotparser

UA = "concentracyl (https://github.com/marpozal/concentracyl)"


def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=90) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, "", e.read()[:3000]
    except Exception as e:
        return 0, "", str(e).encode()


print("=== robots.txt")
c, _, b = get("https://www.boe.es/robots.txt")
print(c); print(b.decode("utf-8", "replace"))
rp = urllib.robotparser.RobotFileParser()
rp.parse(b.decode("utf-8", "replace").splitlines())
pruebas = ["https://www.boe.es/buscar/gazeta.php", "https://www.boe.es/buscar/gazeta.php?accion=Buscar",
           "https://www.boe.es/gazeta/dias/1955/06/08/pdfs/BOE-1955-159.pdf",
           "https://www.boe.es/datosabiertos/api/boe/sumario/19550608",
           "https://www.boe.es/buscar/doc.php?id=BOE-A-1955-10000"]
for u in pruebas:
    print("permitido" if rp.can_fetch(UA, u) else "PROHIBIDO", u)
if not rp.can_fetch(UA, pruebas[0]):
    print("El buscador histórico está prohibido: no sigo con él.")
else:
    print("=== formulario del buscador histórico")
    c, t, b = get(pruebas[0])
    h = b.decode("utf-8", "replace")
    print(c, t, len(h))
    for m in re.finditer(r"<(form|input|select|option)[^>]*>", h):
        s = m.group(0)
        if "option" in s and len(s) > 120:
            continue
        print("  ", s[:200])
print("=== API de sumarios con fechas antiguas")
for d in ["19550608", "19580115", "19600301", "19600601", "19600801", "19600905"]:
    c, t, b = get(f"https://www.boe.es/datosabiertos/api/boe/sumario/{d}")
    print(d, c, t, len(b))
print("=== PDF diario de 1955")
u = pruebas[2]
if rp.can_fetch(UA, u):
    c, t, b = get(u)
    print(c, t, len(b), "bytes")
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(b))
        print("páginas", len(r.pages))
        total = 0
        for i, p in enumerate(r.pages):
            tx = p.extract_text() or ""
            total += len(tx)
            if re.search(r"oncentraci[oó]n\s+parcelaria", tx, re.I):
                k = re.search(r"oncentraci[oó]n\s+parcelaria", tx, re.I).start()
                print(f"--- página {i + 1}: {tx[max(0, k - 600):k + 900]}")
        print("caracteres de texto en total", total)
    except Exception as e:
        print("error leyendo el PDF:", e)
