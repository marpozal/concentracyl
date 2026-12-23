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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anonimizar import marca  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CARPETA = os.path.join(RAIZ, "fuentes", "boletines")
UA = "concentracyl (https://github.com/marpozal/concentracyl)"
PAUSA = 2.0
PDF = "https://www.boe.es/gazeta/dias/{d:%Y}/{d:%m}/{d:%d}/pdfs/BOE-{d:%Y}-{n}.pdf"
DIA = "https://www.boe.es/gazeta/dias/{d:%Y}/{d:%m}/{d:%d}/"
# En 1960 el BOE ya no está en /gazeta/ sino en /boe/dias/, sin índice HTML hasta
# septiembre: sumario en PDF y un PDF por disposición (páginas inicio-fin).
SUMARIO = "https://www.boe.es/boe/dias/{d:%Y}/{d:%m}/{d:%d}/pdfs/BOE-S-{d:%Y}-{n}.pdf"
DISPO = "https://www.boe.es/boe/dias/{d:%Y}/{d:%m}/{d:%d}/pdfs/A{a:05d}-{b:05d}.pdf"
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


MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
SIGUIENTE = {}  # año → número que se espera para el próximo número del BOE


def pdfs_del_sumario(d):
    """1960 (hasta septiembre): no hay PDF diario ni índice HTML, pero sí el sumario
    en PDF (BOE-S-AAAA-N.pdf) y un PDF por disposición (Ainicio-fin.pdf). Del
    sumario se sacan las zonas de CyL y su página; luego se baja esa disposición."""
    # El servidor sirve el sumario por su nombre aunque la carpeta sea de otro día,
    # así que se comprueba que la cabecera del sumario trae esta fecha.
    doy = d.timetuple().tm_yday
    domingos = sum(1 for k in range(doy) if (d - dt.timedelta(days=k)).weekday() == 6)
    fecha = f"{d.day}de{MESES[d.month - 1]}de{d.year}"
    raw = None
    for n in sorted(range(doy - domingos - 6, doy - domingos + 2), key=lambda n: abs(n - (doy - domingos))):
        if n < 1:
            continue
        u = SUMARIO.format(d=d, n=n)
        r = leer(u)
        if r is False:
            return False
        if r and fecha in re.sub(r"[^a-z0-9]", "", sin_tildes(paginas(r)[0][:1500])):
            raw = r
            SIGUIENTE[d.year] = n + 1
            break
    if not raw:
        return []
    t = re.sub(r"\s+", " ", sin_tildes(" ".join(paginas(raw))))
    out, vistas = [], set()
    for m in ZONA.finditer(t):
        if "parcel" not in t[max(0, m.start() - 200):m.start()]:
            continue
        pag = re.search(r"\b(\d{3,5})\b", t[m.end():m.end() + 120])
        if not pag or int(pag.group(1)) in vistas:
            continue
        p = int(pag.group(1))
        vistas.add(p)
        for fin in range(p, p + 4):
            u = DISPO.format(d=d, a=p, b=fin)
            pdf = leer(u)
            if pdf is False:
                return False
            if pdf:
                out.append((u, pdf))
                break
        else:
            out.append((SUMARIO.format(d=d, n=SIGUIENTE[d.year] - 1), raw))
    return out


def pdfs_del_dia(d):
    if d.year >= 1960:
        return pdfs_del_sumario(d)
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
                                      "zona": nombre, "provincia": prov, "contexto": marca(ctx)})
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
