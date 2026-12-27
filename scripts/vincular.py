#!/usr/bin/env python3
"""Vincula cada zona de concentración parcelaria con municipios y entidades
de población, cruzando su nombre con el Nomenclátor Geográfico de Municipios
y Entidades de Población (NGMEP) del IGN.

Es el primer nivel de confianza del buscador («nombre»): una coincidencia de
nombre dentro de la misma provincia. No prueba que la zona cubra ese territorio;
los niveles «oficial» (BOE/BOCyL) y «plano» llegarán en otros issues y
prevalecen sobre este.

Uso:
  python3 scripts/vincular.py --ngmep CARPETA   # extrae CyL del NGMEP y vincula
  python3 scripts/vincular.py                   # vincula con fuentes/ngmep/entidades-cyl.csv

Salidas:
  data/vinculos.json            vínculos por zona (lo leerá la web)
  fuentes/ngmep/informe.md      resumen y zonas sin vincular o ambiguas
"""
import argparse
import csv
import json
import math
import os
import difflib
import re
import unicodedata

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ZONAS = os.path.join(RAIZ, "data", "zonas.json")
ENTIDADES = os.path.join(RAIZ, "fuentes", "ngmep", "entidades-cyl.csv")
SALIDA = os.path.join(RAIZ, "data", "vinculos.json")
INFORME = os.path.join(RAIZ, "fuentes", "ngmep", "informe.md")
LIMITES = os.path.join(RAIZ, "fuentes", "limites", "municipios.csv")
# Vínculos revisados a mano: prevalecen sobre el cruce por nombre.
REVISIONES = os.path.join(RAIZ, "fuentes", "revisiones.csv")
DECRETOS = os.path.join(RAIZ, "fuentes", "decretos", "decretos.jsonl")
# BOE anterior a 1960 (scripts/decretos_gazeta.py): mismo formato.
GAZETA = os.path.join(RAIZ, "fuentes", "decretos", "gazeta-decretos.jsonl")
# Otras disposiciones (scripts/otras.py): solo cuando no hay decreto que sirva.
OTRAS = os.path.join(RAIZ, "fuentes", "decretos", "otras.jsonl")
# Memorias de la Junta en transparencia.jcyl.es (scripts/memorias.py): carpeta de la propia zona.
MEMORIAS = os.path.join(RAIZ, "fuentes", "decretos", "memorias.jsonl")
# Segunda lectura de los decretos del BOE con «perímetro» mal leído (scripts/relectura.py).
RELECTURA = os.path.join(RAIZ, "fuentes", "decretos", "relectura.jsonl")
# Decretos leídos uno a uno cuando la máquina no los entendió (OCR malo, otro nombre
# en el boletín, municipio desaparecido). Mandan sobre la lectura automática.
LECTURAS = os.path.join(RAIZ, "fuentes", "lecturas.csv")
FINALIZADA = 9  # última fase de data/zonas.json
CLASE = {"otra": 0, "memoria": 1}  # sin clase = decreto con el perímetro, manda


def leer_decretos():
    out = []
    for ruta in (GAZETA, DECRETOS, RELECTURA, OTRAS, MEMORIAS):
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                out += [json.loads(l) for l in f]
    return out


def leer_lecturas(municipios, entidades, prov_zona):
    """fuentes/lecturas.csv → {zona: [enlaces]}. Una zona sin municipio en el
    fichero ([]) se queda sin vincular: lo que había era de otra zona. Se para si
    un código no existe o cae en otra provincia sin que la fuente lo respalde."""
    out = {}
    if not os.path.exists(LECTURAS):
        return out
    with open(LECTURAS, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            lista = out.setdefault(r["zona"], [])
            if r["zona"] not in prov_zona:
                raise SystemExit(f"lecturas.csv: zona desconocida {r['zona']}")
            if not r["codmun"]:
                continue
            if r["codmun"] not in municipios or (r["entidad"] and r["entidad"] not in entidades):
                raise SystemExit(f"lecturas.csv: código desconocido en {r['titulo']}")
            if r["nivel"] not in ("oficial", "nombre") or (r["nivel"] == "oficial" and not r["fuente"]):
                raise SystemExit(f"lecturas.csv: nivel o fuente no válidos en {r['titulo']}")
            if r["codmun"][:2] != prov_zona[r["zona"]] and r["nivel"] != "oficial":
                raise SystemExit(f"lecturas.csv: otra provincia sin fuente en {r['titulo']}")
            oficial = r["nivel"] == "oficial"
            fecha = "-".join(reversed(r["fecha"].split("-")))
            nota = f"zona según la fuente oficial ({fecha}): {r['lectura']}" if oficial else ""
            lista.append({
                "codmun": r["codmun"], "municipio": municipios[r["codmun"]],
                "entidad": r["entidad"], "entidad_nombre": entidades.get(r["entidad"], ""),
                "tipo": "Entidad" if r["entidad"] else "Municipio", "texto": "", "nivel": r["nivel"],
                "alcance": r["alcance"], "fuente": r["fuente"] or FUENTE, "revisado": "",
                "nota": ". ".join(filter(None, [nota, r["nota"]])),
            })
    return out


CYL = {"05", "09", "24", "34", "37", "40", "42", "47", "49"}
TIPOS = {"Municipio", "Entidad singular", "Otras entidades", "Entidad colectiva"}
FUENTE = "NGMEP del IGN (BD_Municipios-Entidades, edición 2026-03), cruce por nombre"

# Palabras que describen el tipo de zona y no un lugar.
RUIDO = [
    r"\(?iniciativa privada\)?", r"\bzona regable (del?|de la|de los|de las)\b", r"^zona regable\b",
    r"^zr\b", r"\b\d+\s*(a|ª|º)?\s*fase\b", r"\bfase\s*\d+\b", r"\bsector\s*[ivx\d]+\b",
    r"\bdemarcacion\s*\d+\b", r"\b(secano|regadio|monte|montes|vinas|vina|vega|s \d+)$",
    r"\b(i|ii|iii|iv|v|vi|vii|viii|ix|x)\b$", r"\b(primera|segunda|tercera) (fase|parte)\b",
    r"\bampliacion\b", r"\b(1|2|3)\b$",
]
# Nombres de provincia: en un título como «Caracena (Soria)» indican la
# provincia, no el municipio capital, así que nunca cuentan como lugar.
PROVINCIAS = {"avila", "burgos", "leon", "palencia", "salamanca", "segovia", "soria", "valladolid", "zamora"}
PARTICULAS = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "canal", "zona", "rio"}


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9ºª()]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def variantes(nombre):
    """«Olmillo, El» → «el olmillo»; «Bierzo/Berciu» → ambas."""
    out = set()
    for v in nombre.split("/"):
        v = v.strip()
        m = re.match(r"(.*),\s*(El|La|Los|Las|Lo)$", v)
        if m:
            v = f"{m.group(2)} {m.group(1)}"
        n = norm(v)
        if n:
            out.add(n)
    return out


