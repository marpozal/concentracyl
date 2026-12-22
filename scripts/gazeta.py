#!/usr/bin/env python3
"""BOE anterior a septiembre de 1960 (issue #5): la API no lo sirve y el
robots.txt prohíbe el buscador histórico, pero permite los PDF diarios de
/gazeta/dias/. Este script los lee uno a uno (1 cada 2 s), saca su texto con
pdftotext y guarda solo lo que trata de concentración parcelaria en Castilla
y León. Los PDF no se guardan.

Uso: python3 scripts/gazeta.py AAAA-MM-DD AAAA-MM-DD
Salida: fuentes/boletines/gazeta-DESDE-HASTA.csv (una fila por zona citada) y
        fuentes/boletines/gazeta-DESDE-HASTA-paginas.jsonl.gz (texto de esas páginas)
"""
import csv
import datetime as dt
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CARPETA = os.path.join(RAIZ, "fuentes", "boletines")
UA = "concentracyl (https://github.com/marpozal/concentracyl)"
PAUSA = 2.0
PDF = "https://www.boe.es/gazeta/dias/{d:%Y}/{d:%m}/{d:%d}/pdfs/BOE-{d:%Y}-{n}.pdf"
DIA = "https://www.boe.es/gazeta/dias/{d:%Y}/{d:%m}/{d:%d}/"
# Desde 1960 el BOE ya no está en /gazeta/: cada día tiene su índice en /boe/dias/
# con un PDF por disposición (la API de sumarios solo empieza en septiembre).
DIA_BOE = "https://www.boe.es/boe/dias/{d:%Y}/{d:%m}/{d:%d}/"
PROV = "avila|burgos|leon|palencia|salamanca|segovia|soria|valladolid|zamora"
CP = re.compile(r"oncentraci\S{0,3}n\s+parcelari", re.I)
ZONA = re.compile(r"zona\s+(?:de\s+|del\s+)?([^()\[\]{}]{2,80}?)\s*[\(\[{]\s*(" + PROV + r")\S{0,2}\s*[\)\]}]", re.I)

rp = urllib.robotparser.RobotFileParser("https://www.boe.es/robots.txt")
for n in range(5):
    try:
        rp.read()
        break
    except OSError:
        time.sleep(30 * (n + 1))
_ultimo = [0.0]


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def leer(url):
    if not rp.can_fetch(UA, url):
        raise SystemExit(f"robots.txt no permite {url}")
    for n in range(4):
        espera = PAUSA - (time.time() - _ultimo[0])
        if espera > 0:
            time.sleep(espera)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                _ultimo[0] = time.time()
                return r.read()
        except urllib.error.HTTPError as e:
            _ultimo[0] = time.time()
            if e.code in (403, 404, 410):
                return None
        except OSError:  # URLError, timeout, conexión, SSL
            _ultimo[0] = time.time()
        time.sleep(15 * (n + 1))
    return False  # fallo del servidor


SIGUIENTE = {}  # año → número que se espera para el próximo número del BOE


def pdfs_del_indice(d):
    """Índice del día en /boe/dias/: PDF de las disposiciones de concentración parcelaria."""
    raw = leer(DIA_BOE.format(d=d))
    if not raw:
        return raw
    html = raw.decode("utf-8", "replace")
    out = []
    for trozo in re.split(r"<li\b", html)[1:]:
        if not CP.search(sin_tildes(re.sub(r"<[^>]+>", " ", trozo))):
            continue
        for href in dict.fromkeys(re.findall(r'href="([^"]+\.pdf)"', trozo)):
            u = urllib.parse.urljoin("https://www.boe.es/", href)
            pdf = leer(u)
            if pdf:
                out.append((u, pdf))
    return out


def pdfs_del_dia(d):
    if d.year >= 1960:
        return pdfs_del_indice(d)
    """El PDF del día se llama BOE-AAAA-N.pdf, con N el número del diario en el año.
    Hasta 1957 salía todos los días (N = día del año); después, no los domingos.
    Se prueban el número siguiente al último encontrado y esas dos reglas."""
    doy = d.timetuple().tm_yday
    domingos = sum(1 for k in range(doy) if (d - dt.timedelta(days=k)).weekday() == 6)
    sig = SIGUIENTE.get(d.year, 1)
    probados = set()
    # Algún día sale más de un número (extraordinarios): se prueba hasta sig + 3.
    for n in (sig, doy - domingos, sig + 1, sig + 2, sig + 3, doy):
        if n < 1 or n in probados:
            continue
        probados.add(n)
        u = PDF.format(d=d, n=n)
        raw = leer(u)
        if raw is False:
            return False
        if raw:
            SIGUIENTE[d.year] = n + 1
            return [(u, raw)]
    return []


def paginas(raw):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(raw)
        f.flush()
        txt = subprocess.run(["pdftotext", "-q", f.name, "-"], capture_output=True, text=True, timeout=300).stdout
    return txt.split("\f")


def main():
    desde, hasta = (dt.date.fromisoformat(x) for x in sys.argv[1:3])
    base = os.path.join(CARPETA, f"gazeta-{desde:%Y%m%d}-{hasta:%Y%m%d}")
    os.makedirs(CARPETA, exist_ok=True)
    filas, fallidos, sin_pdf = [], [], 0
    with gzip.open(base + "-paginas.jsonl.gz", "wt", encoding="utf-8") as pg:
        d = desde
        while d <= hasta:
            docs = pdfs_del_dia(d)
            if docs is False:
                fallidos.append(d.isoformat())
            elif not docs:
                sin_pdf += 1
            for url, raw in docs or []:
                for i, p in enumerate(paginas(raw), 1):
                    if not CP.search(p):
                        continue
                    t = re.sub(r"\s+", " ", sin_tildes(p))
                    zonas = {(m.group(1).strip(), m.group(2)) for m in ZONA.finditer(t)}
                    if not zonas:
                        continue
                    pg.write(json.dumps({"fecha": d.isoformat(), "pdf": url, "pagina": i, "texto": p}, ensure_ascii=False) + "\n")
                    for nombre, prov in sorted(zonas):
                        m = re.search(re.escape(nombre), t)
                        ctx = t[max(0, m.start() - 250):m.end() + 60] if m else ""
                        filas.append({"boletin": "BOE", "fecha": d.isoformat(), "pdf": url, "pagina": i,
                                      "zona": nombre, "provincia": prov, "contexto": ctx})
            if d.day == 1:
                print(f"{d:%Y-%m}: {len(filas)} citas de zonas de CyL, {len(fallidos)} días fallidos, {sin_pdf} sin PDF", flush=True)
                guardar(base, filas, fallidos)
            d += dt.timedelta(days=1)
    guardar(base, filas, fallidos)
    print(f"Fin: {len(filas)} citas, {len(fallidos)} días fallidos, {sin_pdf} días sin PDF")


def guardar(base, filas, fallidos):
    with open(base + ".csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["boletin", "fecha", "pdf", "pagina", "zona", "provincia", "contexto"])
        w.writeheader()
        w.writerows(filas)
    if fallidos:
        open(base + "-fallidos.txt", "w").write("\n".join(fallidos) + "\n")


if __name__ == "__main__":
    main()
