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
import difflib
import gzip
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


ZONA_TXT = re.compile(r"concentraci\S{0,4}n\s+parcelari\S{0,3}\s+de\s+(?:la\s+)?zona\s+(?:de\s+|del\s+)?(.{2,90}?)\s*[\(\{\[]", re.I | re.S)
LIMITES = re.compile(r"cuyos\s+l\S{0,2}mites|l\S{0,2}mites\s+(?:son|ser\S{0,2}n|siguientes)|siguientes\s+l\S{0,2}mites|\bNorte\s*[,.:;]", re.I)
TRAS = re.compile(r"(t\S{0,2}rminos?\s+municipal(?:es)?|entidad(?:es)?\s+locales?\s+menor(?:es)?|anejos?|pueblos?|localidad(?:es)?)\s+(?:de\s+|del\s+)(.{3,160}?)(?=[.;:(]|\s+(?:cuy|con\s+exc|excep|excluy|perten|y\s+la\s+parte|dicho|en\s+la\s+provincia)|$)", re.I | re.S)


def parecido(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def segmento(t, nombre):
    """Trozo del texto que trata de esta zona: desde «concentración parcelaria de la
    zona de NOMBRE (» hasta la siguiente zona distinta. El PDF del BOE trae varios decretos."""
    n = norm(nombre)
    marcas = [(m.start(), parecido(norm(m.group(1)), n)) for m in ZONA_TXT.finditer(t)]
    if not marcas:
        # Sin el nombre de la zona en el texto no se sabe de qué decreto es cada perímetro.
        return "", "sin marca"
    buenas = [k for k, (_, r) in enumerate(marcas) if r >= 0.8]
    if not buenas:
        return "", "otra zona"
    # La marca buena que va seguida de «perímetro» es el articulado, no el título.
    for k in buenas:
        a = marcas[k][0]
        fin = next((marcas[x][0] for x in range(k + 1, len(marcas)) if marcas[x][1] < 0.8), len(t))
        seg = t[a:min(fin, a + 5000)]
        if re.search(r"per\S{0,2}metro", seg[:1500], re.I):
            return seg, "ok"
    a = marcas[buenas[-1]][0]
    return t[a:a + 3000], "sin perímetro"


def perimetro(seg):
    """La frase del perímetro, sin la descripción de los límites (que nombra a los vecinos)."""
    m = re.search(r"per\S{0,2}metro", seg, re.I)
    if not m:
        return ""
    p = seg[m.start():m.start() + 1500]
    lim = LIMITES.search(p)
    return p[:lim.start()] if lim else p


def lugares(per, nombre_zona, prov, indice, municipios, nombres_prov):
    """Lugares del Nomenclátor citados en la frase del perímetro. Tolera errores de OCR."""
    cands = []
    for m in TRAS.finditer(per):
        # «…perteneciente al término municipal de X»: X es el municipio de un pueblo ya citado, no la zona entera.
        if re.search(r"(?i)pertenecientes?\s+al?\s*(?:l\s+)?$", per[max(0, m.start() - 25):m.start()]):
            continue
        for x in re.split(r",|\s+y\s+|\s+e\s+", m.group(2)):
            x = re.sub(r"\s+", " ", x).strip(" -")
            x = re.sub(r"(?i)^.*\b(?:menor(?:es)?|anejos?|municipal(?:es)?|pueblos?|localidad(?:es)?)\s+del?\s+", "", x)
            if re.match(r"(?i)(?:la|el)\s+(?:totalidad|parte)\b", x):
                continue
            if re.fullmatch(r"(?i)(el\s+)?(mismo\s+nombre|misma\s+denominaci\S+n)", x) or re.search(r"(?i)mismo\s+nombre", x):
                x = nombre_zona
            if x:
                cands.append((x, not re.match(r"(?i)t", m.group(1))))  # True: pueblo (entidad, anejo…)
    if re.search(r"(?i)mismo\s+nombre", per) and nombre_zona not in [c[0] for c in cands]:
        cands.append((nombre_zona, False))
    out, vistos = [], set()
    for x, pueblo in cands:
        n = norm(x)
        filas, metodo = indice.get((prov, n)), "exacto"
        if not filas:
            # OCR: «Palencla», «Villameı'lel»… se busca el nombre más parecido de la provincia.
            cerca = difflib.get_close_matches(n, nombres_prov, n=1, cutoff=0.86)
            if not cerca:
                continue
            filas, metodo = indice[(prov, cerca[0])], "aproximado"
        # «término municipal de X» → el municipio; «entidad local menor / anejo de X» → el pueblo.
        orden = {"Entidad local menor": 0, "Entidad singular": 1, "Entidad colectiva": 2, "Otras entidades": 3, "Municipio": 4}
        if pueblo:
            elegidas = sorted([r for r in filas if r["tipo"] != "Municipio"], key=lambda r: orden.get(r["tipo"], 9))[:1] or filas[:1]
        else:
            elegidas = [r for r in filas if r["tipo"] == "Municipio"] or sorted(filas, key=lambda r: orden.get(r["tipo"], 9))[:1]
        for r in elegidas:
            clave = (r["codmun"], "" if r["tipo"] == "Municipio" else r["codine"])
            if clave in vistos:
                continue
            vistos.add(clave)
            out.append({"nombre": r["nombre"], "tipo": r["tipo"], "codmun": r["codmun"],
                        "municipio": municipios.get(r["codmun"], ""), "entidad": clave[1],
                        "texto": x[:80], "metodo": metodo})
    return out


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
    nombres = {}
    for (p, clave) in indice:
        nombres.setdefault(p, []).append(clave)
    # Texto completo, comprimido, para poder revisar la extracción sin volver a descargar.
    with open(SALIDA, "w", encoding="utf-8") as f, gzip.open(SALIDA.replace(".jsonl", "-textos.jsonl.gz"), "wt", encoding="utf-8") as textos:
        for n, r in enumerate(disp, 1):
            if r["id"] not in cache:
                cache[r["id"]] = texto(r)
            url, t = cache[r["id"]]
            nombre = re.sub(r"\s*\(.*$", "", ZONA.search(re.sub(r"\s+", " ", sin_tildes(r["titulo"]))).group(1)) if ZONA.search(re.sub(r"\s+", " ", sin_tildes(r["titulo"]))) else r["titulo_zona"]
            seg, estado = segmento(t, nombre)
            per = perimetro(seg)
            lug = lugares(per, nombre, r["prov"], indice, municipios, nombres[r["prov"]]) if per else []
            f.write(json.dumps({"zona": r["zona"], "titulo_zona": r["titulo_zona"], "boletin": r["boletin"],
                                "id": r["id"], "fecha": r["fecha"], "titulo": r["titulo"], "url": url,
                                "caracteres": len(t), "estado": estado, "perimetro": per, "lugares": lug},
                               ensure_ascii=False) + "\n")
            textos.write(json.dumps({"id": r["id"], "texto": t}, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{n}/{len(disp)} {r['fecha']} {r['titulo_zona']}: {len(t)} car., {estado}, "
                  f"{', '.join(x['nombre'] for x in lug) or '-'}", flush=True)


if __name__ == "__main__":
    main()
