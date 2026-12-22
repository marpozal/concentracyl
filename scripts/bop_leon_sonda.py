"""Sonda: cómo busca el BOP de León (bop.dipuleon.es). Respeta el robots.txt.
Solo imprime los formularios de búsqueda; no guarda nada."""
import re, sys, urllib.parse
sys.path.insert(0, "scripts")
from boletines import leer, permitido

for url in ["https://bop.dipuleon.es/publica/buscador-anuncios/", "https://bop.dipuleon.es/publica/boletines-anteriores/"]:
    print("==", url, permitido(url))
    h = (leer(url) or b"").decode("utf-8", "replace")
    for f in re.findall(r"(?is)<form.*?</form>", h):
        print(re.sub(r"\s+", " ", f)[:3000])
    for s in re.findall(r'(?is)<script[^>]*src="([^"]+)"', h)[:20]:
        print("script", s)
    for a in sorted(set(re.findall(r'(?i)(?:action|data-url|url)\s*[:=]\s*["\']([^"\']+)', h)))[:40]:
        print("url", a)
