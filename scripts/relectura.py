"""Segunda lectura de los decretos del BOE en que no se halló la frase del perímetro.

El OCR del BOE de 1960-1983 estropea la palabra «perímetro» («oeı1metro»,
«pcrimctro»…) y decretos.py no la encuentra. Aquí, para las zonas con utilidad
pública que siguen sin contrastar, se busca en el trozo del decreto de la zona
el «Artículo segundo» o una forma estropeada de «perímetro» seguida, poco
después, de «término municipal de…», y se lee de ahí con las mismas reglas.

Solo usa los textos ya guardados (fuentes/decretos/*-textos.jsonl.gz): no
descarga nada.

  python3 scripts/relectura.py
"""
import gzip, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decretos as D  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CARPETA = os.path.join(RAIZ, "fuentes", "decretos")
SALIDA = os.path.join(CARPETA, "relectura.jsonl")
ENTRADAS = ["decretos.jsonl"]  # el BOE anterior a 1960 guarda las páginas, no el texto
TEXTOS = ["decretos-textos.jsonl.gz"]

# «perímetro» con el OCR estropeado, o el artículo que lo fija.
PER_OCR = re.compile(r"(?i)\b[pPoO0][eéoc3]\S{0,3}[mnrı]\S{0,3}(?:etr|etc|elr|ctr)\S?\b|\bart\S{0,4}\s*(?:2|segun\S{0,3}|seg\S{2,5}do)\b")
CERCA = 260  # «término municipal de» tiene que venir a menos de esto


def objetivo():
    """Zonas con utilidad pública (fase ≥ 3) sin ningún decreto leído con su perímetro.
    No depende de data/vinculos.json, para que se pueda repetir."""
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    leidas = set()
    for f in ENTRADAS + ["gazeta-decretos.jsonl"]:
        for l in open(os.path.join(CARPETA, f), encoding="utf-8"):
            x = json.loads(l)
            if x["estado"] == "ok" and x["lugares"]:
                leidas.add(x["zona"])
    return {z[c["id"]] for z in d["zonas"] if z[c["fase"]] >= 3 and z[c["id"]] not in leidas}


def main():
    municipios, indice = D.cargar_indice()
    nombres = {}
    for (p, k) in indice:
        nombres.setdefault(p, []).append(k)
    textos = {}
    for f in TEXTOS:
        ruta = os.path.join(CARPETA, f)
        if os.path.exists(ruta):
            for l in gzip.open(ruta, "rt", encoding="utf-8"):
                x = json.loads(l)
                textos[x.get("id") or x.get("url")] = x["texto"]
    obj = objetivo()
    vistos, hallados = 0, 0
    with open(SALIDA, "w", encoding="utf-8") as out:
        for f in ENTRADAS:
            for l in open(os.path.join(CARPETA, f), encoding="utf-8"):
                d = json.loads(l)
                if d["zona"] not in obj or d["estado"] != "sin perímetro" or d.get("clase"):
                    continue
                t = textos.get(d["id"] or d["url"], "")
                nombre = re.sub(r"\s*\(.*$", "", d["titulo_zona"])
                seg, _ = D.segmento(t, nombre)
                if not seg:
                    continue
                vistos += 1
                per, lug = "", []
                for m in PER_OCR.finditer(seg):
                    trozo = seg[m.start():m.start() + 1500]
                    trozo = re.sub(r"\xad\s*|(?<=[a-zñ])-\s+(?=[a-zñ])", "", trozo)
                    # «exeepto», «excepclôn»: que vincular.py lo vea como exclusión.
                    trozo = re.sub(r"(?i)\bex[ce]{1,2}p(?=t|c)", "excep", trozo)
                    k = D.CLAVE.search(trozo[:CERCA])
                    mismo = re.search(r"(?i)(?:mismo|dicho)\s+nombre|misma\s+denominaci", trozo[:CERCA]) or D.MISMO_OCR.search(trozo[:CERCA])
                    if not (k or mismo):
                        continue
                    lim = D.LIMITES.search(trozo)
                    per = trozo[:lim.start()] if lim else trozo[:600]
                    prov = _prov(d)
                    lug = D.lugares(per, nombre, prov, indice, municipios, nombres[prov])
                    if lug:
                        break
                if not lug:
                    continue
                hallados += 1
                r = dict(d, estado="ok", perimetro=per.strip(), lugares=lug, lectura="segunda")
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"{d['fecha']} {d['titulo_zona']}: {', '.join(x['nombre'] + ('' if x['codmun'] else ' (?)') for x in lug)}  «{per[:140].strip()}»", flush=True)
    print(f"Decretos releídos: {vistos}; con lugares: {hallados}")


_PROV = None


def _prov(d):
    """Provincia de la zona, de data/zonas.json."""
    global _PROV
    if _PROV is None:
        z = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
        c = {k: i for i, k in enumerate(z["cols"])}
        _PROV = {x[c["id"]]: x[c["prov"]] for x in z["zonas"]}
    return _PROV[d["zona"]]


if __name__ == "__main__":
    main()