def limpiar(t):
    t = norm(t)
    for r in RUIDO:
        t = re.sub(r, " ", t)
    return re.sub(r"\s+", " ", t).strip(" -")


ABREV = [(r"\bsto\b", "santo"), (r"\bsta\b", "santa"), (r"\bstgo\b", "santiago"),
         (r"\bntra\b", "nuestra"), (r"\bsec\b", "secano")]


def con_articulo(t):
    """«bohodon, el» o «ajo el» → «el bohodon», «el ajo»."""
    m = re.match(r"(.*?)[ ,]+(el|la|los|las)$", t)
    return f"{m.group(2)} {m.group(1)}" if m else t


def trozos(titulo):
    """Candidatos de nombre de lugar dentro del título de la zona, por orden:
    el título entero, lo que va entre paréntesis y cada parte separada por
    comas, guiones o «y». Cada uno, tal cual y sin las palabras de tipo de zona."""
    t = titulo.lower()
    for a, b in ABREV:
        t = re.sub(a, b, t)
    t = re.sub(r"\bs-\d+\b", " ", t)          # «Boñar-Vegaquemada S-1»: S-1 es el sector
    t = re.sub(r"^payuelos \d+\.\s*", "", t)  # «Payuelos 09. Joarilla-Izagre»
    t = con_articulo(t.strip())
    fuera = re.sub(r"\(.*?\)", " ", t)
    crudos = [fuera] + re.findall(r"\((.*?)\)", t)
    crudos += re.split(r"\s*(?:,|;|/| y | e |\s-\s|-)\s*", fuera)
    vistos, out = set(), []
    for c in crudos:
        for v in (norm(con_articulo(c.strip())), limpiar(con_articulo(c.strip()))):
            v = v.replace("(", "").replace(")", "").strip()
            if v in PROVINCIAS and c is not crudos[0]:
                continue
            if v and v not in vistos and len(v) >= 3 and v not in PARTICULAS:
                vistos.add(v)
                out.append(v)
    return out


