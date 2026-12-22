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
from boletines import BOE_API, items_boe, leer, permitido  # noqa: E402  (mismas pausas, reintentos y robots.txt)
from vincular import cargar_indice, km, limpiar, norm  # noqa: E402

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
        if os.path.basename(f).startswith("gazeta"):
            continue  # el BOE anterior a 1960 trae otro formato: se trata aparte
        for r in csv.DictReader(open(f, encoding="utf-8")):
            t = re.sub(r"\s+", " ", sin_tildes(r["titulo"]))
            if not re.search(r"utilidad publica", t):
                continue
            for nombre, p in ZONA.findall(t):
                zs = idx.get((PROV[p], limpiar(nombre)), []) or idx.get((PROV[p], norm(nombre)), [])
                modo = ""
                if not zs:
                    # El decreto y el portal llaman distinto a la zona: «Barrientos de la Vega»
                    # / «Barrientos», «Zuñeda de Bureba» / «Zuñeda». Vale si el nombre del
                    # portal es el comienzo del del decreto, o al revés, y solo encaja una zona.
                    zs, modo = prefijo(PROV[p], limpiar(nombre), idx), "prefijo"
                for zid, tit in zs:
                    out.append({**r, "zona": zid, "titulo_zona": tit, "prov": PROV[p], "emparejado": modo})
    return out


def prefijo(prov, n, idx):
    if len(n) < 5:
        return []
    cand = {}
    for (p, k), zs in idx.items():
        if p != prov or len(k) < 5 or k == n:
            continue
        if n.startswith(k + " de") or k.startswith(n + " de"):
            for z in zs:
                cand[z[0]] = z
    # Varias zonas posibles («Fuentes de…» y «Fuentes de… II»): solo si comparten nombre base.
    if len({limpiar(t) for _, t in cand.values()}) != 1:
        return []
    return list(cand.values())


def texto(r):
    """Texto de la disposición: la versión HTML del boletín, sin etiquetas."""
    url = r["html"] or r["pdf"]
    # Algunas páginas del BOE están retiradas por el robots.txt (datos personales): se respetan.
    if url and not permitido(url):
        return url, "robots.txt no permite leerla"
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
        tp = pdf_texto(r["pdf"])
        if tp:
            t, url = tp, r["pdf"]
    return url, t


ZONA_TXT = re.compile(r"concentraci\S{0,4}n\s+parcelari\S{0,3}\s+de\s+(?:la\s+)?zona\s+(?:de\s+|del\s+)?(.{2,90}?)\s*[\(\{\[]", re.I | re.S)
LIMITES = re.compile(r"siguientes?\s+(?:forma|manera)|\blimit(?:a|an|ando|ado|ada)\b|\blinda|cuyos\s+l\S{0,2}mites|l\S{0,2}mites\s+(?:son|ser\S{0,2}n|siguientes)|siguientes\s+l\S{0,2}mites|\bNorte\s*[,.:;]|\bNorte\s+y\s|\S?iguiente\s+forma|\bdeli\S{1,3}it\S{0,2}d\S{1,2}\s+(?:al\s|por\s+la\s+zona)", re.I)
CLAVE = re.compile(r"(t\S{0,3}(?:rm|nn|rn|m)\S?n[oQ0e]s?(?:\s+\S{0,2}(?:mun|unic|unie|cipa)\S{0,8})?|municipios?|entidad(?:es)?\s+(?:local(?:es)?\s+)?menor(?:es)?|entidad(?:es)?\s+local(?:es)?|anejos?|pueblos?|localidad(?:es)?|parte\s+del)\s+(?:de[il1]?\s+)?", re.I)
ALTO = re.compile(r"(?i)\b\d+\b|\bde[il1]?\s+t\S{0,3}(?:rm|nn|rn)ino|\b(?:parte\b|pol\S{0,2}gono|todos?\b|todas?\b|ubicad|situad|excep|exclu|con\b|que\b|cuy|perten|seg\S{0,2}n\b|delimit|limit|comprend|provincia|zona\b|finca|(?-i:monte)\b|margen|\b(?-i:r[ií]o)\b|sector|\bdel?\s+(?:ayuntamiento|municipio)|al\s+(?:norte|sur|este|oeste)|en\s+su\b|siguiente|m\S{0,2}s\b|juntamente|junto\b|y\s+por\b|y\s+la\s+parte)")
NOMBRE_ZONA = re.compile(r"(?i)^(?:de\S?\s+)?(?:el\s+|la\s+)?(?:mismo\s+nombre|dicho\s+nombre|misma\s+denominaci\S+n)")


