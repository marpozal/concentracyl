"""Quita los nombres de personas de los textos que se publican (regla de Alberto:
no puede salir ningún nombre de persona, sea particular, contratista o cargo).

  quitar_nombres(texto)  →  el texto con «[persona]» donde iba un nombre.
  sin_firmas(texto)      →  el texto cortado antes de la fórmula final
                            («Así lo dispongo…», «Dado en…»), que lleva las firmas.
"""
import re

# Una palabra de nombre propio: «Juan», «Berná», «Martín-Blázquez», «CALVO».
_P = r"(?:[A-ZÁÉÍÓÚÜÑ]\.ª?|Mª|[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ'’-]+|[A-ZÁÉÍÓÚÜÑ]{2,}(?:-[A-ZÁÉÍÓÚÜÑ]{2,})?)"
NOMBRE = _P + r"(?:\s+(?:(?:de|del|de\s+la|de\s+los|de\s+las|y|i)\s+)?" + _P + r"){0,5}"
# «D.», «Dña.», «Sr.», «don», «doña»… pero no «Valencia de Don Juan» ni «Vega de Doña Olimpa».
HONOR = r"(?:\b(?:D\.ª?|Dª|Dña\.?|Dñª|Sr\.|Sra\.|Sres\.|Excmo\.|Excma\.|Ilmo\.|Ilma\.)|\b(?:don|doña)\b|(?<![Dd]e\s)\b(?:Don|Doña|DON|DOÑA)\b)"
CON_HONOR = re.compile(HONOR + r"\s*" + NOMBRE)
# «El Ministro de Agricultura, Nombre Apellido» / «La Consejera, …» (firmas).
# Palabras de organismos que siguen a una coma y no son nombres («…de Agricultura, Ganadería y Montes»).
_ORGANISMO = r"(?!(?:Ganader|Agricultur|Montes|Desarrollo|Medio|Pesca|Alimentaci|Fomento|Hacienda|Econom|Industria|Comercio|Turismo|Presidencia|Administraci|Cultura|Educaci|Sanidad|Bienestar|Familia|Empleo|Interior|Justicia|Obras|Transportes|Vivienda|Ordenaci|Infraestructura|Estructuras|Reforma|Producci|Calidad|Sostenibilidad|Prevenci|Pol[ií]tica|Mejora|Regad|Riego|Servicio|Secci[oó]n|Direcci[oó]n|Consejer[ií]a|Junta|Castilla|Le[oó]n|Comunidad|Diputaci|Ayuntamiento)\w*)"
CARGO = re.compile(r"(?i:\b(?:el|la)\s+)?(?:\b(?:Ministr[oa]|Consejer[oa]|Director[a]?|Secretari[oa]|Subsecretari[oa]|Jef[ea]|President[ea]|Alcalde(?:sa)?|Delegad[oa]|Ingenier[oa]|Gerente|Interventor[a]?|Notari[oa]|Registrador[a]?|Instructor[a]?)\b)([^.;\n]{0,80}?),\s*" + _ORGANISMO + NOMBRE)
JEFES = re.compile(r"(?i)\b(?:francisco\s+franco|juan\s+carlos(?:\s+r\.?)?|felipe\s+r\.?)\b")
FIRMAS = re.compile(r"(?i)propietari\w*\s+\d|\bn\.?\s*º\s+finca|\brelaci[oó]n\s+de\s+(?:propietari|titulares|interesad)|\bas[ií]\s+lo\s+(?:dispongo|acuerdo|mando)|\bdado\s+en\s+(?:madrid|valladolid|le[oó]n|burgos)|\bpor\s+(?:delegaci[oó]n|orden)\s*,?\s*el\b")


def quitar_nombres(t):
    if not t:
        return t
    t = CON_HONOR.sub("[persona]", t)
    t = re.sub(r"\b(?:Fco|FCO|Fdez)\.\s*" + NOMBRE, "[persona]", t)  # «Fco. Nombre Apellido»
    t = re.sub(r"\b((?i:fdo)\.?|(?i:firmado))\s*:?\s*" + NOMBRE, r"\1: [persona]", t)
    t = CARGO.sub(lambda m: m.group(0)[:m.start(1) - m.start(0)] + m.group(1) + ", [persona]", t)
    t = JEFES.sub("[persona]", t)
    # «El Ministro de Agricultura. NOMBRE APELLIDO» (sin coma, con ruido del OCR).
    t = re.sub(r"(\b(?:Ministr[oa]|Consejer[oa]|Director[a]?|Secretari[oa]|Subsecretari[oa]|Jef[ea]|President[ea]|Alcalde(?:sa)?|Delegad[oa])\b(?:\s+(?:de|del|la|el|y)?\s*[A-ZÁÉÍÓÚÑa-záéíóúñ]\S*){0,4}?)"
               r"[^A-ZÁÉÍÓÚÑ\n]{0,15}?\s*((?:[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ'’\\-]{2,}[\s.,]*){2,5})", r"\1 [persona] ", t)
    # «Ministro de Agricultura, Nombre Apellido-Apellido» con el OCR roto.
    t = re.sub(r"(\bMinistr\w*\s+de\s+Agricultur\w*)[\s,.:;]{1,4}(?:a\s*\.\s*)?(?:[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚáéíóúñÑ'’-]+\s*){2,4}", r"\1, [persona] ", t)
    # Lo que queda del nombre en mayúsculas tras la firma («[persona], NOMBRE APELLIDO»).
    t = re.sub(r"(\[persona\])[\s.,:;]+(?:[A-ZÁÉÍÓÚÜÑ]{2,}(?:-[A-ZÁÉÍÓÚÜÑ]{2,})?[\s.,]*){1,6}", r"\1 ", t)
    # Apellidos que quedan sueltos tras un nombre largo («[persona] Apellido Apellido»).
    t = re.sub(r"\[persona\](?:\s+(?:de\s+|del\s+|y\s+)?[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ'’-]+){1,4}", "[persona]", t)
    t = re.sub(r"(?:\[persona\][\s,.]*){2,}", "[persona] ", t)
    return t


