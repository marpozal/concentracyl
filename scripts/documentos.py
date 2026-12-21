#!/usr/bin/env python3
"""Inventario de los documentos que la Junta publica para cada zona (issues #3 y #4).

Lee la ficha HTML de cada zona en agriculturaganaderia.jcyl.es y sus subpáginas
de fase (DUP, ETP, BDF, ACU, TOM...), y anota:
  - los PDF de transparencia.jcyl.es (memorias, acuerdos, planos);
  - los enlaces a /binarios/ (solo se anotan: el robots.txt no deja descargarlos);
  - las páginas «Recurso» relacionadas, cuyo título suele ser un municipio.
De transparencia.jcyl.es descarga solo las memorias (_MEM_) para saber si
tienen texto o son escaneadas. Respeta el robots.txt de cada servidor y hace
una petición cada PAUSA segundos.

Uso: python3 scripts/documentos.py GRUPO [LIMITE]
  GRUPO: códigos de provincia separados por comas (p. ej. 24,49)
  LIMITE: número máximo de zonas (para pruebas)
Escribe fuentes/documentos/inventario-GRUPO.jsonl (una zona por línea).
"""
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ZONAS = os.path.join(RAIZ, "data", "zonas.json")
CARPETA = os.path.join(RAIZ, "fuentes", "documentos")
UA = "concentracyl (https://github.com/marpozal/concentracyl)"
PAUSA = 2.0
FICHA = ("https://agriculturaganaderia.jcyl.es/web/jcyl/AgriculturaGanaderia/es/"
         "Plantilla100Detalle/1246464862173/CParcelaria/{id}/CParcelaria")
ENLACE = re.compile(r"<a\b[^>]*?href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.S | re.I)

_robots, _ultimo = {}, {}


def permitido(url):
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        rp.read()
        _robots[base] = rp
    return _robots[base].can_fetch(UA, url)


def leer(url, intentos=3):
    """Devuelve (código, bytes). None si el robots.txt no lo permite."""
    url = urllib.parse.quote(url, safe=":/?&=%,#+")
    if not permitido(url):
        return None, b""
    host = urllib.parse.urlparse(url).netloc
    espera = PAUSA - (time.time() - _ultimo.get(host, 0))
    if espera > 0:
        time.sleep(espera)
    for n in range(intentos):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=90) as r:
                _ultimo[host] = time.time()
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            _ultimo[host] = time.time()
            if e.code in (403, 404, 410) or n == intentos - 1:
                return e.code, b""
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            _ultimo[host] = time.time()
            if n == intentos - 1:
                return 0, b""
        time.sleep(10 * (n + 1))
    return 0, b""


def enlaces(pagina, base):
    out = []
    for href, texto in ENLACE.findall(pagina):
        href = html.unescape(href).strip()
        if href.startswith(("javascript:", "mailto:", "#")):
            continue
        texto = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texto))).strip()
        out.append((urllib.parse.urljoin(base, href), texto))
    return out


def texto_pdf(datos):
    """Páginas y caracteres de texto de las 3 primeras páginas (0 = escaneado)."""
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(datos))
        t = "".join((p.extract_text() or "") for p in r.pages[:3])
        return len(r.pages), len(t.strip()), t[:1500]
    except Exception as e:  # PDF dañado o cifrado
        return None, None, f"error: {e}"[:200]


def zona(zid):
    ficha = FICHA.format(id=zid)
    res = {"zona": zid, "ficha": None, "subpaginas": [], "transparencia": [], "binarios": [], "recursos": [], "memorias": []}
    cod, datos = leer(ficha)
    res["ficha"] = cod
    if not datos:
        return res
    pendientes, vistas = [(ficha, datos)], {ficha}
    while pendientes:
        url, datos = pendientes.pop(0)
        for href, texto in enlaces(datos.decode("utf-8", "replace"), url):
            h = href.split("#")[0]
            if "transparencia.jcyl.es/concentracionparcelaria/" in h:
                if h not in (x["url"] for x in res["transparencia"]):
                    res["transparencia"].append({"url": h, "texto": texto, "pagina": url.split("/")[-3]})
            elif "/binarios/" in h:
                if h not in (x["url"] for x in res["binarios"]):
                    res["binarios"].append({"url": h, "texto": texto, "pagina": url.split("/")[-3]})
            elif re.search(r"/Plantilla100Detalle/\d+/CParcelaria/\d+/Recurso", h):
                res["recursos"].append({"url": h, "texto": texto})
            elif re.search(rf"/Plantilla100Detalle/\d+/(?!CParcelaria/)\w+/{zid}/CParcelaria$", h) and h not in vistas:
                vistas.add(h)
                c2, d2 = leer(h)
                res["subpaginas"].append({"url": h, "codigo": c2})
                if d2:
                    pendientes.append((h, d2))
    for t in res["transparencia"]:
        if re.search(r"_MEM_", t["url"], re.I):
            c3, d3 = leer(t["url"])
            pags, chars, muestra = texto_pdf(d3) if d3 else (None, None, f"http {c3}")
            res["memorias"].append({"url": t["url"], "paginas": pags, "caracteres": chars, "muestra": muestra})
    return res


def main():
    grupo = sys.argv[1].split(",")
    limite = int(sys.argv[2]) if len(sys.argv) > 2 else None
    d = json.load(open(ZONAS, encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    zs = [z for z in d["zonas"] if z[c["prov"]] in grupo]
    # Primero las zonas en curso: son las que más interesan.
    zs.sort(key=lambda z: (z[c["fase"]] == 9, z[c["id"]]))
    if limite:
        zs = zs[:limite]
    os.makedirs(CARPETA, exist_ok=True)
    salida = os.path.join(CARPETA, f"inventario-{'-'.join(grupo)}.jsonl")
    t0 = time.time()
    with open(salida, "w", encoding="utf-8") as f:
        for n, z in enumerate(zs, 1):
            r = zona(z[c["id"]])
            r["titulo"], r["fase"] = z[c["titulo"]], z[c["fase"]]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{n}/{len(zs)} {z[c['titulo']]}: ficha {r['ficha']}, {len(r['subpaginas'])} subpág., "
                  f"{len(r['transparencia'])} PDF transparencia, {len(r['binarios'])} binarios, "
                  f"{len(r['recursos'])} recursos, {len(r['memorias'])} memorias ({time.time() - t0:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
