#!/usr/bin/env python3
"""Enlaces al BOE y al BOCyL de cada zona (data/boletines.json).

Empareja por el nombre de la zona que da el título de cada disposición,
«zona de X (Provincia)», con el título de la zona en el portal. Primero por
nombre exacto; si no hay, sin «II», «secano», etc.; y si tampoco, sin el artículo
(«ANTIGUA,LA» es «La Antigua»). Las zonas de varios pueblos, que el portal suele
abreviar («Báscones-Revilla-Collazos-Olea»), y los títulos con otra redacción se
emparejan pueblo a pueblo, si las fechas son de la misma época. Es un
emparejamiento por nombre: probable, no comprobado.
"""
import csv, difflib, glob, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vincular import limpiar, norm  # noqa: E402
from anonimizar import quitar_nombres  # noqa: E402  (ningún nombre de persona en la web)

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PROV = {"avila": "05", "burgos": "09", "leon": "24", "palencia": "34", "salamanca": "37",
        "segovia": "40", "soria": "42", "valladolid": "47", "zamora": "49"}
ZONA = re.compile(r"zona (?:de concentracion parcelaria )?(?:de |del |denominada )?(.+?)\s*\((?:[^()]*[,\-] ?)?(" + "|".join(PROV) + r")\)")
# Títulos que no dicen «zona»: «concentración parcelaria de Villardeciervos (Zamora)»
SIN_ZONA = re.compile(r"concentracion parcelaria del? (?!(?:la |las )?zonas? )([^,;:()]{2,70}?)\s*\((" + "|".join(PROV) + r")\)")

# Emparejamiento pueblo a pueblo: dónde empieza y dónde puede acabar la lista de nombres en el título
INICIO = re.compile(r"\b(?:zonas?|parcelaria|modernizacion del regadio),? (?:de concentracion parcelaria )?(?:(?:de|del|denominada) |(?=regable ))[«\"]?")
FIN = re.compile(r"\s*\(|[«»\"]|\. |,? (?:promovid|en (?:el|los) termino|en la provincia|en (?:" + "|".join(PROV) + r")\b|expte|sometid|anejo de|en la localidad|perteneciente al)|\.?$")
VACIAS = {"de", "del", "la", "el", "los", "las", "zona", "su", "sus", "con", "anejo", "anejos", "agregado", "agregados", "barrio"}
TIPOS = {"regable", "regadio", "secano", "monte"}  # «X (Secano)» no es «X»
# Actos sobre alguien concreto: por este camino tampoco se enlazan
PARTICULAR = re.compile(r"notificaci|\brecursos?\b|adjudica|licencia|suelo rustico")


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


NPROV = {"05": "Ávila", "09": "Burgos", "24": "León", "34": "Palencia", "37": "Salamanca",
         "40": "Segovia", "42": "Soria", "47": "Valladolid", "49": "Zamora"}


def clave(s):
    s = limpiar(re.sub(r"\(.*?\)", "", s))
    s = re.sub(r"^(?:la|el|los|las)\s+|\s+(?:la|el|los|las)$", "", s)
    return re.sub(r"[^a-z]", "", s)


def numeros(s):
    """Números de fase, sector o demarcación: sin artículo solo se empareja si coinciden
    («Páramo Bajo Sector II» no es «Páramo Bajo Demarcación 6»)."""
    romanos = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}
    return sorted(romanos.get(x) or int(x) for x in re.findall(r"\b(?:[iv]+|\d{1,2})\b", sin_tildes(s)) if x in romanos or x.isdigit())


def pueblos(s):
    """«Asturianos, Entrepeñas y Cerezal» → ([{asturianos}, {entrepeñas}, {cerezal}], tipos).
    Cada pueblo, como lista de palabras sin artículos ni números."""
    s = re.sub(r"\W*(?:de )?iniciativa privada\W*", " ", sin_tildes(s))
    s = re.sub(r"\((?:" + "|".join(PROV) + r")\)", " ", s)
    tipos = {w for w in re.findall(r"[a-z]+", s) if w in TIPOS}
    out = []
    for x in re.split(r"[,;/()\-–]|\b[ye]\b|\b(?:con|y) sus? (?:anejo|agregado)s?\b", s):
        w = [p for p in re.findall(r"[a-z]+", x) if p not in VACIAS and p not in TIPOS and not re.fullmatch(r"[iv]+", p)]
        if w:
            out.append(w)
    return out, tipos


