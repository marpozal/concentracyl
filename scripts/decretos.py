#!/usr/bin/env python3
"""Lee el texto de los decretos de utilidad pública de cada zona (issue #5)
y busca en él los municipios y pueblos: «término municipal de…», «entidad
local menor de…», «anejo de…».

Entrada: fuentes/boletines/*.csv (descargados con boletines.py) y data/zonas.json.
Salida:  fuentes/decretos/decretos.jsonl, una disposición por línea, con los
fragmentos del texto y los lugares del Nomenclátor que aparecen en ellos.
Las conclusiones (qué municipios tiene cada zona) se sacan aparte, a mano o
con otro script: aquí solo se recoge lo que dice el boletín.

Uso: python3 scripts/decretos.py [LIMITE]
Respeta el robots.txt de boe.es y bocyl.jcyl.es y hace 1 petición por segundo.
"""
import csv
import glob
import html
import io
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boletines import leer  # noqa: E402  (mismas pausas, reintentos y robots.txt)
from vincular import cargar_indice, limpiar, norm  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SALIDA = os.path.join(RAIZ, "fuentes", "decretos", "decretos.jsonl")
PROV = {"avila": "05", "burgos": "09", "leon": "24", "palencia": "34", "salamanca": "37",
        "segovia": "40", "soria": "42", "valladolid": "47", "zamora": "49"}
ZONA = re.compile(r"zona (?:de concentracion parcelaria )?(?:de |del |denominada )?(.+?)\s*\((" + "|".join(PROV) + r")\)")
CLAVES = re.compile(r"t[eé]rminos? municipal(?:es)?|entidad(?:es)? locales? menor(?:es)?|anejos?\b|per[ií]metro|pueblos? de", re.I)


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def emparejar():
    """Disposiciones de utilidad pública de Castilla y León que nombran una zona del portal."""
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    idx = {}
    for z in d["zonas"]:
        for v in {limpiar(z[c["titulo"]]), norm(re.sub(r"\(.*?\)", "", z[c["titulo"]]))}:
            if v:
                idx.setdefault((z[c["prov"]], v), []).append((z[c["id"]], z[c["titulo"]]))
    out = []
    for f in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "*.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            t = re.sub(r"\s+", " ", sin_tildes(r["titulo"]))
            if not re.search(r"utilidad publica", t):
                continue
            for nombre, p in ZONA.findall(t):
                for zid, tit in idx.get((PROV[p], limpiar(nombre)), []) or idx.get((PROV[p], norm(nombre)), []):
                    out.append({**r, "zona": zid, "titulo_zona": tit, "prov": PROV[p]})
    return out


def texto(r):
    """Texto de la disposición: la versión HTML del boletín, sin etiquetas."""
    url = r["html"] or r["pdf"]
    raw = leer(url) if url else None
    if not raw:
        return url, ""
    h = raw.decode("utf-8", "replace")
    if r["boletin"] == "BOE":
        m = re.search(r'<div id="textoxslt">(.*?)</div>\s*<!--', h, re.S) or re.search(r'<div id="textoxslt">(.*)', h, re.S)
        h = m.group(1) if m else h
    h = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
    # El BOE antiguo no tiene versión HTML («Texto no disponible»): se lee el PDF.
    if len(t) < 300 and r["pdf"]:
        raw = leer(r["pdf"])
        if raw:
            try:
                from pypdf import PdfReader
                t = re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)).strip()
                url = r["pdf"]
            except Exception as e:  # PDF dañado
                print(f"PDF ilegible {r['pdf']}: {e}", flush=True)
    return url, t


def lugares(frag, prov, indice, municipios):
    """Nombres del Nomenclátor de la provincia que aparecen en el fragmento (los más largos primero)."""
    n = " " + norm(frag) + " "
    encontrados = []
    for (p, clave), filas in indice.items():
        if p != prov or len(clave) < 4 or f" {clave} " not in n:
            continue
        for r in filas:
            encontrados.append({"nombre": r["nombre"], "tipo": r["tipo"], "codmun": r["codmun"],
                                "municipio": municipios.get(r["codmun"], ""),
                                "entidad": "" if r["tipo"] == "Municipio" else r["codine"], "clave": clave})
    # Un nombre contenido en otro más largo que también aparece («Santa María» en «Santa María del Páramo») no cuenta.
    claves = {e["clave"] for e in encontrados}
    return [e for e in encontrados if not any(e["clave"] != k and f" {e['clave']} " in f" {k} " for k in claves)]


def main():
    limite = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else None
    municipios, indice = cargar_indice()
    disp = emparejar()
    print(f"Disposiciones de utilidad pública emparejadas con zonas: {len(disp)} "
          f"({len({d['zona'] for d in disp})} zonas)", flush=True)
    if limite:
        disp = disp[:: max(1, len(disp) // limite)][:limite]  # muestra repartida por años y boletines
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    cache = {}
    with open(SALIDA, "w", encoding="utf-8") as f:
        for n, r in enumerate(disp, 1):
            if r["id"] not in cache:
                cache[r["id"]] = texto(r)
            url, t = cache[r["id"]]
            frags = []
            for m in CLAVES.finditer(t):
                a, b = max(0, m.start() - 250), min(len(t), m.end() + 350)
                if frags and a <= frags[-1][1]:
                    frags[-1] = (frags[-1][0], b)
                else:
                    frags.append((a, b))
            frags = [t[a:b] for a, b in frags]
            lug = lugares(" ".join(frags), r["prov"], indice, municipios) if frags else []
            f.write(json.dumps({"zona": r["zona"], "titulo_zona": r["titulo_zona"], "boletin": r["boletin"],
                                "id": r["id"], "fecha": r["fecha"], "titulo": r["titulo"], "url": url,
                                "caracteres": len(t), "fragmentos": frags, "lugares": lug,
                                "inicio": t[:600]}, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{n}/{len(disp)} {r['fecha']} {r['titulo_zona']}: {len(t)} car., {len(frags)} fragm., "
                  f"{len({x['codmun'] for x in lug})} municipios", flush=True)


if __name__ == "__main__":
    main()