def extraer_ngmep(carpeta):
    """Copia a fuentes/ las entidades de CyL del NGMEP (ENTIDADES.csv y EATIMS.csv)."""
    filas = []
    with open(os.path.join(carpeta, "ENTIDADES.csv"), encoding="latin-1", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["COD_PROV"] in CYL and r["TIPO"] in TIPOS and r["SUPRIMIDA_INE"] != "VERDADERO":
                filas.append({"codine": r["CODIGOINE"], "nombre": r["NOMBRE"], "tipo": r["TIPO"],
                              "codmun": r["INEMUNI"], "prov": r["COD_PROV"],
                              "lon": r["LONGITUD_ETRS89_REGCAN95"].replace(",", "."),
                              "lat": r["LATITUD_ETRS89_REGCAN95"].replace(",", ".")})
    with open(os.path.join(carpeta, "EATIMS.csv"), encoding="latin-1", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["CODPROV"] in CYL:
                filas.append({"codine": r["CODINE"], "nombre": r["DENOMINACION"],
                              "tipo": "Entidad local menor", "codmun": r["INEMUNICIPIO"],
                              "prov": r["CODPROV"],
                              "lon": r["LONGITUD_ETRS89_REGCAN95"].replace(",", "."),
                              "lat": r["LATITUD_ETRS89_REGCAN95"].replace(",", ".")})
    os.makedirs(os.path.dirname(ENTIDADES), exist_ok=True)
    with open(ENTIDADES, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(sorted(filas, key=lambda x: (x["codine"], x["tipo"])))
    return len(filas)


def cargar_indice():
    municipios, indice = {}, {}
    with open(ENTIDADES, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["tipo"] == "Municipio":
                municipios[r["codmun"]] = r["nombre"]
            for v in variantes(r["nombre"]):
                indice.setdefault((r["prov"], v), []).append(r)
    return municipios, indice


def resolver(prov, trozo, indice):
    """Devuelve los municipios (y entidad) que llevan ese nombre en la provincia."""
    filas = indice.get((prov, trozo), [])
    if not filas:
        return []
    porm = {}
    for r in filas:
        actual = porm.get(r["codmun"])
        # Si el nombre es el del municipio, el vínculo es al municipio entero.
        if r["tipo"] == "Municipio" or actual is None:
            porm[r["codmun"]] = r
    return list(porm.values())


LEJOS_KM = 20
LEJOS_MEMORIA_KM = 60


def km(a, b):
    """Distancia aproximada en km entre dos entidades del NGMEP."""
    try:
        la1, lo1, la2, lo2 = float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])
    except (KeyError, ValueError):
        return 0
    f = math.cos(math.radians((la1 + la2) / 2))
    return math.hypot((la1 - la2) * 111, (lo1 - lo2) * 111 * f)


def abreviados(titulo):
    """Partes del título con palabras abreviadas («Bercianos del P.», «Santib.»),
    como patrón: cada palabra con punto vale por cualquier palabra que empiece así."""
    t = re.sub(r"\(.*?\)", " ", titulo.lower())
    out = []
    for c in re.split(r"\s*(?:,|;|/| y | e |\s-\s|-)\s*", t):
        if not re.search(r"[a-zñáéíóúü]\.", c):
            continue
        partes = []
        for w in c.split():
            base = norm(w.rstrip("."))
            if not base:
                continue
            partes.append(re.escape(base) + (r"\w*" if w.endswith(".") else ""))
        if partes:
            out.append((norm(c), re.compile("^" + " ".join(partes) + "$")))
    return out


# Lo que nombra un decreto tras «delimitada al Norte por…», «linda con…» o
# «excepto…» son vecinos o partes excluidas, no la zona. Vuelve a contar como
# zona tras «más…», «agregando…» o «perteneciente a…».
CORTE = re.compile(r"(?<!parte )\b(?:Norte|Sur|Este|Oeste|Naciente|Poniente|Mediod[ií]a)\b|(?i:\bal (?:norte|sur|este|oeste)\b"
                   r"|\blind(?:a|an|ando|ero)|\blimit(?:a|an|ando|ado|ada|es)\b|\bdelimitad[oa]s?\s+(?:al|por|de\s+la\s+siguiente)"
                   r"|\bexcep|\bexclu|\bentre\s+los\s+t[eé]rminos)")
# Tras «Dicho perímetro…» o «Artículo…» el decreto ya habla de otra cosa.
FIN = re.compile(r"(?i)dicho\s+per[ií]metr|\bart[ií]culo\s|\b(?:segundo|tercero)\s*[.\-—–]")
VUELVE = re.compile(r"(?i)\bm[aá]s\b|\bagregando|\bañadiendo|\bpertenec|\bsubzona|\)|,\s*y\s+(?:el|la)\s+(?:paraje|parte)")
_SIN_TILDE = str.maketrans("áéíóúüàèìòùÁÉÍÓÚÜ", "aeiouuaeiouAEIOUU")


MISMO = re.compile(r"(?i)(?:mismo|dicho)\s+nombre|misma\s+denominaci")


def propio_del_nombre(d, enlaces):
    """«…el perímetro será el del término municipal del mismo nombre» (o «de Muro de
    Agreda» mal partido por el OCR) sin un lugar del Nomenclátor: el decreto fija la
    zona en el lugar que se llama como ella. Ese lugar es el que da el cruce por
    nombre, si se llama igual que la zona."""
    per = d.get("perimetro", "")
    if not (any(x.get("metodo") == "mismo nombre" for x in d["lugares"]) or MISMO.search(per[:300])
            or sin_art(limpiar(d["titulo_zona"])) in sin_art(per[:300])):
        return
    zona = sin_art(limpiar(d["titulo_zona"]))
    if not zona:
        return
    iguales = [l for l in enlaces if l["nivel"] == "nombre"
               and difflib.SequenceMatcher(None, sin_art(l["entidad_nombre"] or l["municipio"]), zona).ratio() >= 0.85]
    if len({l["codmun"] for l in iguales}) != 1:
        return
    # «anejo del mismo nombre» → el pueblo; «término municipal del mismo nombre» → el municipio.
    pueblo = re.search(r"(?i)(?:anejo|entidad|pueblo|localidad|n\S{0,2}cleo)\S*\s+(?:\S+\s+){0,3}?(?:del?\s+)?(?:mismo|dicho)\s+nombre", per[:300])
    l = next((l for l in iguales if bool(l["entidad"]) == bool(pueblo)), iguales[0])
    d["lugares"] = [{"nombre": l["entidad_nombre"] or l["municipio"], "tipo": l["tipo"], "codmun": l["codmun"],
                     "municipio": l["municipio"], "entidad": l["entidad"], "texto": (l["entidad_nombre"] or l["municipio"]).lower(),
                     "metodo": "mismo nombre"}]


_ROMANOS = {"II": 2, "III": 3, "IV": 4, "V": 5}


def fase_del_nombre(t):
    """«Aguilafuente II» → 2; «Gordoncillo, 2ª Fase» → 2; «Aguilafuente» → 1. Los
    sectores y demarcaciones no cuentan: comparten el decreto de su zona."""
    t = re.sub(r"\(.*?\)", " ", t)
    t = re.sub(r"(?i)\b(?:sector(?:es)?|demarcaci[oó]n|subzona|s)[\s.\-]*(?:n\.?[ºo°]\s*)?(?:[IVX]+|\d+)(?:\s*(?:y|-)\s*(?:[IVX]+|\d+))*\b", " ", t)
    m = re.search(r"\b(II|III|IV|V)\b|\b([2-5])(?:\s*\.?\s*[ªºao°]\.?)?(?=\s*(?:fase)?\s*$)", t.strip(), re.I)
    return 1 if not m else (_ROMANOS[m.group(1).upper()] if m.group(1) else int(m.group(2)))


def otra_fase(d, titulo):
    """¿El decreto es de otra concentración del mismo sitio («Almanza II» para la
    zona «Almanza», de 1967)? Entonces no prueba nada sobre esta zona."""
    if d.get("clase") == "memoria":  # sale de la carpeta de la propia zona
        return False
    m = re.findall(r"(?i)zonas? (?:de |del )?(.+?)\s*(?:\((?:" + "|".join(["Ávila", "Avila", "Burgos", "Le[oó]n", "Palencia", "Salamanca", "Segovia", "Soria", "Valladolid", "Zamora"]) + r")|$)", d["titulo"])
    return bool(m) and fase_del_nombre(m[-1]) != fase_del_nombre(titulo)


def posterior(d, fase, fin):
    """¿El decreto es posterior al final de la zona? Una declaración de utilidad
    pública de 1987 no puede ser la de una concentración terminada en 1964: es la
    de la segunda, aunque el título no diga «II» («Cigales»)."""
    if d.get("clase") or fase.get(d["zona"]) != FINALIZADA:
        return False
    return bool(fin.get(d["zona"])) and d["fecha"][:7] > fin[d["zona"]][:7]


def no_caben(vinculos, datos, holgura=1.15):
    """Zonas que ocupan más que la suma de sus municipios: falta alguno, o la
    superficie del portal está mal. Es un aviso para el informe, no corrige nada."""
    if not os.path.exists(LIMITES):
        return []
    with open(LIMITES, encoding="utf-8", newline="") as f:
        ha = {r["codmun"]: float(r["ha"]) for r in csv.DictReader(f)}
    c = {k: i for i, k in enumerate(datos["cols"])}
    out = []
    for z in datos["zonas"]:
        muns = {x["codmun"] for x in vinculos.get(z[c["id"]], [])}
        total = sum(ha.get(m, 0) for m in muns)
        if muns and all(m in ha for m in muns) and (z[c["sup"]] or 0) > holgura * total:
            nivel = "oficial" if any(x["nivel"] == "oficial" for x in vinculos[z[c["id"]]]) else "nombre"
            out.append((z[c["prov"]], z[c["titulo"]], nivel, round(z[c["sup"]]), round(total)))
    return sorted(out)


# Palabras de un título que no son nombre de pueblo aunque haya un lugar que se llame igual.
_NO_LUGAR = set("santa santo valle monte sierra alto alta bajo baja arriba abajo zona zonas regable regadio secano sector sectores "
                "demarcacion canal canales margen izquierda derecha fase vega campos campo otros fusionadas consolidacion mejora "
                "payuelos castilleria castillo torre puente villa iniciativa privada actualmente incluida anejo anejos nuevo nueva".split())


def pueblos_sin_enlazar(vinculos, datos, filas, radio=20):
    """Partes del título que nombran un pueblo cercano que la zona no tiene enlazado
    («Algadefe-Toral» solo con Algadefe). Es un aviso: puede ser un paraje del mismo
    nombre, así que no enlaza nada."""
    c = {k: i for i, k in enumerate(datos["cols"])}
    por_cod, por_palabra = {}, {}
    for r in filas:
        por_cod.setdefault(r["codine"], r)
        for w in set(norm(r["nombre"]).split()):
            if len(w) > 3 and w not in _NO_LUGAR:
                por_palabra.setdefault(w[:5], []).append((w, r))
    out = []
    for z in datos["zonas"]:
        lista = vinculos.get(z[c["id"]]) or []
        partes = re.split(r"\s*[-–—/,;+]\s*|\s+[yY]\s+|\d\.\s+", re.sub(r"\(.*?\)", " ", z[c["titulo"]]))
        if not lista or len(partes) < 2:
            continue
        puestos = [norm(n) for x in lista for n in (x["municipio"], x["entidad_nombre"]) if n]
        palabras = {w[:4] for n in puestos for w in n.split()}
        origen = [por_cod.get(x["entidad"] or x["codmun"] + "000000") for x in lista]
        for parte in partes:
            clave = [w for w in norm(parte.replace(".", " ")).split() if len(w) > 3 and w not in _NO_LUGAR]
            if not clave or any(w[:4] in palabras for w in clave):
                continue
            cerca = {}
            for w, r in por_palabra.get(clave[0][:5], []):
                if not w.startswith(clave[0][:max(5, len(clave[0]) - 1)]):
                    continue
                d = min((km(o, r) for o in origen if o), default=0)
                if d <= radio:
                    cerca[r["nombre"]] = min(d, cerca.get(r["nombre"], radio))
            if cerca:
                out.append((z[c["prov"]], z[c["titulo"]], parte.strip(), sorted(cerca, key=cerca.get)[:3]))
    return sorted(out)


def sin_art(s):
    """Nombre para comparar: sin tildes, sin artículos ni «(…)»."""
    s = norm(re.sub(r"\(.*?\)", " ", s))
    return re.sub(r"\b(?:el|la|los|las|y|de|del)\b", " ", s).replace(" ", "")


def linderos_y_exclusiones(per, textos):
    """Textos de lugares que el perímetro nombra como vecinos o exclusiones:
    {texto: frase}. El primer lugar nombrado es siempre de la zona."""
    bajo = per.lower().translate(_SIN_TILDE)
    pos = sorted((bajo.find(t.lower().translate(_SIN_TILDE)), t) for t in textos if bajo.find(t.lower().translate(_SIN_TILDE)) >= 0)
    if not pos:
        return {}
    # «…el del término municipal del mismo nombre»: la zona empieza ahí.
    m = re.search(r"(?:mismo|este|dicho)\s+nombre|misma\s+denominaci", bajo)
    inicio = min(pos[0][0], m.start()) if m else pos[0][0]
    if m and m.start() < pos[0][0]:
        pos.insert(0, (m.start(), None))
    marcas = [(m.start(), "corte") for m in CORTE.finditer(per) if m.start() > inicio]
    fin = FIN.search(per, inicio + 1)
    marcas += [(m.start(), "vuelve") for m in VUELVE.finditer(per)]
    marcas.sort()
    fuera = {}
    for i, t in pos[1:]:
        # En minúsculas: sale del nombre de la zona («del mismo nombre»), es suya.
        if t is None or t == t.lower() or t.lower().translate(_SIN_TILDE) == bajo[inicio:inicio + len(t)]:
            continue
        if fin and i > fin.start():
            fuera[t] = re.sub(r"\s+", " ", per[max(0, fin.start() - 10):fin.start() + 60]).strip() + " […]"
            continue
        antes = [m for m in marcas if m[0] < i]
        if antes and antes[-1][1] == "corte":
            fuera[t] = re.sub(r"\s+", " ", per[max(0, antes[-1][0] - 30):i + len(t) + 10]).strip()
    return fuera


def antiguos_municipios(decretos, prov_zona, entidades, municipios):
    """Pueblos que un decreto nombra como «término municipal de X» y que hoy no
    son municipio (Riego del Camino, hoy en Manganeses de la Lampreana): se
    guarda el decreto más antiguo que lo prueba. Solo dentro del perímetro de
    una zona de CyL, antes de «Dicho perímetro…», y en la provincia de la zona."""
    nm = {c: norm(n) for c, n in municipios.items()}
    todos = set(nm.values())
    por_nombre = {}
    for r in entidades:
        if r["tipo"] in ("Entidad singular", "Entidad local menor"):
            por_nombre.setdefault(norm(r["nombre"]), []).append(r)
    pat = re.compile(r"t[ée]rmino\s+municipal\s+(?:de\s+|del\s+)?([A-ZÁÉÍÓÚÑ][\w ]{2,40}?)\s*"
                     r"(?:\(|[,.;:]|\s+y\s|\s+en\s|\s+de\s+la\s+provincia|\s+pertenec|\s+cuy|$)")
    out = {}
    for d in sorted(decretos, key=lambda d: d["fecha"]):
        if d["estado"] != "ok":
            continue
        per = re.sub(r"\s+", " ", d["perimetro"])
        f = FIN.search(per, 20)
        per = per[:f.start()] if f else per
        for m in pat.finditer(per):
            n = norm(m.group(1))
            if n in todos:
                continue
            c = [e for e in por_nombre.get(n, []) if e["prov"] == prov_zona.get(d["zona"])
                 and n not in nm[e["codmun"]] and nm[e["codmun"]] not in n]
            if len({e["codmun"] for e in c}) == 1 and c[0]["codine"] not in out:
                url = d["url"] or (f"https://www.boe.es/diario_boe/txt.php?id={d['id']}" if d["boletin"] == "BOE" else
                                   f"https://bocyl.jcyl.es/html/{d['fecha'][:4]}/{d['fecha'][5:7]}/{d['fecha'][8:]}/html/{d['id']}.do")
                out[c[0]["codine"]] = {"nombre": c[0]["nombre"], "codmun": c[0]["codmun"], "boletin": d["boletin"],
                                       "fecha": d["fecha"], "url": url, "texto": m.group(0).rstrip(" ,.;:(")}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ngmep", help="carpeta con el NGMEP descomprimido")
    a = ap.parse_args()
    if a.ngmep:
        print(f"Entidades de CyL extraídas: {extraer_ngmep(a.ngmep)}")

    datos = json.load(open(ZONAS, encoding="utf-8"))
    c = {k: i for i, k in enumerate(datos["cols"])}
    municipios, indice = cargar_indice()
    por_prov = {}
    for (p, clave), filas in indice.items():
        por_prov.setdefault(p, []).append(((p, clave), filas))
    descartados = []

    vinculos, sin, ambiguas, parciales = {}, [], [], []
    for z in datos["zonas"]:
        zid, titulo, prov = z[c["id"]], z[c["titulo"]], z[c["prov"]]
        encontrados, dudas = [], []
        # Un paréntesis suele nombrar el municipio: «Guadapero (Serradilla del Arroyo)».
        # Si nombra municipios, los demás trozos tienen que estar dentro de ellos.
        marco = set()
        for x in re.findall(r"\((.*?)\)", titulo):
            if limpiar(x) in PROVINCIAS:
                continue
            for r in resolver(prov, limpiar(x), indice):
                if r["tipo"] == "Municipio":
                    marco.add(r["codmun"])
        for t in trozos(titulo):
            res = resolver(prov, t, indice)
            if marco:
                res = [r for r in res if r["codmun"] in marco]
            if len(res) == 1:
                encontrados.append((t, res[0]))
            elif len(res) > 1:
                dudas.append((t, res))
            # Si el título entero ya coincide, no se trocea más.
            if encontrados and t == trozos(titulo)[0]:
                break
        # Palabras abreviadas: vale si solo un lugar de la provincia encaja.
        for t, patron in abreviados(titulo):
            res = {}
            for (p, clave), filas in por_prov.get(prov, []):
                if patron.match(clave):
                    for r in filas:
                        if not marco or r["codmun"] in marco:
                            res.setdefault(r["codmun"], r)
            if len(res) == 1:
                encontrados.append((t, next(iter(res.values()))))
        # Un nombre repetido se resuelve si una de sus opciones está en un
        # municipio que ya sale en otra parte del título.
        ya = {r["codmun"] for _, r in encontrados}
        quedan = []
        for t, rs in dudas:
            dentro = [r for r in rs if r["codmun"] in ya]
            if len(dentro) == 1:
                encontrados.append((t, dentro[0]))
            else:
                quedan.append((t, rs))
        dudas = quedan
        # Un lugar a más de LEJOS_KM de todos los demás de la zona es un homónimo
        # («Monte y Viñas» no es el pueblo de Viñas): se descarta. Manda el
        # primero que se encontró (el título entero o su primera parte).
        if len(encontrados) > 1:
            nt = limpiar(titulo)
            encontrados.sort(key=lambda x: nt.find(x[0]) if x[0] in nt else len(nt))
            buenos = [encontrados[0]]
            for t, r in encontrados[1:]:
                if min(km(r, b) for _, b in buenos) > LEJOS_KM:
                    descartados.append((zid, titulo, prov, t, f"{r['nombre']} ({municipios.get(r['codmun'], r['codmun'])})",
                                        round(min(km(r, b) for _, b in buenos))))
                else:
                    buenos.append((t, r))
            encontrados = buenos
        lista, vistos = [], set()
        for t, r in encontrados:
            clave = (r["codmun"], r["codine"] if r["tipo"] != "Municipio" else "")
            if clave in vistos:
                continue
            vistos.add(clave)
            lista.append({
                "codmun": r["codmun"], "municipio": municipios.get(r["codmun"], ""),
                "entidad": "" if r["tipo"] == "Municipio" else r["codine"],
                "entidad_nombre": "" if r["tipo"] == "Municipio" else r["nombre"],
                "tipo": r["tipo"], "texto": t, "nivel": "nombre", "alcance": "",
                "fuente": FUENTE, "revisado": "",
            })
        if lista:
            vinculos[zid] = lista
        if dudas and lista:
            parciales.append((zid, titulo, prov, [(t, [f"{r['nombre']} ({municipios.get(r['codmun'], r['codmun'])})" for r in rs]) for t, rs in dudas]))
        if dudas and not lista:
            ambiguas.append((zid, titulo, prov, [(t, [f"{r['nombre']} ({municipios.get(r['codmun'], r['codmun'])})" for r in rs]) for t, rs in dudas]))
        elif not lista:
            sin.append((zid, titulo, prov))

    # Revisiones a mano (plano u oficial): sustituyen a lo deducido por nombre.
    nombres = {}
    with open(ENTIDADES, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            nombres.setdefault(r["codine"], r["nombre"])
    revisadas = {}
    if os.path.exists(REVISIONES):
        with open(REVISIONES, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["nivel"] not in ("oficial", "plano"):
                    raise SystemExit(f"Nivel no válido en revisiones.csv: {r['nivel']}")
                revisadas.setdefault(r["zona"], []).append({
                    "codmun": r["codmun"], "municipio": municipios.get(r["codmun"], ""),
                    "entidad": r["entidad"], "entidad_nombre": nombres.get(r["entidad"], "") if r["entidad"] else "",
                    "tipo": "Entidad" if r["entidad"] else "Municipio", "texto": "",
                    "nivel": r["nivel"], "alcance": r["alcance"], "fuente": r["fuente"],
                    "revisado": r["revisado"], "nota": r["nota"],
                })
    # Decretos (BOE/BOCyL, scripts/decretos.py): nivel «oficial». Manda el más
    # reciente de cada zona. Sustituye al nombre y al plano; si los contradice,
    # se publica el decreto y la zona queda en «revisar». Solo una revisión a
    # mano con nivel «oficial» (Alberto) prevalece sobre el decreto.
    oficiales, revisar, linderos, no_oficial, otras_fases = {}, [], [], [], {}
    todos_decretos = leer_decretos()
    with open(ENTIDADES, encoding="utf-8", newline="") as f:
        antiguos = antiguos_municipios(todos_decretos, {z[datos["cols"].index("id")]: z[datos["cols"].index("prov")] for z in datos["zonas"]},
                                       list(csv.DictReader(f)), municipios)
    FASE = {z[datos["cols"].index("id")]: z[datos["cols"].index("fase")] for z in datos["zonas"]}
    FIN = {z[datos["cols"].index("id")]: z[datos["cols"].index("fecha")] for z in datos["zonas"]}
    PROV_TITULO = {z[datos["cols"].index("id")]: (z[datos["cols"].index("prov")], z[datos["cols"].index("titulo")]) for z in datos["zonas"]}
    COORD = {}
    with open(ENTIDADES, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            COORD[r["codine"]] = r
            if r["tipo"] == "Municipio":
                COORD[r["codmun"]] = r
    if todos_decretos:
        ultimos = {}
        for d in todos_decretos:
            if d["estado"] == "ok" and not d.get("clase") and not any(x["codmun"] for x in d["lugares"]):
                propio_del_nombre(d, vinculos.get(d["zona"], []))
            if d["estado"] != "ok" or not any(x["codmun"] for x in d["lugares"]):
                continue
            # Una zona en solicitud, estudio o impacto aún no tiene declaración de
            # utilidad pública: el decreto que encaja es el de una concentración
            # anterior («Villamañán II» toma el de Villamañán). No vale como «oficial».
            # La memoria sale de la carpeta de la propia zona en transparencia: sí vale.
            if FASE.get(d["zona"], 9) < 3 and d.get("clase") != "memoria":
                continue
            if otra_fase(d, d["titulo_zona"]) or posterior(d, FASE, FIN):
                otras_fases.setdefault(d["zona"], d)
                continue
            # Un decreto con el perímetro manda sobre otros anuncios (clase «otra»);
            # entre los de la misma clase, el más reciente.
            prio = (CLASE.get(d.get("clase"), 2), d["fecha"])
            if d["zona"] not in ultimos or prio > (CLASE.get(ultimos[d["zona"]].get("clase"), 2), ultimos[d["zona"]]["fecha"]):
                ultimos[d["zona"]] = d
        for zid, d in ultimos.items():
            if any(r["nivel"] == "oficial" for r in revisadas.get(zid, [])):
                continue
            url = d["url"] or (f"https://www.boe.es/diario_boe/txt.php?id={d['id']}" if d["boletin"] == "BOE" else
                               f"https://bocyl.jcyl.es/html/{d['fecha'][:4]}/{d['fecha'][5:7]}/{d['fecha'][8:]}/html/{d['id']}.do")
            fecha = "-".join(reversed(d["fecha"].split("-")))
            nota = {"otra": f"municipio que la disposición cita junto a la zona ({d['boletin']} {fecha})",
                    "memoria": f"memoria de la zona en el portal de transparencia de la Junta ({d.get('documento', '')})".replace(" ()", "")
                    }.get(d.get("clase"), f"perímetro de la zona en el decreto ({d['boletin']} {fecha})")
            lista, vistos = [], set()
            fuera = linderos_y_exclusiones(d["perimetro"], [x["texto"] for x in d["lugares"] if x["codmun"]])
            # «Quintana y Congosto» es un municipio, no dos lugares.
            for x in d["lugares"]:
                m = re.search(r"(\w[\w ]{0,30}?)\s+y\s+" + re.escape(x["texto"]), d["perimetro"], re.I)
                if m and x["codmun"]:
                    for k in range(len(m.group(1).split())):
                        compuesto = norm(" ".join(m.group(1).split()[k:]) + " y " + x["texto"])
                        cm = [c for c, n in municipios.items() if norm(n) == compuesto and c[:2] == x["codmun"][:2]]
                        if cm:
                            x = x.update(codmun=cm[0], entidad="", nombre=municipios[cm[0]], tipo="Municipio") or x
                            break
            # Un lugar a más de LEJOS_KM del primero (el de la propia zona) es un
            # homónimo o un error de lectura («Quintanilla. del Olmo» → Justel).
            candidatos = [x for x in d["lugares"] if x["codmun"] and x["texto"] not in fuera]
            primero = next((x for x in candidatos if x["texto"] == x["texto"].lower()), candidatos[0] if candidatos else None)
            for x in d["lugares"]:
                if primero and x is not primero and x["codmun"] and x["codmun"] != primero["codmun"] and x["texto"] not in fuera:
                    a, b = COORD.get(x["entidad"] or x["codmun"]), COORD.get(primero["entidad"] or primero["codmun"])
                    # Las memorias de las zonas regables (Canal de San José: Zamora…Toro) abarcan más.
                    if a and b and km(a, b) > (LEJOS_MEMORIA_KM if d.get("clase") == "memoria" else LEJOS_KM):
                        fuera[x["texto"]] = f"a {round(km(a, b))} km de {primero['nombre']}"
            for x in d["lugares"]:
                if x["texto"] in fuera:
                    linderos.append((d["titulo_zona"], x["codmun"][:2], x["nombre"], fuera[x["texto"]]))
                    continue
                if not x["codmun"] or (x["codmun"], x["entidad"]) in vistos:
                    continue
                vistos.add((x["codmun"], x["entidad"]))
                lista.append({
                    "codmun": x["codmun"], "municipio": municipios.get(x["codmun"], x["municipio"]),
                    "entidad": x["entidad"], "entidad_nombre": x["nombre"] if x["entidad"] else "",
                    "tipo": x["tipo"], "texto": x["texto"], "nivel": "oficial", "alcance": "",
                    "fuente": url, "revisado": "", "nota": nota,
                })
            if not lista:  # solo nombraba vecinos: no sirve
                continue
            previo = revisadas.get(zid) or vinculos.get(zid) or []
            a, b = {x["codmun"] for x in lista}, {x["codmun"] for x in previo}
            usados = [x for x in d["lugares"] if x["codmun"] and x["texto"] not in fuera]
            # Solo nombres leídos a ojo (OCR aproximado): no basta para «oficial».
            # Salvo que lo leído sea el propio nombre de la zona («Pajares de ios Oteros»).
            if usados and all(x["metodo"] == "aproximado" and difflib.SequenceMatcher(None, sin_art(x["nombre"]), sin_art(d["titulo_zona"])).ratio() < 0.85 for x in usados):
                no_oficial.append((d["titulo_zona"], lista[0]["codmun"][:2], "solo nombres leídos con OCR aproximado", url))
                continue
            # La zona se llama exactamente como un municipio que el decreto no nombra:
            # casi siempre es que se leyó el decreto vecino o los linderos. Manda el nombre.
            propio = [c for c in b if norm(municipios.get(c, "")) == norm(limpiar(d["titulo_zona"]))]
            if propio and not a & set(propio):
                no_oficial.append((d["titulo_zona"], propio[0][:2], "el decreto no nombra el municipio que da nombre a la zona: " +
                                   ", ".join(x["entidad_nombre"] or x["municipio"] for x in lista), url))
                continue
            # Emparejado por el comienzo del nombre («Barrientos» / «Barrientos de la Vega»):
            # solo vale si coincide con lo que ya se sabía o nombra la zona.
            if d.get("emparejado") == "prefijo" and not (a & b) and not any(
                    difflib.SequenceMatcher(None, sin_art(x["nombre"]), sin_art(d["titulo_zona"])).ratio() >= 0.85 for x in usados):
                no_oficial.append((d["titulo_zona"], lista[0]["codmun"][:2], "nombre del decreto distinto al del portal y lugares que no encajan", url))
                continue
            motivo = ""
            if b and not a & b:
                motivo = "el decreto contradice " + ("al plano" if zid in revisadas else "al nombre")
            elif b and not b <= a:
                # Puede ser un fallo del OCR («Bofiar» por Boñar): lo del nombre se
                # mantiene, con su nivel, hasta que se revise.
                motivo = "el decreto no incluye " + ", ".join(sorted(municipios.get(c, c) for c in b - a))
                lista += [dict(x) for x in previo if x["codmun"] in b - a]
            elif zid in revisadas and a != b:
                motivo = "el decreto difiere del plano"
            # El nombre de la zona apunta a un pueblo de un municipio que el decreto
            # nombra («Franco», en «parte del término de Condado de Treviño»): el pueblo
            # se mantiene, con su nivel, porque concreta dónde está la zona.
            ents = {x["entidad"] for x in lista if x["entidad"]}
            lista += [dict(x) for x in previo if x["entidad"] and x["codmun"] in a and x["entidad"] not in ents]
            if any(x["metodo"] == "aproximado" for x in d["lugares"] if x["codmun"]):
                motivo = "; ".join(filter(None, [motivo, "nombre leído con OCR: " + ", ".join(
                    x["texto"] for x in d["lugares"] if x["codmun"] and x["metodo"] == "aproximado")]))
            if motivo:
                for x in lista:
                    x["revisar"] = motivo
                revisar.append((zid, d["titulo_zona"], lista[0]["codmun"][:2],
                                motivo, url))
            oficiales[zid] = lista
    vinculos.update(revisadas)
    vinculos.update(oficiales)
    sin = [x for x in sin if x[0] not in revisadas and x[0] not in oficiales]
    ambiguas = [x for x in ambiguas if x[0] not in revisadas and x[0] not in oficiales]
    parciales = [x for x in parciales if x[0] not in revisadas and x[0] not in oficiales]
    # Lecturas: por encima de lo automático y por debajo de lo que Alberto revisa a mano.
    lecturas = {k: v for k, v in leer_lecturas(municipios, nombres, {k: v[0] for k, v in PROV_TITULO.items()}).items() if k not in revisadas}
    for zid, lista in lecturas.items():
        if lista:
            vinculos[zid] = lista
        else:
            vinculos.pop(zid, None)
            sin.append((zid, PROV_TITULO[zid][1], PROV_TITULO[zid][0]))
    leidas = {k for k, v in lecturas.items() if v}
    revisar = [x for x in revisar if x[0] not in lecturas]
    no_oficial = [x for x in no_oficial if (x[1], x[0]) not in {PROV_TITULO[k] for k in lecturas}]
    ambiguas = [x for x in ambiguas if x[0] not in leidas]
    parciales = [x for x in parciales if x[0] not in leidas]
    sin = [x for x in sin if x[0] not in leidas]

    salida = {
        "nota": "Nivel «oficial»: perímetro del decreto en el BOE o el BOCyL (manda el más reciente). «plano»: planos de la Junta revisados a mano. «nombre»: deducido del nombre, sin confirmar. Lo marcado «revisar» está pendiente de comprobar.",
        "fuente": FUENTE,
        "niveles": ["oficial", "plano", "nombre"],
        "zonas": vinculos,
        "antiguos": antiguos,
        # municipios sin ninguna zona: el buscador también los encuentra
        "sinZonas": sorted([c, n] for c, n in municipios.items() if c not in {x["codmun"] for v in vinculos.values() for x in v}),
    }
    with open(SALIDA, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")

    total = len(datos["zonas"])
    pn = {"05": "Ávila", "09": "Burgos", "24": "León", "34": "Palencia", "37": "Salamanca",
          "40": "Segovia", "42": "Soria", "47": "Valladolid", "49": "Zamora"}
    varios = sum(1 for v in vinculos.values() if len({x["codmun"] for x in v}) > 1)
    with open(ENTIDADES, encoding="utf-8", newline="") as f:
        sin_enlazar = pueblos_sin_enlazar(vinculos, datos, list(csv.DictReader(f)))
    with open(INFORME, "w", encoding="utf-8") as f:
        f.write("# Informe del cruce por nombre\n\n")
        f.write(f"Fuente: {FUENTE}. Zonas: {total}.\n\n")
        f.write("| Resultado | Zonas | % |\n| --- | --- | --- |\n")
        for nombre, n in [("Vinculadas", len(vinculos)), ("  de ellas, por fuente oficial", sum(1 for v in vinculos.values() if any(x["nivel"] == "oficial" for x in v))),
                          ("    de ellas, leídas una a una (fuentes/lecturas.csv)", sum(1 for k in leidas if vinculos[k][0]["nivel"] == "oficial")),
                          ("    de ellas, a revisar", len(revisar)), ("  de ellas, revisadas a mano", len(set(revisadas) - set(oficiales))), ("  de ellas, con más de un municipio", varios),
                          ("  de ellas, con alguna parte ambigua", len(parciales)),
                          ("Ambiguas (nombre repetido en la provincia)", len(ambiguas)),
                          ("Sin vincular", len(sin))]:
            f.write(f"| {nombre} | {n} | {100 * n / total:.1f} |\n")
        f.write("\nNivel «oficial»: decretos del BOE/BOCyL (fuentes/decretos/) y lecturas una a una (fuentes/lecturas.csv). «plano»: revisadas a mano (fuentes/revisiones.csv). El resto, «nombre»: deducido, sin confirmar.\n")
        f.write("\n## Linderos y exclusiones descartados\n\nLugares que el decreto nombra como vecinos («al Sur, término de X») o como partes excluidas: no son de la zona.\n\n| Zona | Provincia | Lugar | Frase |\n| --- | --- | --- | --- |\n")
        for t, p, nombre, frase in sorted(linderos, key=lambda x: (x[1], x[0])):
            f.write(f"| {t} | {pn.get(p, p)} | {nombre} | «{frase}» |\n")
        f.write("\n## Decretos de otra fase, descartados\n\nDecretos de otra concentración del mismo sitio («X II» para la zona «X», o al revés, y los posteriores al final de la zona): no prueban nada sobre esta zona.\n\n| Zona | Provincia | Decreto |\n| --- | --- | --- |\n")
        for d in sorted(otras_fases.values(), key=lambda d: (PROV_TITULO[d["zona"]][0], d["titulo_zona"])):
            f.write(f"| {d['titulo_zona']} | {pn[PROV_TITULO[d['zona']][0]]} | {d['boletin']} {d['fecha']} |\n")
        f.write("\n## Zonas que no caben en sus municipios\n\nOcupan más superficie que todos sus municipios juntos: probablemente falta alguno.\n\n| Zona | Provincia | Nivel | Zona (ha) | Municipios (ha) |\n| --- | --- | --- | --- | --- |\n")
        for p, t, nivel, a, b in no_caben(vinculos, datos):
            f.write(f"| {t} | {pn[p]} | {nivel} | {a} | {b} |\n")
        f.write("\n## Pueblos del título sin enlazar\n\nEl título nombra algo que coincide con un pueblo cercano y la zona no lo tiene. Puede ser un paraje del mismo nombre.\n\n| Zona | Provincia | Parte del título | Pueblos cercanos |\n| --- | --- | --- | --- |\n")
        for p, t, parte, cerca in sin_enlazar:
            f.write(f"| {t} | {pn[p]} | {parte} | {', '.join(cerca)} |\n")
        f.write("\n## Decretos no usados\n\nSe deja lo deducido del nombre: el decreto leído no es fiable para esta zona.\n\n| Zona | Provincia | Motivo | Decreto |\n| --- | --- | --- | --- |\n")
        for t, p, m, u in sorted(no_oficial, key=lambda x: (x[1], x[0])):
            f.write(f"| {t} | {pn.get(p, p)} | {m} | {u} |\n")
        f.write("\n## Decretos a revisar\n\nSe publica lo que dice el decreto; esto es lo que no cuadra con lo anterior o se leyó con OCR.\n\n| Zona | Provincia | Motivo | Decreto |\n| --- | --- | --- | --- |\n")
        for zid, t, p, m, u in sorted(revisar, key=lambda x: (x[2], x[1])):
            f.write(f"| {t} | {pn.get(p, p)} | {m} | {u} |\n")
        f.write("\n## Ambiguas\n\n| Zona | Provincia | Candidatos |\n| --- | --- | --- |\n")
        for zid, t, p, d in sorted(ambiguas, key=lambda x: (x[2], x[1])):
            cands = "; ".join(f"«{tt}»: {', '.join(rs)}" for tt, rs in d)
            f.write(f"| {t} | {pn[p]} | {cands} |\n")
        f.write("\n## Vinculadas con alguna parte ambigua\n\n| Zona | Provincia | Parte sin resolver |\n| --- | --- | --- |\n")
        for zid, t, p, d in sorted(parciales, key=lambda x: (x[2], x[1])):
            cands = "; ".join(f"«{tt}»: {', '.join(rs)}" for tt, rs in d)
            f.write(f"| {t} | {pn[p]} | {cands} |\n")
        f.write(f"\n## Descartados por distancia (más de {LEJOS_KM} km del resto de la zona)\n\n| Zona | Provincia | Parte | Lugar descartado | km |\n| --- | --- | --- | --- | --- |\n")
        for zid, t, p, tt, lugar, d in sorted(descartados, key=lambda x: (x[2], x[1])):
            f.write(f"| {t} | {pn[p]} | «{tt}» | {lugar} | {d} |\n")
        f.write("\n## Sin vincular\n\n| Zona | Provincia |\n| --- | --- |\n")
        for zid, t, p in sorted(sin, key=lambda x: (x[2], x[1])):
            f.write(f"| {t} | {pn[p]} |\n")
    print(f"Vinculadas {len(vinculos)}/{total} · ambiguas {len(ambiguas)} · sin vincular {len(sin)} · descartados por distancia {len(descartados)}")
    if sin_enlazar:
        print(f"AVISO: {len(sin_enlazar)} pueblos nombrados en un título sin enlazar (fuentes/ngmep/informe.md)")


if __name__ == "__main__":
    main()
