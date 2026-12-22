#!/usr/bin/env python3
"""Decretos de utilidad pública del BOE anterior a 1960 (issue 5, segunda parte).

scripts/gazeta.py encontró las citas en los PDF diarios del BOE (1953-1959), que
el robots.txt permite descargar. Aquí se lee la página del decreto y la de al
lado, y se sacan los lugares del perímetro con las mismas reglas que
scripts/decretos.py (linderos, homónimos, decreto vecino).

Salida: fuentes/decretos/gazeta-decretos.jsonl (mismo formato que decretos.jsonl)
        fuentes/decretos/gazeta-textos.jsonl.gz (texto de las páginas, para revisar)
"""
import csv, glob, gzip, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decretos as D  # noqa: E402
from enlazar_boletines import clave, PROV as PROVS, sin_tildes  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SALIDA = os.path.join(RAIZ, "fuentes", "decretos", "gazeta-decretos.jsonl")
TEXTOS = SALIDA.replace(".jsonl", "").replace("gazeta-decretos", "gazeta-textos") + ".jsonl.gz"


def emparejar():
    """Cita de utilidad pública → zona del portal (mismo criterio que los enlaces)."""
    import difflib
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    idx = {}
    for z in d["zonas"]:
        k = clave(z[c["titulo"]])
        if len(k) >= 5:
            idx.setdefault(z[c["prov"]], []).append((k, z))
    out = []
    for f in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "gazeta-*.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if "utilidad publica" not in r["contexto"]:
                continue
            prov = PROVS.get(sin_tildes(r["provincia"]).strip())
            zonas = idx.get(prov, [])
            n = re.sub(r"[\u00ad\-]\s+", "", r["zona"])
            n = re.sub(r".*\b(?:termino municipal de|parcelaria de|zona de|regable (?:de|por|del))\s+", "", n)
            k = clave(n)
            mejor = None
            for zk, z in zonas:
                if zk in k and (not mejor or len(zk) > len(mejor[0])):
                    mejor = (zk, z)
            if not mejor and len(k) >= 4 and zonas:
                s, zk, z = max(((difflib.SequenceMatcher(None, k, zk).ratio(), zk, z) for zk, z in zonas), key=lambda x: x[0])
                if s >= 0.85:
                    mejor = (zk, z)
            if mejor:
                z = mejor[1]
                out.append({**r, "zid": z[c["id"]], "titulo_zona": z[c["titulo"]], "prov": prov})
    return out


def main():
    import gazeta as G
    municipios, indice = D.cargar_indice()
    nombres = {}
    for (p, k) in indice:
        nombres.setdefault(p, []).append(k)
    cache = {}
    if os.path.exists(TEXTOS):
        for l in gzip.open(TEXTOS, "rt", encoding="utf-8"):
            x = json.loads(l)
            cache[x["pdf"]] = x["paginas"]
    citas = emparejar()
    print(f"Citas de utilidad pública emparejadas: {len(citas)} ({len({x['zid'] for x in citas})} zonas)", flush=True)
    vistos = set()
    with open(SALIDA, "w", encoding="utf-8") as f:
        for n, r in enumerate(citas, 1):
            if (r["zid"], r["pdf"]) in vistos:
                continue
            vistos.add((r["zid"], r["pdf"]))
            if r["pdf"] not in cache:
                raw = G.leer(r["pdf"])
                cache[r["pdf"]] = G.paginas(raw) if raw else []
            pags = cache[r["pdf"]]
            p = int(r["pagina"]) - 1
            t = re.sub(r"\s+", " ", " ".join(pags[max(0, p):p + 2])).strip()
            nombre = re.sub(r"\s*\(.*$", "", r["titulo_zona"])
            seg, estado = D.segmento(t, nombre)
            if estado != "ok" and p > 0:  # el decreto puede empezar en la página anterior
                t2 = re.sub(r"\s+", " ", " ".join(pags[p - 1:p + 2])).strip()
                seg2, e2 = D.segmento(t2, nombre)
                if e2 == "ok":
                    seg, estado = seg2, e2
            per = D.perimetro(seg) if estado == "ok" else ""
            lug = D.lugares(per, nombre, r["prov"], indice, municipios, nombres[r["prov"]]) if per else []
            if estado == "ok" and lug and not D.de_la_zona(lug, nombre) and not any(x["codmun"] for x in lug):
                estado, lug = "otra zona", []
            f.write(json.dumps({"zona": r["zid"], "titulo_zona": r["titulo_zona"], "boletin": "BOE", "id": "",
                                "fecha": r["fecha"], "titulo": f"BOE del {r['fecha']}, página {r['pagina']} del PDF",
                                "url": f"{r['pdf']}#page={r['pagina']}", "caracteres": len(t), "estado": estado,
                                "perimetro": per, "lugares": lug}, ensure_ascii=False) + "\n")
            print(f"{n}/{len(citas)} {r['fecha']} {r['titulo_zona']}: {estado}, {', '.join(x['nombre'] for x in lug) or '-'}", flush=True)
    with gzip.open(TEXTOS, "wt", encoding="utf-8") as g:
        for pdf, pags in cache.items():
            g.write(json.dumps({"pdf": pdf, "paginas": pags}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
