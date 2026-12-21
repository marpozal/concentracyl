#!/usr/bin/env python3
"""Enlaces al BOE y al BOCyL de cada zona (data/boletines.json).

Empareja por el nombre de la zona que da el título de cada disposición,
«zona de X (Provincia)», con el título de la zona en el portal. Primero por
nombre exacto; si no hay, sin «II», «secano», etc. Es un emparejamiento por
nombre: probable, no comprobado.
"""
import csv, glob, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vincular import limpiar, norm  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PROV = {"avila": "05", "burgos": "09", "leon": "24", "palencia": "34", "salamanca": "37",
        "segovia": "40", "soria": "42", "valladolid": "47", "zamora": "49"}
ZONA = re.compile(r"zona (?:de concentracion parcelaria )?(?:de |del |denominada )?(.+?)\s*\((" + "|".join(PROV) + r")\)")


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def main():
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    exacto, limpio = {}, {}
    for z in d["zonas"]:
        p, t = z[c["prov"]], z[c["titulo"]]
        exacto.setdefault((p, norm(re.sub(r"\((?:" + "|".join(PROV) + r")\)", "", sin_tildes(t)))), []).append(z[c["id"]])
        limpio.setdefault((p, limpiar(t)), []).append(z[c["id"]])
    out, vistos, personas, dudosos = {}, set(), 0, 0
    for f in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "*.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            t = re.sub(r"\s+", " ", sin_tildes(r["titulo"]))
            # Las notificaciones a particulares nombran a personas: no se enlazan.
            if re.match(r"notificacion", t) or re.search(r"\b(a|de) (d|dna|don|dona)\. ", t):
                personas += 1
                continue
            for nombre, p in ZONA.findall(t):
                ids = exacto.get((PROV[p], norm(nombre)))
                if not ids:
                    ids = limpio.get((PROV[p], limpiar(nombre))) or []
                    if len(ids) > 1:  # «Zazuar - Regadío» podría ser Zazuar, Zazuar II o III: no se adivina
                        dudosos += 1
                        continue
                for zid in ids:
                    if (zid, r["id"]) in vistos:
                        continue
                    vistos.add((zid, r["id"]))
                    out.setdefault(zid, []).append([r["boletin"], r["fecha"], r["id"], r["titulo"], r["pdf"]])
    for v in out.values():
        v.sort(key=lambda x: x[1])
    json.dump({"nota": "Disposiciones del BOE (1960-1983) y del BOCyL (1983-2026) emparejadas por el nombre de la zona en su título. Sin comprobar.",
               "cols": ["boletin", "fecha", "id", "titulo", "pdf"], "zonas": out},
              open(os.path.join(RAIZ, "data", "boletines.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Zonas con enlaces: {len(out)} · enlaces: {sum(len(v) for v in out.values())} · "
          f"notificaciones a particulares omitidas: {personas} · nombres que encajan con varias zonas: {dudosos}")


if __name__ == "__main__":
    main()