# La frase que fija el perímetro, no «…perímetro de la misma y aportaciones…»
# (preámbulo) ni «Dicho perímetro quedará modificado…» (aunque el OCR los estropee).
PER = re.compile(r"per\S{0,2}metro(?!.{0,25}?(?:m\S{0,2}s\S{0,2}ma|ml\S{0,2}ma|m1sma|mlB|(?-i:ınl)|aport|q\S{0,4}d[aá]r|q\S{0,3}e\S?d\S?r|q\S{0,4}d\S?\s?[aá]\s?(?:en|definit)|suscept))", re.I | re.S)


def pdf_texto(url):
    raw = leer(url) if url and permitido(url) else None
    if not raw:
        return ""
    try:
        from pypdf import PdfReader
        return re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)).strip()
    except Exception as e:  # PDF dañado
        print(f"PDF ilegible {url}: {e}", flush=True)
        return ""


PAGINAS = re.compile(r"/A(\d{5})-(\d{5})\.pdf$")


def vecinos(r):
    """El BOE de 1960-1983 parte el PDF por páginas: a veces el decreto empieza o
    sigue en la página de al lado, que es el PDF de otra disposición del mismo
    día. Se buscan en el sumario del día las que tocan a estas páginas."""
    m = PAGINAS.search(r["pdf"] or "")
    if not m:
        return "", ""
    ini, fin = int(m.group(1)), int(m.group(2))
    import datetime as dt
    raw = leer(BOE_API.format(dt.date.fromisoformat(r["fecha"])), aceptar="application/json")
    if not raw:
        return "", ""
    antes, despues = set(), set()
    for _, i in items_boe(json.loads(raw)):
        u = i.get("url_pdf")
        u = u.get("texto", "") if isinstance(u, dict) else (u or "")
        n = PAGINAS.search(u)
        if not n or u == r["pdf"]:
            continue
        a, b = int(n.group(1)), int(n.group(2))
        if a <= ini - 1 <= b or b == ini:
            antes.add(u)
        if a <= fin + 1 <= b or a == fin:
            despues.add(u)
    return (" ".join(pdf_texto(u) for u in sorted(antes)), " ".join(pdf_texto(u) for u in sorted(despues)))