# Del contexto de las citas del BOE antiguo (OCR en minúsculas, donde un nombre no se
# distingue de otra palabra) solo se guarda si la página habla de «utilidad pública».
MARCA = "utilidad publica"
MINUSCULAS = re.compile(r"\b(?:don|dona|doña|d\.)\s+(?!(?:juan|diego|sancho|gomez|alvaro|guillen|luis|olimpa|mencia|santos|maria)\s*$)[a-záéíóúñ]+.*$")


def marca(contexto):
    return MARCA if MARCA in (contexto or "") else ""


# «…se adjudican las obras … a «Fulano y Cía»»: el adjudicatario puede llevar nombre de persona.
ADJUDICATARIO = re.compile(r"\ba\s+(?:la\s+empresa\s+)?[«\"“][^»\"”]*[»\"”]")
_ZONA = re.compile(r"\bzonas?\s+(?:de|del|denominada)\s[^,;]{2,90}?\((?:Ávila|Avila|Burgos|León|Leon|Palencia|Salamanca|Segovia|Soria|Valladolid|Zamora)\)", re.I)


def titulo_publicable(t):
    """El título de una disposición sin nadie dentro. Si nombra a un particular o es
    una notificación, se queda en quién la firma y la zona: el resto no hace falta."""
    n = quitar_nombres(t or "")
    if re.search(r"(?i)\badjudica", n):
        n = ADJUDICATARIO.sub("a [persona]", n)
    if "[persona]" in n or re.match(r"(?i)\W*notificaci", n):
        zonas = "; ".join(dict.fromkeys(m.group(0) for m in _ZONA.finditer(n)))
        n = re.split(r"[,;:]|\sa\s", n, maxsplit=1)[0].strip() + ", a [persona]" + (f", sobre la {zonas}" if zonas else "")
    return n


def sin_firmas(t):
    if not t:
        return t
    m = FIRMAS.search(t)
    return quitar_nombres(t[:m.start()] if m else t)


# La fórmula final de un decreto y las firmas, aunque el OCR las traiga con espacios
# dentro («FR ANCO», «M1nlStro»): se busca sobre el texto sin espacios ni signos.
CIERRE = re.compile(r"asilod[il1i]sp|d[ao0]d[ao0]en(?:ma|sa|va|la|bar)|mil?novec|dosmil(?!hec)|m[il1]n[il1]?[il1s]?s?tr[oq0]d?e?a?g|pres[a-z]{1,3}[ei]n?tedelaj|"
                    r"fdo|persona|franc[il1]s|ambrona|garciabaxter|decret[oe0]\d")
MARGEN = 200  # lo que se conserva tras el último lugar nombrado


def solo_perimetro(t, lugares=()):
    """El texto del perímetro hasta poco después del último lugar que nombra,
    y siempre antes de la fórmula final del decreto, que lleva las firmas."""
    if not t:
        return t
    fin = max([0] + [t.rfind(x["texto"]) + len(x["texto"]) for x in lugares if x.get("texto") and x["texto"] in t])
    plano, pos = [], []
    for i, l in enumerate(t[fin:].lower()):
        l = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u"}.get(l, l)
        if l.isascii() and l.isalnum():
            plano.append(l)
            pos.append(fin + i)
    m = CIERRE.search("".join(plano))
    corte = min(pos[m.start()] if m else len(t), fin + (MARGEN if fin else 2 * MARGEN))
    return quitar_nombres(t[:corte]).rstrip(" ,.;:-«\"")


# Lo que se guarda en el repositorio (que es público). Los textos completos
# (cachés *-textos.jsonl.gz, páginas OCR del BOE antiguo) no se guardan: .gitignore.
import csv, glob, io, json, os  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _jsonl(ruta):
    filas, cambio = [], False
    for l in open(ruta, encoding="utf-8"):
        x = json.loads(l)
        antes = json.dumps(x, ensure_ascii=False)
        if "perimetro" in x:
            x["perimetro"] = solo_perimetro(sin_firmas(x["perimetro"]), x.get("lugares") or ())
        if "titulo" in x:
            x["titulo"] = quitar_nombres(x["titulo"])
        for m in x.get("memorias", []):  # inventario: el principio de cada memoria
            m.pop("muestra", None)
        cambio |= json.dumps(x, ensure_ascii=False) != antes
        filas.append(x)
    if cambio:
        with open(ruta, "w", encoding="utf-8") as f:
            for x in filas:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    return cambio


def _csv(ruta):
    with open(ruta, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        campos, filas = r.fieldnames, list(r)
    cambio = False
    for x in filas:
        for k, limpiar in (("titulo", titulo_publicable), ("contexto", marca), ("zona", lambda z: JEFES.sub("[persona]", MINUSCULAS.sub("[persona]", z)))):
            if x.get(k):
                n = limpiar(x[k])
                cambio |= n != x[k]
                x[k] = n
    if cambio:
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            w.writerows(filas)
    return cambio


def main():
    tocados = []
    for ruta in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "decretos", "*.jsonl")) + glob.glob(os.path.join(RAIZ, "fuentes", "documentos", "*.jsonl"))):
        if _jsonl(ruta):
            tocados.append(ruta)
    for ruta in sorted(glob.glob(os.path.join(RAIZ, "fuentes", "boletines", "*.csv"))):
        if _csv(ruta):
            tocados.append(ruta)
    print(f"Nombres de personas quitados en {len(tocados)} archivos")


if __name__ == "__main__":
    main()