def mismos_pueblos(a, b):
    """Los mismos pueblos, en cualquier orden. Uno puede estar abreviado («Báscones» es
    «Báscones de Ojeda») si hay varios, pero la primera palabra tiene que ser la misma."""
    if len(a) != len(b):
        return False
    if len(a) == 1:  # un solo nombre no se puede abreviar: «San Martín» no es «San Martín del Castañar»
        return set(a[0]) == set(b[0])
    libres = list(b)
    for x in sorted(a, key=len, reverse=True):
        iguales = [y for y in libres if x[0] == y[0] and (set(x) <= set(y) or set(y) <= set(x))]
        if not iguales:
            return False
        libres.remove(max(iguales, key=lambda y: len(set(x) & set(y))))
    return True


def otra_epoca(fecha, zona):
    """True si la disposición es de otra concentración de los mismos pueblos: más de 10 años
    posterior a la última fecha de la zona, o más de 35 anterior."""
    return bool(zona) and not -35 <= int(fecha[:4]) - int(zona[:4]) <= 10


def por_pueblos(t, fecha, zonas):
    """Zonas con los mismos pueblos que nombra el título t (sin tildes), diga o no «zona de»:
    «zona regable del Bajo Carrión», «iniciativa privada de Mahide». zonas: provincia →
    [(id, pueblos, tipos, números, fecha)]. Devuelve los id: más de uno es que hay duda."""
    if "concentracion parcelaria" not in t or PARTICULAR.search(t):
        return []
    provs = set(re.findall(r"\((?:[^()]*[,\-] ?)?(" + "|".join(PROV) + r")\)", t)) or set(re.findall(r"\b(" + "|".join(PROV) + r")\b", t))
    if len(provs) != 1:
        return []
    cerca = zonas.get(PROV[provs.pop()], [])
    for m in INICIO.finditer(t):
        for f in FIN.finditer(t, m.end()):
            nombre = t[m.end():f.start()]
            ps, tipos = pueblos(nombre)
            ids = [i for i, zp, zt, zn, zf in cerca if zt == tipos and zn == numeros(nombre) and mismos_pueblos(zp, ps) and not otra_epoca(fecha, zf)]
            if ids:
                return ids
    return []


def citas_gazeta(d, c):
    """BOE anterior a septiembre de 1960 (scripts/gazeta.py): páginas de los
    diarios en PDF con texto OCR. La zona citada se empareja con el nombre de la
    zona del portal: dentro de la cita (el más largo) o muy parecido (≥ 0,85).
    Del OCR no se publica nada: solo la fecha, la página, el PDF y la zona."""
    idx = {}
    for z in d["zonas"]:
        k = clave(z[c["titulo"]])
        if len(k) >= 5:
            idx.setdefault(z[c["prov"]], []).append((k, z))
    out, vistos = {}, set()
    for f in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "gazeta-*.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            zonas = idx.get(PROV.get(sin_tildes(r["provincia"]).strip()), [])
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
            if not mejor:
                continue
            z = mejor[1]
            if (z[c["id"]], r["pdf"]) in vistos:
                continue
            vistos.add((z[c["id"]], r["pdf"]))
            dup = "utilidad publica" in r["contexto"]
            titulo = (f"BOE del {r['fecha'][8:]}/{r['fecha'][5:7]}/{r['fecha'][:4]}, página {r['pagina']} del PDF: "
                      f"{'declaración de utilidad pública u otra disposición' if dup else 'disposición'} sobre la zona de "
                      f"{z[c['titulo']]} ({NPROV[z[c['prov']]]}). Texto escaneado (OCR), sin comprobar.")
            out.setdefault(z[c["id"]], []).append(["BOE", r["fecha"], "", titulo, r["pdf"]])
    print(f"BOE anterior a 1960: {sum(len(v) for v in out.values())} citas en {len(out)} zonas")
    return out


