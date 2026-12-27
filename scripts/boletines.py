#!/usr/bin/env python3
"""Recoge del BOE y del BOCyL todas las disposiciones de concentración
parcelaria (issue #5). Solo lee fuentes oficiales y públicas, respeta su
robots.txt y espacia las peticiones.

Uso:
  python3 scripts/boletines.py boe   1960 1983   # API de datos abiertos del BOE
  python3 scripts/boletines.py bocyl 1983 2019   # sumarios diarios de bocyl.jcyl.es
  python3 scripts/boletines.py csv               # dataset del BOCyL (2020 en adelante)

Cada orden escribe un CSV en fuentes/boletines/ con: boletin, fecha, id,
organismo, titulo, pdf, html. El emparejamiento con las zonas se hace aparte.
"""
import csv
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CARPETA = os.path.join(RAIZ, "fuentes", "boletines")
UA = "concentracyl (https://github.com/marpozal/concentracyl)"
PAUSA = 1.0  # segundos entre peticiones a un mismo servidor
CAMPOS = ["boletin", "fecha", "id", "organismo", "titulo", "pdf", "html"]
BOE_API = "https://www.boe.es/datosabiertos/api/boe/sumario/{:%Y%m%d}"
BOCYL_SUM = "https://bocyl.jcyl.es/boletin.do?fechaBoletin={:%d/%m/%Y}"
BOCYL_CSV = "https://datosabiertos.jcyl.es/web/jcyl/risp/es/sector-publico/bocyl/1284948181134.csv"

_robots = {}
FALLIDOS = []  # direcciones que el servidor no sirvió tras varios intentos


def permitido(url):
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        for n in range(5):  # el servidor a veces no responde al primer intento
            try:
                rp.read()
                break
            except OSError:
                if n == 4:
                    raise
                time.sleep(30 * (n + 1))
        _robots[base] = rp
    return _robots[base].can_fetch(UA, url)


def leer(url, aceptar=None, intentos=4):
    if not permitido(url):
        raise SystemExit(f"robots.txt no permite {url}")
    cab = {"User-Agent": UA}
    if aceptar:
        cab["Accept"] = aceptar
    for n in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if n == intentos - 1:
                # Un error del servidor en un día suelto no tira todo el trabajo:
                # se apunta y se reintenta al final.
                print(f"Fallo {e.code} en {url}", flush=True)
                FALLIDOS.append(url)
                return None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if n == intentos - 1:
                print(f"Fallo de conexión en {url}: {e}", flush=True)
                FALLIDOS.append(url)
                return None
        time.sleep(10 * (n + 1))
    return None


def es_cp(texto):
    t = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return "concentracion parcelaria" in t


def dias(desde, hasta, laborables=False):
    d, fin = dt.date(desde, 1, 1), min(dt.date(hasta, 12, 31), dt.date.today())
    while d <= fin:
        if not laborables or d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


def guardar(nombre, filas):
    os.makedirs(CARPETA, exist_ok=True)
    ruta = os.path.join(CARPETA, nombre)
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(filas)
    print(f"{ruta}: {len(filas)} disposiciones")


def reintentando(fechas, plantilla):
    """Recorre las fechas y, al final, vuelve una vez sobre las que fallaron."""
    fechas = list(fechas)
    yield from fechas
    pendientes = [d for d in fechas if plantilla.format(d) in FALLIDOS]
    if pendientes:
        print(f"Reintentando {len(pendientes)} días que fallaron", flush=True)
        time.sleep(60)
        for d in pendientes:
            FALLIDOS.remove(plantilla.format(d))
            yield d


def guardar_fallidos(nombre):
    """Deja constancia de los días que no se pudieron leer, para no darlos por vacíos."""
    ruta = os.path.join(CARPETA, nombre.replace(".csv", "-fallidos.txt"))
    if FALLIDOS:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("\n".join(FALLIDOS) + "\n")
        print(f"{len(FALLIDOS)} días sin leer: {ruta}")
    elif os.path.exists(ruta):
        os.remove(ruta)


def items_boe(nodo, organismo=""):
    """Recorre el JSON del sumario; organismo = departamento / epígrafe."""
    if isinstance(nodo, dict):
        if "nombre" in nodo and ("item" in nodo or "epigrafe" in nodo):
            organismo = f"{organismo} / {nodo['nombre']}".strip(" /") if "epigrafe" not in nodo else nodo["nombre"]
        if "titulo" in nodo and "identificador" in nodo:
            yield organismo, nodo
        for v in nodo.values():
            yield from items_boe(v, organismo)
    elif isinstance(nodo, list):
        for v in nodo:
            yield from items_boe(v, organismo)


