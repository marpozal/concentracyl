"""Municipios de una zona según su memoria (transparencia.jcyl.es).

Para las zonas que aún no tienen el municipio contrastado con un decreto o un
plano, lee las memorias en PDF que la Junta publica en su portal de
transparencia (estudio técnico previo, bases, acuerdo…) y busca la frase que
sitúa la zona: «La zona de X comprende parte del término municipal de Y».

La lista de PDF sale del inventario de la rama buscador/4-pdf
(fuentes/documentos/inventario-*.jsonl). Respeta el robots.txt.

  python3 scripts/memorias.py            descarga lo que falte y extrae
  python3 scripts/memorias.py --local    solo extrae, con los textos ya guardados
"""
import glob, gzip, json, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decretos as D  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
INVENTARIO = os.path.join(RAIZ, "fuentes", "documentos", "inventario-*.jsonl")
SALIDA = os.path.join(RAIZ, "fuentes", "decretos", "memorias.jsonl")
TEXTOS = os.path.join(RAIZ, "fuentes", "decretos", "memorias-textos.jsonl.gz")
# Orden de lectura: primero las fases que describen la zona.
ORDEN = ["ETP", "BPR", "BDF", "ACU", "PRY", "EIA", "MAM", "DUP", "DIA", "IIA", "TOM", "SOM", "DEM", "TIT"]
MAX_PDF = 6  # por zona
FASE_DOC = re.compile(r"_([A-Z]{3})_")

# La frase que sitúa la zona.
SITUA = re.compile(r"(?i)(?:comprend|abarc|afect|inclu|integr|situad|ubicad|localizad|enclavad|se\s+encuentra|est[aá]\s+formad|constitu|form(?:a|ada|ado)\s+por|ocupa|se\s+extiende)")
VECINOS = re.compile(r"(?:Norte|Sur|Este|Oeste|Saliente|Poniente|NORTE|SUR|ESTE|OESTE)\s*[:.,;–-]|(?i:\blinda|\blimit|colind|l[ií]mitrofe|vecin|rodead|confront)")
# Lo que se dice del término de un municipio y no de la zona.
NO_ZONA = re.compile(r"(?i)\b(?:observad|homogeneidad|depositad|consulta|documentaci|edificaci|caseta|cuenca|escorrent|tributari|comarca|propietarios|concentraciones\s+parcelarias\s+de|anterior|ya\s+concentrad)|\b(?:capital|partido\s+judicial|diputaci|comarca\s+de|mancomunidad|pertenece\s+a\s+la\s+provincia|habitantes|poblaci[oó]n|censo|distancia|kil[oó]metros?\s+de)\b")
SUJETO = re.compile(r"(?i)(?:\bzona\b|per[ií]metro|concentraci\S{1,3}n(?:\s+parcelaria)?|utilidad\s+p\S{1,2}blica)[^.;]{0,90}?" + SITUA.pattern[4:] + r"|(?:se\s+debe\s+referir|coincide\s+con|se\s+refiere\s+a|se\s+corresponde\s+con)")
# Caminos, vías pecuarias, canales…: su recorrido no es el perímetro.
OBRAS = re.compile(r"(?i)\b(?:recorrido|colada|ca\S{1,2}ada|vereda|cordel|canal\s+(?!de\s+concentr)|acequia|camino|carretera|arroyo|r[ií]o\s|cauce|tuber|red\s+de|polígonos?\s+\d|anchura|edificaci)")
PROVINCIAS = {"avila", "burgos", "leon", "palencia", "salamanca", "segovia", "soria", "valladolid", "zamora"}


def objetivo():
    d = json.load(open(os.path.join(RAIZ, "data", "zonas.json"), encoding="utf-8"))
    c = {k: i for i, k in enumerate(d["cols"])}
    v = json.load(open(os.path.join(RAIZ, "data", "vinculos.json"), encoding="utf-8"))["zonas"]
    out = {}
    for z in d["zonas"]:
        zid = z[c["id"]]
        if z[c["fase"]] < 1:
            continue
        if any(l["nivel"] == "plano" or (l["nivel"] == "oficial" and not l.get("nota", "").startswith("memoria"))
               for l in v.get(zid, [])):
            continue
        out[zid] = (z[c["titulo"]], z[c["prov"]])
    return out


def pdfs():
    out = {}
    for f in sorted(glob.glob(INVENTARIO)):
        for l in open(f, encoding="utf-8"):
            r = json.loads(l)
            m = [t["url"] for t in r["transparencia"] if re.search(r"(?i)_MEM_|memoria", t["url"].rsplit("/", 1)[-1])]
            m.sort(key=lambda u: (ORDEN.index(FASE_DOC.search(u).group(1)) if FASE_DOC.search(u) and FASE_DOC.search(u).group(1) in ORDEN else 99, u))
            if m:
                out[r["zona"]] = m[:MAX_PDF]
    return out