def main():
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    exacto, limpio, sin_articulo, nums, nombres, zonas_pueblos = {}, {}, {}, {}, {}, {}
    for z in d["zonas"]:
        p, t = z[c["prov"]], z[c["titulo"]]
        exacto.setdefault((p, norm(re.sub(r"\((?:" + "|".join(PROV) + r")\)", "", sin_tildes(t)))), []).append(z[c["id"]])
        limpio.setdefault((p, limpiar(t)), []).append(z[c["id"]])
        nums[z[c["id"]]] = numeros(t)
        nombres[z[c["id"]]] = clave(t)
        ps, tipos = pueblos(t)
        if ps:
            zonas_pueblos.setdefault(p, []).append((z[c["id"]], ps, tipos, numeros(t), z[c["fecha"]]))
        sin_articulo.setdefault((p, clave(t), str(numeros(t))), []).append(z[c["id"]])
    out, vistos, personas, dudosos = {}, set(), 0, 0
    gazeta = citas_gazeta(d, c)
    for zid, v in gazeta.items():
        out.setdefault(zid, []).extend(v)
    for f in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "*.csv"))):
        if os.path.basename(f).startswith("gazeta-"):
            continue
        for r in csv.DictReader(open(f, encoding="utf-8")):
            t = re.sub(r"\s+", " ", sin_tildes(r["titulo"]))
            # Lo que nombra a personas (notificaciones, recursos, revisiones, adjudicaciones)
            # no se enlaza: no da información general de la zona (Alberto, 23-12-2026).
            if (re.match(r"notificacion", t) or re.search(r"\b(a|de) (d|dna|don|dona)\. ", t)
                    or "[persona]" in r["titulo"] or quitar_nombres(r["titulo"]) != r["titulo"]):
                personas += 1
                continue
            hallados = ZONA.findall(t)
            estricto = not hallados  # sin la palabra «zona» solo vale si el nombre y el número son los mismos
            if estricto and "licencia" not in t:
                hallados = SIN_ZONA.findall(t)
            enlazada = False
            for nombre, p in hallados:
                ids = exacto.get((PROV[p], norm(nombre)))
                if not ids:
                    ids = limpio.get((PROV[p], limpiar(nombre))) or sin_articulo.get((PROV[p], clave(nombre), str(numeros(nombre)))) or []
                    n = numeros(nombre)
                    ids = [i for i in ids if not (n and nums[i] and n != nums[i])]
                    if len(ids) > 1:  # «Zazuar - Regadío» podría ser Zazuar, Zazuar II o III: no se adivina
                        dudosos += 1
                        continue
                if estricto:
                    ids = [i for i in ids if numeros(nombre) == nums[i] and clave(nombre) == nombres[i]]
                for zid in ids:
                    enlazada = True
                    if (zid, r["id"]) in vistos:
                        continue
                    vistos.add((zid, r["id"]))
                    out.setdefault(zid, []).append([r["boletin"], r["fecha"], r["id"], r["titulo"], r["pdf"]])
            if enlazada:
                continue
            ids = por_pueblos(t, r["fecha"], zonas_pueblos)
            if len(ids) == 1:
                if (ids[0], r["id"]) not in vistos:
                    vistos.add((ids[0], r["id"]))
                    out.setdefault(ids[0], []).append([r["boletin"], r["fecha"], r["id"], r["titulo"], r["pdf"]])
            else:
                dudosos += len(ids) > 1
    for v in out.values():
        v.sort(key=lambda x: x[1])
    json.dump({"nota": "Disposiciones del BOE (1953-1988) y del BOCyL (1983-2026) emparejadas por el nombre de la zona en su título. Sin comprobar.",
               "cols": ["boletin", "fecha", "id", "titulo", "pdf"], "zonas": out},
              open(os.path.join(RAIZ, "data", "boletines.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Zonas con enlaces: {len(out)} · enlaces: {sum(len(v) for v in out.values())} · "
          f"notificaciones a particulares omitidas: {personas} · nombres que encajan con varias zonas: {dudosos}")


if __name__ == "__main__":
    main()