def boe(desde, hasta):
    filas, vistos, sin = [], set(), 0
    nombre = f"boe-{desde}-{hasta}.csv"
    for d in reintentando(dias(desde, hasta), BOE_API):
        raw = leer(BOE_API.format(d), aceptar="application/json")
        time.sleep(PAUSA)
        if raw is None:
            sin += 1
            continue
        for org, i in items_boe(json.loads(raw)):
            if i["identificador"] in vistos or not es_cp(i["titulo"]):
                continue
            vistos.add(i["identificador"])
            pdf = i.get("url_pdf")
            filas.append({"boletin": "BOE", "fecha": d.isoformat(), "id": i["identificador"],
                          "organismo": org, "titulo": i["titulo"],
                          "pdf": pdf.get("texto", "") if isinstance(pdf, dict) else (pdf or ""),
                          "html": i.get("url_html", "")})
        if d.day == 1 and d.month == 1:
            print(f"BOE {d.year}: {len(filas)} disposiciones hasta ahora", flush=True)
            guardar(nombre, filas)  # copia parcial: si algo falla, no se pierde lo hecho
    print(f"BOE: {sin} días sin sumario")
    guardar(nombre, filas)
    guardar_fallidos(nombre)


PARRAFO = re.compile(r"<h4[^>]*>(?P<org>.*?)</h4>|<p>(?P<tit>.*?)</p>\s*<ul class=\"descargaBoletin\">(?P<ul>.*?)</ul>", re.S)


def texto_html(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def sumario_bocyl(raw, d):
    """Disposiciones de concentración parcelaria del sumario del día d y cuántas
    disposiciones trae en total. (None, 0) si ese día no hay boletín."""
    try:
        h = raw.decode("utf-8")
    except UnicodeDecodeError:
        h = raw.decode("latin-1")
    if "Sumario BOCYL" not in h:
        return None, 0
    filas, total, org = [], 0, ""
    for m in PARRAFO.finditer(h.split('<div id="resultados">', 1)[-1]):
        if m.group("tit") is None:  # cabecera de organismo (puede venir vacía)
            org = texto_html(m.group("org") or "") or org
            continue
        total += 1
        tit = texto_html(m.group("tit"))
        if not es_cp(tit):
            continue
        ul = re.sub(r"<!--.*?-->", "", m.group("ul"), flags=re.S)
        pdf = re.search(r"href='([^']+\.pdf)'", ul)
        htm = re.search(r"href='([^']+\.do)'", ul)
        ident = re.search(r"(BOCYL-D-[\d-]+)", ul)
        filas.append({"boletin": "BOCyL", "fecha": d.isoformat(), "id": ident.group(1) if ident else "",
                      "organismo": org, "titulo": tit, "pdf": pdf.group(1) if pdf else "",
                      "html": urllib.parse.urljoin("https://bocyl.jcyl.es/", htm.group(1)) if htm else ""})
    return filas, total


def bocyl(desde, hasta):
    filas, vacios = [], 0
    nombre = f"bocyl-{desde}-{hasta}.csv"
    for d in reintentando(dias(desde, hasta, laborables=True), BOCYL_SUM):
        raw = leer(BOCYL_SUM.format(d))
        time.sleep(PAUSA)
        nuevas = sumario_bocyl(raw, d)[0] if raw else None
        if nuevas is None:
            vacios += 1
            continue
        filas.extend(nuevas)
        if d.month == 1 and d.day <= 7 and d.weekday() == 0:
            print(f"BOCyL {d.year}: {len(filas)} disposiciones hasta ahora", flush=True)
            guardar(nombre, filas)
    print(f"BOCyL: {vacios} días laborables sin boletín")
    guardar(nombre, filas)
    guardar_fallidos(nombre)


def bocyl_csv():
    raw = leer(BOCYL_CSV)
    texto = raw.decode("utf-8", "replace")
    if texto.count("\ufffd") > 50:
        texto = raw.decode("latin-1")
    lineas = texto.splitlines()
    cab = lineas[0].lstrip("\ufeff").split("#")
    c = {k: i for i, k in enumerate(cab)}
    filas = []
    for ln in lineas[1:]:
        p = ln.split("#")
        if len(p) != len(cab):
            continue
        tit = p[c["Título"]].strip().strip('"')
        if not es_cp(tit):
            continue
        fecha = dt.datetime.strptime(p[c["Fecha Publicación"]], "%d/%m/%Y").date().isoformat()
        pdf = p[c["Enlace fichero pdf"]]
        ident = re.search(r"(BOCYL-D-[\d-]+)", pdf)
        filas.append({"boletin": "BOCyL", "fecha": fecha, "id": ident.group(1) if ident else "",
                      "organismo": p[c["Organismo"]], "titulo": tit, "pdf": pdf,
                      "html": p[c["Enlace fichero html"]]})
    guardar("bocyl-datosabiertos.csv", filas)


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "boe":
        boe(int(sys.argv[2]), int(sys.argv[3]))
    elif orden == "bocyl":
        bocyl(int(sys.argv[2]), int(sys.argv[3]))
    elif orden == "csv":
        bocyl_csv()
    else:
        raise SystemExit(__doc__)
