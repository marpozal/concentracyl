"""Sonda: estructura de los resultados y de la paginación del buscador del BOP de
León (boletines anteriores a 2025). Respeta el robots.txt. Solo imprime."""
import re, sys, urllib.parse, urllib.request
sys.path.insert(0, "scripts")
from boletines import UA, permitido

url = "https://bop.dipuleon.es/publica/boletines-anteriores/resultados-bop-anteriores/"
print(permitido(url))
c = {"busqueda": "concentración parcelaria", "fechaDesde": "2010-01-01", "fechaHasta": "2010-12-31", "BusquedaInicial": ""}
r = urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode(c).encode(), headers={"User-Agent": UA}), timeout=90).read().decode("utf-8", "replace")
i = r.find("Ir al detalle")
print(r[max(0, i - 2500):i + 400])
for m in re.finditer(r"(?is)<[^>]*(?:pagina|paginac|page|siguiente)[^>]*>", r):
    print("PAG", m.group(0)[:300])
print(re.findall(r"(?i)\d[\d.]*\s+Resultados", r))