def parecido(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


_SIN_TILDE = str.maketrans("áéíóúÁÉÍÓÚ", "aeiouAEIOU")
# «zona de NOMBRE (Provincia)»: sin exigir «concentración parcelaria» delante,
# porque el OCR la estropea a menudo («parcelaría», «concentraci6n»).
MARCA = re.compile(r"zona\s+del?\s+((?:(?!per\S{0,2}metro|estar\S|ser\S\b|formad|t\S{0,3}rmino).){2,70}?)\s*[\(\{\[!]", re.I | re.S)


def segmento_estricto(t, nombre):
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
    for alcance in (1500, 5000):
        for k in buenas:
            a = marcas[k][0]
            fin = next((marcas[x][0] for x in range(k + 1, len(marcas)) if marcas[x][1] < 0.8), len(t))
            seg = t[a:min(fin, a + 5000)]
            if re.search(PER, seg[:alcance]):
                return seg, "ok"
    a = marcas[buenas[-1]][0]
    return t[a:a + 3000], "sin perímetro"


def segmento_tolerante(t, nombre):
    """Primero la búsqueda estricta («concentración parcelaria de la zona de
    NOMBRE (»); si falla, una más tolerante con el OCR: «zona de NOMBRE (» sin
    lo de delante y con el nombre parecido; manda la marca más parecida."""
    seg, estado = segmento_estricto(t, nombre)
    if estado == "ok":
        return seg, estado
    n = norm(nombre)
    tt = t.translate(_SIN_TILDE)
    marcas = [(m.start(), parecido(norm(re.sub(r"\xad\s*|-\s+", "", m.group(1))), n)) for m in MARCA.finditer(tt)]
    if not marcas:
        return "", "sin marca"
    mejor = max(r for _, r in marcas)
    if mejor < 0.8:
        return "", "otra zona"
    umbral = max(0.8, mejor - 0.1)
    buenas = [k for k, (_, r) in enumerate(marcas) if r >= umbral]
    # La marca buena que va seguida de «perímetro» es el articulado, no el título.
    for alcance in (1500, 5000):
        for k in buenas:
            a = marcas[k][0]
            fin = next((marcas[x][0] for x in range(k + 1, len(marcas)) if marcas[x][1] < umbral), len(t))
            seg = t[a:min(fin, a + 5000)]
            if re.search(PER, seg[:alcance]):
                return seg, "ok"
    a = marcas[buenas[-1]][0]
    return t[a:a + 3000], "sin perímetro"


def segmento_nombre(t, nombre):
    """Último recurso con OCR muy estropeado («la ıan? de Almanza (Le6nı»): el
    nombre de la zona, parecido, seguido de «(Provincia». Se corta en la
    siguiente marca de otra zona."""
    n = norm(nombre)
    tt = t.translate(_SIN_TILDE)
    otras = [m.start() for m in MARCA.finditer(tt) if parecido(norm(m.group(1)), n) < 0.6]
    pal = max(re.findall(r"[a-z]{4,}", n) or [""], key=len)
    if not pal:
        return "", "sin marca"
    for m in re.finditer(re.escape(pal), tt.lower()):
        a = max(0, m.start() - len(nombre))
        cola = tt[a:m.end() + len(nombre) + 6]
        k = cola.find("(", m.start() - a)
        if k < 0:
            continue
        trozo = cola[:k]
        trozo = trozo[max(0, len(trozo) - len(nombre) - 2):]
        if parecido(norm(trozo), n) < 0.75 or not re.search(r"parc", tt[max(0, a - 200):a], re.I):
            continue
        fin = next((o for o in otras if o > m.end()), len(t))
        seg = t[a:min(fin, a + 5000)]
        if re.search(PER, seg):
            return seg, "ok"
    return "", "sin marca"


def segmento(t, nombre):
    seg, estado = segmento_tolerante(t, nombre)
    if estado == "ok":
        return seg, estado
    seg2, estado2 = segmento_nombre(t, nombre)
    return (seg2, estado2) if estado2 == "ok" else (seg, estado)


def perimetro(seg):
    """La frase del perímetro, sin la descripción de los límites (que nombra a los vecinos)."""
    m = re.search(PER, seg)
    if not m:
        return ""
    p = seg[m.start():m.start() + 1500]
    p = re.sub(r"\xad\s*|(?<=[a-zñ])-\s+(?=[a-zñ])", "", p)  # palabras partidas al final de línea
    lim = LIMITES.search(p)
    return p[:lim.start()] if lim else p


# «del mismo nombre» con el OCR estropeado: «miS1n J nombre», «m~monómbte», «_o nombre», «mlSII10 nombre».
MISMO_OCR = re.compile(r"(?i)\bde\S?\s+(?:[ml]\S{1,7}|rn\S{1,6}|_\S{0,2})\s?(?:\S{1,2}\s)?n[o0](?:m|rn|w)\S{0,4}\b")


def nombre_en(texto, nombre):
    """Posición del nombre de la zona en el texto, con tolerancia al OCR (≥ 0,8)."""
    n = limpiar(nombre)
    if len(n) < 4:
        return None
    k = len(n.split())
    palabras = list(re.finditer(r"\S+", texto))
    for i in range(len(palabras)):
        for j in (k - 1, k, k + 1):
            if j < 1 or i + j > len(palabras):
                continue
            trozo = texto[palabras[i].start():palabras[i + j - 1].end()]
            if parecido(norm(re.sub(r"[^\w\s]", "", trozo)), n) >= 0.8:
                return palabras[i].start()
    return None


def candidatos(per, nombre_zona):
    """Nombres citados tras «término municipal de», «entidad local menor de», «anejo de»…
    Devuelve (texto, es_pueblo). Se para en cuanto el texto deja de ser una lista de nombres."""
    out, fin_pueblo = [], -999
    # «…el del término municipal del mismo nombre»: la zona se llama como su municipio.
    if re.search(r"(?i)(?:mismo|dicho)\s+nombre|misma\s+denominaci", per[:300]) or MISMO_OCR.search(per[:300]):
        out.append((nombre_zona, False))

    for m in CLAVE.finditer(per):
        pueblo = not re.match(r"(?i)t|parte|munic", m.group(1))
        # «…perteneciente al término municipal de X» o «anejo Y del término municipal de X»:
        # X es el municipio de un pueblo ya citado, no una parte más de la zona.
        antes = per[max(0, m.start() - 25):m.start()]
        if not pueblo and (re.search(r"(?i)pertenecientes?\s+al?\s*$", antes)
                           or (re.search(r"(?i)\bdel\s*$", antes) and not re.search(r"(?i)(?:parte|hect\S+|superficie|terrenos|resto)\s+del\s*$", antes)
                               and m.start() - fin_pueblo < 90)):
            continue
        if pueblo:
            fin_pueblo = m.end()
        resto = re.split(r"[.;:(\[{]", per[m.end():m.end() + 220])[0]
        for trozo in re.split(r",", resto):
            trozo = re.sub(r"\s+", " ", trozo).strip(" -")
            trozo = re.sub(r"(?i)^(?:y|e)\s+", "", trozo)
            if NOMBRE_ZONA.match(trozo):
                out.append((nombre_zona, pueblo))
                break
            a = ALTO.search(trozo)
            if a:
                trozo = re.sub(r"(?i)\s+(?:y|e)$", "", trozo[:a.start()].strip())
            if trozo:
                out.append((trozo, pueblo))
            if a or re.match(r"(?i)(?:la|el|los|las)\s+(?:totalidad|parte)", trozo):
                break
    if not out:
        # Nada tras «término municipal de…» (el OCR lo estropea: «térnálno municipal de
        # Valderrey», «Entidad de Pobladura. de Fonteaba»): vale el nombre de la zona si está.
        propio = nombre_en(per[:400], nombre_zona)
        if propio is not None:
            out.append((nombre_zona, bool(re.search(r"(?i)(?:entidad|anejo|pueblo|localidad|barrio)\S*\s+(?:\S+\s+){0,3}$", per[max(0, propio - 45):propio]))))
    return out


def resolver(x, prov, indice, nombres_prov):
    """Filas del Nomenclátor para un nombre: exacto, partido por «y»/«e», o el más parecido (OCR)."""
    n = norm(x)
    if (prov, n) in indice:
        return [(x, indice[(prov, n)], "exacto")]
    partes = [re.sub(r"(?i)^de\s+", "", p) for p in re.split(r"\s+(?:y|e)\s+", x) if p.strip()]
    if len(partes) > 1:
        res = []
        for p in partes:
            res += resolver(p, prov, indice, nombres_prov)
        return res
    if re.match(r"(?i)(?:la|el|los|las)\s+(?:totalidad|parte)", x):
        return []
    # Un nombre cortado («Santa María del») no se completa a ojo.
    if re.search(r"\b(?:de|del|de la|de los|de las|y)$", n):
        return []
    cerca = difflib.get_close_matches(n, nombres_prov, n=1, cutoff=0.86)
    return [(x, indice[(prov, cerca[0])], "aproximado")] if cerca else []


def lugares(per, nombre_zona, prov, indice, municipios, nombres_prov):
    """Lugares del Nomenclátor citados en la frase del perímetro. Tolera errores de OCR."""
    # «…perteneciente al término municipal de X»: los pueblos citados son de X.
    marco = set()
    for m in re.finditer(r"(?i)pertenecientes?\s+al?\s+t\S{0,3}(?:rm|nn|rn)ino\s+mun\S{2,9}\s+de[il1]?\s+([^,.;(]{3,60})", per):
        for _, filas, _ in resolver(m.group(1).strip(), prov, indice, nombres_prov):
            marco |= {r["codmun"] for r in filas if r["tipo"] == "Municipio"}
    orden = {"Entidad local menor": 0, "Entidad singular": 1, "Entidad colectiva": 2, "Otras entidades": 3, "Municipio": 4}
    out, vistos = [], set()
    for x, pueblo in candidatos(per, nombre_zona):
        res = resolver(x, prov, indice, nombres_prov)
        if not res and x != nombre_zona and difflib.SequenceMatcher(None, norm(x), limpiar(nombre_zona)).ratio() >= 0.7:
            x = nombre_zona  # el nombre de la zona mal leído por el OCR («Villazaltt», «Fonti09O»)
        if x == nombre_zona and not res:
            res = resolver(limpiar(nombre_zona), prov, indice, nombres_prov)
        if not res and x == nombre_zona:
            # «del mismo nombre» con un nombre de zona que no es un lugar: lo resuelve el cruce por nombre.
            out.append({"nombre": x, "tipo": "", "codmun": "", "municipio": "", "entidad": "", "texto": x, "metodo": "mismo nombre"})
            continue
        for texto, filas, metodo in res:
            # «término municipal de X» → el municipio; «entidad local menor / anejo de X» → el pueblo.
            if marco and any(r["codmun"] in marco for r in filas):
                filas = [r for r in filas if r["codmun"] in marco]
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
                            "texto": texto[:80], "metodo": metodo, "_fila": r})
    # Un nombre leído de forma aproximada que cae lejos (>20 km) de los leídos sin error es otro lugar.
    exactos = [x["_fila"] for x in out if x["metodo"] == "exacto"]
    out = [x for x in out if x["metodo"] != "aproximado" or not exactos or min(km(x["_fila"], e) for e in exactos) <= 20]
    for x in out:
        x.pop("_fila", None)
    return out


