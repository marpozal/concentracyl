#!/usr/bin/env python3
"""Municipio de la zona en otras disposiciones del BOE y del BOCyL (issue 5).

Para las zonas que no tienen el municipio contrastado con un decreto: anuncios
de estudio técnico previo, impacto ambiental, bases, acuerdo, obras… Se busca
el nombre de la zona en el texto y, justo después, «término municipal de X»,
«Ayuntamiento de X» o «entidad local menor de X». Se aplican las mismas reglas
que a los decretos (linderos, homónimos, otra provincia).

Las notificaciones a particulares no se leen: nombran a personas.

Salida: fuentes/decretos/otras.jsonl (formato de decretos.jsonl, clase «otra»)
"""
import csv, glob, gzip, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decretos as D  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SALIDA = os.path.join(RAIZ, "fuentes", "decretos", "otras.jsonl")
TEXTOS = os.path.join(RAIZ, "fuentes", "decretos", "otras-textos.jsonl.gz")
CACHE_DECRETOS = os.path.join(RAIZ, "fuentes", "decretos", "decretos-textos.jsonl.gz")
# «…zona de X (Prov.), término municipal de Y» / «…en el Ayuntamiento de Y»
JUNTO = re.compile(r"(?i)^[^.;]{0,90}?\b(?:t\S{0,3}(?:rm|nn|rn)inos?\s+munic\S{2,8}|ayuntamientos?|municipios?|entidad(?:es)?\s+locale?s?\s+menor(?:es)?|anejos?)\s+(?:de[il1]?\s+)?")


PROVINCIAS = {"avila", "burgos", "leon", "palencia", "salamanca", "segovia", "soria", "valladolid", "zamora"}


def zonas_objetivo():
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    v = json.load(open(os.path.join(RAIZ, "data", "vinculos.json"), encoding="utf-8"))["zonas"]
    b = json.load(open(os.path.join(RAIZ, "data", "boletines.json"), encoding="utf-8"))["zonas"]
    out = {}
    for z in d["zonas"]:
        zid = z[c["id"]]
        # Lo contrastado por un decreto o un plano no se vuelve a buscar (lo que salió
        # de aquí mismo sí: así se puede repetir).
        if z[c["fase"]] < 1 or any(l["nivel"] == "plano" or (l["nivel"] == "oficial" and l.get("nota", "").startswith("perímetro"))
                                   for l in v.get(zid, [])):
            continue
        ids = [x[2] for x in b.get(zid, []) if x[2]]
        if ids:
            out[zid] = (z[c["titulo"]], z[c["prov"]], ids)
    return out


def main():
    municipios, indice = D.cargar_indice()
    nombres = {}
    for (p, k) in indice:
        nombres.setdefault(p, []).append(k)
    filas = {}
    for f in glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "*.csv")):
        if os.path.basename(f).startswith("gazeta"):
            continue
        for r in csv.DictReader(open(f, encoding="utf-8")):
            filas[r["id"]] = r
    cache, guardar = {}, {}
    for ruta in (CACHE_DECRETOS, TEXTOS):
        if os.path.exists(ruta):
            for l in gzip.open(ruta, "rt", encoding="utf-8"):
                x = json.loads(l)
                if len(x["texto"]) >= 300:
                    cache[x["id"]] = (x.get("url", ""), x["texto"])
                    if ruta == TEXTOS:
                        guardar[x["id"]] = cache[x["id"]]
    objetivo = zonas_objetivo()
    print(f"Zonas sin contrastar con disposiciones: {len(objetivo)}", flush=True)
    with open(SALIDA, "w", encoding="utf-8") as out:
        for n, (zid, (titulo, prov, ids)) in enumerate(sorted(objetivo.items()), 1):
            nombre = re.sub(r"\s*\(.*$", "", titulo)
            for i in ids:
                r = filas.get(i)
                if not r or re.match(r"(?i)notificaci", r["titulo"]) or re.search(r"(?i)\b(?:a|de) (?:d|dña|don|doña)\. ", r["titulo"]):
                    continue
                if i not in cache:
                    cache[i] = guardar[i] = D.texto(r)
                url, t = cache[i]
                lug, trozo = [], ""
                for m in re.finditer(re.escape(D.limpiar(nombre)[:12]) if len(D.limpiar(nombre)) >= 4 else r"$^", D.sin_tildes(t)):
                    # El nombre de la zona y, en la misma frase, su término municipal.
                    resto = t[m.start():m.start() + 400]
                    k = D.nombre_en(resto[:len(nombre) + 15], nombre)
                    if k is None:
                        continue
                    # El nombre citado entre los vecinos («Este: término de Valbuena…»).
                    antes = t[max(0, m.start() - 90):m.start()]
                    if re.search(r"(?:Norte|Sur|Este|Oeste|Saliente|Poniente)\s*[:–-]|(?i:\blinda|colindan)", antes):
                        continue
                    tras = resto[k + len(nombre):]
                    j = JUNTO.search(tras)
                    if not j:
                        continue
                    # Si entre el nombre y el término hay «Norte:», «linda»… son los vecinos.
                    if re.search(r"(?:Norte|Sur|Este|Oeste|Saliente|Poniente)\s*[:.,;-]|(?i:\blinda|l\S{0,2}mites|colindan)", tras[:j.end()]):
                        continue
                    trozo = tras[:j.end() + 160]
                    lim = D.LIMITES.search(trozo) or re.search(r"(?i)\bdelimitad|\bsi\S?\s*guiente\s+forma|(?-i:\bNorte\b)", trozo)
                    trozo = trozo[:lim.start()] if lim else trozo
                    lug = D.lugares(trozo[j.start():], nombre, prov, indice, municipios, nombres[prov])
                    # «…de Riofrío de Alsite, Zamora»: el nombre de la provincia no es un municipio de la zona.
                    lug = [x for x in lug if x.get("codmun") and not (D.norm(x["nombre"]) in PROVINCIAS and D.norm(x["nombre"]) not in D.norm(nombre))]
                    if lug:
                        break
                if not lug:
                    continue
                out.write(json.dumps({"zona": zid, "titulo_zona": titulo, "boletin": r["boletin"], "id": i, "fecha": r["fecha"],
                                      "titulo": r["titulo"], "url": url, "caracteres": len(t), "estado": "ok", "clase": "otra",
                                      "perimetro": trozo.strip(), "lugares": lug}, ensure_ascii=False) + "\n")
                out.flush()
                print(f"{n}/{len(objetivo)} {r['fecha']} {titulo}: {', '.join(x['nombre'] for x in lug)}", flush=True)
                break
    with gzip.open(TEXTOS, "wt", encoding="utf-8") as g:
        for i, (url, t) in guardar.items():
            g.write(json.dumps({"id": i, "url": url, "texto": t}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
