"""BOP de León (bop.dipuleon.es), boletines anteriores a 2025: resultados del
buscador para «concentración parcelaria». Respeta el robots.txt y pausa entre
páginas.

Los extractos traen a veces nombres de personas (subastas, notificaciones): no
se guardan en el repositorio. Este paso los deja en una carpeta temporal
(SALIDA_TMP) y el flujo los sube como artefacto de un día, solo para afinar
la lectura; lo que se publica sale de bop_leon_cruce.py y es solo zona ↔ municipio.
"""
import html, http.cookiejar, json, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boletines import UA, permitido  # noqa: E402

BASE = "https://bop.dipuleon.es"
BUSCA = BASE + "/publica/boletines-anteriores/resultados-bop-anteriores/"
PAGINA = BUSCA + "index.html?reloaded&page={}"
SALIDA_TMP = os.environ.get("SALIDA_TMP", "/tmp/bop-leon/resultados.jsonl")
TERMINOS = ["concentración parcelaria", "concentracion parcelaria"]


def limpio(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def items(h):
    for li in re.findall(r'(?is)<li class="elementoListado.*?</li>', h):
        a = re.search(r'href="([^"]+)"', li)
        t = re.search(r'(?is)<h3[^>]*>(.*?)</h3>', li)
        hl = re.search(r'(?is)<div class="highlight">(.*?)</div>', li)
        if not a:
            continue
        f = re.search(r"_(\d{4})(\d{2})(\d{2})\.pdf", a.group(1))
        yield {"pdf": urllib.parse.urljoin(BASE, a.group(1)), "titulo": limpio(t.group(1)) if t else "",
               "fecha": "-".join(f.groups()) if f else "", "extracto": limpio(hl.group(1)) if hl else ""}


def main():
    os.makedirs(os.path.dirname(SALIDA_TMP), exist_ok=True)
    if not permitido(BUSCA):
        raise SystemExit("robots.txt no permite el buscador")
    vistos = set()
    with open(SALIDA_TMP, "w", encoding="utf-8") as out:
        for termino in TERMINOS:
            op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            op.addheaders = [("User-Agent", UA)]
            datos = urllib.parse.urlencode({"busqueda": termino, "fechaDesde": "", "fechaHasta": "", "BusquedaInicial": ""}).encode()
            h = op.open(BUSCA, data=datos, timeout=120).read().decode("utf-8", "replace")
            total = int((re.search(r'class="totalPages" value="(\d+)"', h) or [0, "1"])[1])
            print(f"«{termino}»: {total} páginas", flush=True)
            for p in range(1, total + 1):
                if p > 1:
                    time.sleep(1.5)
                    for intento in range(4):
                        try:
                            h = op.open(PAGINA.format(p), timeout=120).read().decode("utf-8", "replace")
                            break
                        except Exception as e:
                            print(f"página {p}: {e}", flush=True)
                            time.sleep(20 * (intento + 1))
                    else:
                        continue
                n = 0
                for it in items(h):
                    clave = (it["pdf"], it["extracto"][:80])
                    if clave in vistos:
                        continue
                    vistos.add(clave)
                    out.write(json.dumps(it, ensure_ascii=False) + "\n")
                    n += 1
                if p % 20 == 0 or n == 0:
                    print(f"  página {p}/{total}: {n} nuevos, {len(vistos)} en total", flush=True)
    print(f"Resultados: {len(vistos)}")


if __name__ == "__main__":
    main()