def de_la_zona(lug, nombre):
    n = norm(nombre)
    return any(x.get("metodo") == "mismo nombre" or parecido(norm(x.get("nombre", "")), n) >= 0.85 for x in lug)


def main():
    limite = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else None
    municipios, indice = cargar_indice()
    disp = emparejar()
    print(f"Disposiciones de utilidad pública emparejadas con zonas: {len(disp)} "
          f"({len({d['zona'] for d in disp})} zonas)", flush=True)
    if limite:
        disp = disp[:: max(1, len(disp) // limite)][:limite]  # muestra repartida por años y boletines
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    # Textos ya descargados en una ejecución anterior: no se vuelven a pedir.
    cache = {}
    juntados, juntado = set(), set()  # ya buscada la página de al lado / texto con ella
    previos = SALIDA.replace(".jsonl", "-textos.jsonl.gz")
    if os.path.exists(previos):
        with gzip.open(previos, "rt", encoding="utf-8") as g:
            for linea in g:
                x = json.loads(linea)
                if len(x["texto"]) >= 300:  # «Texto no disponible» o vacío: se vuelve a pedir
                    cache[x["id"]] = (x.get("url", ""), x["texto"])
                    if x.get("vecinos"):
                        juntado.add(x["id"])
        print(f"Textos ya descargados: {len(cache)}", flush=True)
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
            if estado != "ok" and r["boletin"] == "BOE" and (r["id"], r["zona"]) not in juntados:
                # El decreto puede empezar o seguir en la página de al lado.
                juntados.add((r["id"], r["zona"]))
                antes, despues = vecinos(r)
                if antes or despues:
                    t2 = f"{antes} {t} {despues}".strip()
                    seg2, estado2 = segmento(t2, nombre)
                    if estado2 == "ok":
                        print(f"   página de al lado: {r['titulo_zona']}", flush=True)
                        t, seg, estado = t2, seg2, estado2
                        cache[r["id"]] = (url, t)
                        juntado.add(r["id"])
            per = perimetro(seg)
            lug = lugares(per, nombre, r["prov"], indice, municipios, nombres[r["prov"]]) if per else []
            if r["id"] in juntado and estado == "ok" and not de_la_zona(lug, nombre):
                # Con la página de al lado, el perímetro puede ser del decreto vecino:
                # solo vale si nombra la propia zona.
                seg, estado, per, lug = "", "otra zona", "", []
            f.write(json.dumps({"zona": r["zona"], "titulo_zona": r["titulo_zona"], "boletin": r["boletin"], "emparejado": r.get("emparejado", ""),
                                "id": r["id"], "fecha": r["fecha"], "titulo": r["titulo"], "url": url,
                                "caracteres": len(t), "estado": estado, "perimetro": per, "lugares": lug},
                               ensure_ascii=False) + "\n")
            textos.write(json.dumps({"id": r["id"], "url": url, "texto": t, **({"vecinos": True} if r["id"] in juntado else {})},
                                    ensure_ascii=False) + "\n")
            f.flush()
            print(f"{n}/{len(disp)} {r['fecha']} {r['titulo_zona']}: {len(t)} car., {estado}, "
                  f"{', '.join(x['nombre'] for x in lug) or '-'}", flush=True)


if __name__ == "__main__":
    main()