def extraer(t, titulo, prov, indice, municipios, nombres):
    """La primera frase que sitúa la zona en uno o varios términos municipales."""
    nombre = re.sub(r"\s*\(.*$", "", titulo)
    # Solo el principio: lo que sigue suele ser la lista de propietarios o el clima.
    t = t[:60000]
    for m in D.CLAVE.finditer(t):
        clave = m.group(1).lower()
        if clave.startswith(("pueblo", "localidad", "parte del")):
            continue
        ini = max(t.rfind(".", 0, m.start()), t.rfind(";", 0, m.start()), m.start() - 250) + 1
        antes = t[ini:m.start()]
        # «Canal Bajo del Bierzo»: lo que es parte del nombre de la zona no cuenta.
        sin_nombre = re.sub(r"(?i)\b(?:" + "|".join(re.escape(w) for w in re.findall(r"\w{4,}", nombre)) + r")\b", " ", antes) if re.findall(r"\w{4,}", nombre) else antes
        if VECINOS.search(antes) or NO_ZONA.search(sin_nombre) or OBRAS.search(sin_nombre):
            continue
        # De quién se habla: la zona, su perímetro o la concentración, y el verbo que la sitúa cerca.
        suj = SUJETO.search(antes)
        if not suj:
            continue
        trozo = t[m.end():m.end() + 400]
        fin = re.search(r"\.\s+[A-ZÁÉÍÓÚ]|;|\(\s*(?:Burgos|Le[oó]n|Soria|Zamora|Palencia|Valladolid|Salamanca|Segovia|[AÁ]vila)\s*\)", trozo)
        trozo = trozo[:fin.start()] if fin else trozo
        lim = D.LIMITES.search(trozo) or VECINOS.search(trozo)
        trozo = trozo[:lim.start()] if lim else trozo
        # Toda la frase desde la zona: puede citar varios términos y pueblos.
        lug = D.lugares(antes[suj.start():] + " " + m.group(0) + trozo, nombre, prov, indice, municipios, nombres[prov])
        lug = [x for x in lug if x.get("codmun") and x["codmun"][:2] == prov
               and not (D.norm(x["nombre"]) in PROVINCIAS and D.norm(x["nombre"]) not in D.norm(nombre)
                        and not re.search(re.escape(x["texto"]) + r"\s*,\s*[A-ZÁÉÍÓÚ]", trozo))]
        if lug:
            return (antes[suj.start():].strip() + " " + m.group(0) + trozo.strip()).strip(), lug
    return "", []


def main():
    local = "--local" in sys.argv
    municipios, indice = D.cargar_indice()
    nombres = {}
    for (p, k) in indice:
        nombres.setdefault(p, []).append(k)
    textos = {}
    if os.path.exists(TEXTOS):
        for l in gzip.open(TEXTOS, "rt", encoding="utf-8"):
            x = json.loads(l)
            textos[x["url"]] = x["texto"]
    obj, docs = objetivo(), pdfs()
    zonas = sorted(z for z in obj if z in docs)
    print(f"Zonas sin contrastar con memoria en transparencia: {len(zonas)}", flush=True)
    hallados = 0
    with open(SALIDA, "w", encoding="utf-8") as out:
        for n, zid in enumerate(zonas, 1):
            titulo, prov = obj[zid]
            for url in docs[zid]:
                if url not in textos:
                    if local:
                        continue
                    textos[url] = D.pdf_texto(urllib.parse.quote(url, safe=":/"))
                    with gzip.open(TEXTOS, "wt", encoding="utf-8") as g:
                        for u, tx in textos.items():
                            g.write(json.dumps({"url": u, "texto": tx}, ensure_ascii=False) + "\n")
                frase, lug = extraer(textos[url], titulo, prov, indice, municipios, nombres)
                if not lug:
                    continue
                fase = FASE_DOC.search(url)
                out.write(json.dumps({"zona": zid, "titulo_zona": titulo, "boletin": "Memoria", "id": "", "fecha": "",
                                      "documento": fase.group(1) if fase else "", "titulo": url.rsplit("/", 1)[-1],
                                      "url": urllib.parse.quote(url, safe=":/"), "caracteres": len(textos[url]),
                                      "estado": "ok", "clase": "memoria", "perimetro": frase, "lugares": lug},
                                     ensure_ascii=False) + "\n")
                hallados += 1
                print(f"{n}/{len(zonas)} {titulo}: {', '.join(x['nombre'] for x in lug)}  «{frase[-160:]}»", flush=True)
                break
            else:
                print(f"{n}/{len(zonas)} {titulo}: sin frase ({sum(1 for u in docs[zid] if textos.get(u))} de {len(docs[zid])} PDF con texto)", flush=True)
    print(f"Con municipio: {hallados} de {len(zonas)}")


if __name__ == "__main__":
    main()
