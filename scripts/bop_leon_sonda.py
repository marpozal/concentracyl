"""Sonda: qué devuelve el buscador del BOP de León (bop.dipuleon.es) para
«concentración parcelaria». Respeta el robots.txt. Solo imprime; no guarda nada."""
import html, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, "scripts")
from boletines import UA, leer, permitido

BASE = "https://bop.dipuleon.es"
for pagina, destino in [("/publica/buscador-anuncios/", "/publica/buscador-anuncios/resultados-anuncios/"),
                        ("/publica/boletines-anteriores/", "/publica/boletines-anteriores/resultados-bop-anteriores/")]:
    h = (leer(BASE + pagina) or b"").decode("utf-8", "replace")
    f = re.search(r"(?is)<form.*?</form>", h).group(0)
    campos = {}
    for i in re.findall(r"(?is)<(?:input|select|textarea)[^>]*>", f):
        n = re.search(r'name="([^"]+)"', i)
        v = re.search(r'value="([^"]*)"', i)
        t = re.search(r'type="([^"]+)"', i)
        if n:
            print("campo", n.group(1), t.group(1) if t else "", v.group(1) if v else "")
            if not t or t.group(1) not in ("checkbox", "radio", "submit"):
                campos.setdefault(n.group(1), v.group(1) if v else "")
    campos["busqueda"] = "concentración parcelaria"
    url = BASE + destino
    print("==", url, permitido(url), campos)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(campos).encode(), headers={"User-Agent": UA})
    try:
        r = urllib.request.urlopen(req, timeout=90).read().decode("utf-8", "replace")
    except Exception as e:
        print("fallo", e); continue
    texto = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", r))))
    m = re.search(r"(?i)(\d[\d.]*)\s+(?:resultados|anuncios|boletines)", texto)
    print("total", m.group(0) if m else "?", len(r))
    i = texto.lower().find("concentraci")
    print(texto[max(0, i - 500):i + 3000])
    for a in re.findall(r'href="([^"]+\.pdf[^"]*)"', r)[:10]:
        print("pdf", a)
    for a in re.findall(r'href="([^"]*(?:anuncio|detalle|ver)[^"]*)"', r, re.I)[:10]:
        print("enlace", a)
    time.sleep(2)
