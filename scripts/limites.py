#!/usr/bin/env python3
"""Términos municipales de Castilla y León para el mapa municipal (issue 8).

Fuente: IGN, servicio WFS INSPIRE de Unidades Administrativas (BDDAE), con
licencia CC BY 4.0. El portal de datos abiertos de la Junta tiene los mismos
límites, pero su robots.txt no deja descargarlos con programas.

Salidas:
  data/municipios-dibujo.json   trazos SVG simplificados, uno por municipio
  fuentes/limites/municipios.csv   código INE, nombre y superficie (ha)

Uso: python3 scripts/limites.py   (necesita shapely y pyproj)
"""
import csv, json, math, os, sys, time, urllib.parse, urllib.request
from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform
from pyproj import Geod

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WFS = "https://www.ign.es/wfs-inspire/unidades-administrativas"
BBOX = "39.8,-7.2,43.3,-1.5,urn:ogc:def:crs:EPSG::4258"  # lat, lon (orden de EPSG:4258)
CYL = {"05", "09", "24", "34", "37", "40", "42", "47", "49"}
ANCHO, LAT0 = 640, 41.7
TOLERANCIA = 0.3  # en píxeles del dibujo


def pagina(inicio, n=200):
    q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typenames": "au:AdministrativeUnit",
         "outputFormat": "application/geo+json", "bbox": BBOX, "count": n, "startIndex": inicio}
    req = urllib.request.Request(WFS + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "concentracyl (datos abiertos)"})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except Exception as e:  # el servicio a veces corta: se reintenta
            print(f"  reintento {i + 1} en {inicio}: {e}", flush=True)
            time.sleep(10 * (i + 1))
    sys.exit(f"ERROR: el WFS del IGN no responde (página {inicio})")


def texto(v):
    """El nombre viene anidado (GeographicalName → spelling → text) según la versión."""
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        for k in ("text", "spelling", "GeographicalName", "SpellingOfName"):
            if k in v and texto(v[k]):
                return texto(v[k])
        for x in v.values():
            if texto(x):
                return texto(x)
    if isinstance(v, list):
        for x in v:
            if texto(x):
                return texto(x)
    return ""


def lonlat(g):
    """El GeoJSON del WFS 2.0 puede venir en orden lat, lon: en CyL la latitud es > 0 y la longitud < 0."""
    x, y = g.representative_point().coords[0]
    return transform(lambda a, b, z=None: (b, a), g) if x > 0 else g


def main():
    municipios, inicio = {}, 0
    while True:
        fc = pagina(inicio)
        fs = fc.get("features", [])
        if inicio == 0 and fs:
            print("Ejemplo:", json.dumps({**fs[0], "geometry": None}, ensure_ascii=False)[:1500], flush=True)
        for f in fs:
            p = f.get("properties") or {}
            cod = str(p.get("nationalCode") or str(f.get("id", "")).rsplit("_", 1)[-1])
            # 34 07 PP MMMMM: España, Castilla y León, provincia, código INE del municipio
            if len(cod) != 11 or cod[2:4] != "07" or cod[4:6] not in CYL:
                continue
            nombre = texto(p.get("name")) or cod[6:]
            municipios[cod[6:]] = (nombre, lonlat(shape(f["geometry"])))
        print(f"{inicio + len(fs)} unidades leídas, {len(municipios)} municipios de CyL", flush=True)
        if len(fs) < 200:
            break
        inicio += 200
        time.sleep(1)
    if len(municipios) < 2200:
        sys.exit(f"ERROR: solo {len(municipios)} municipios; Castilla y León tiene 2.248")

    geod = Geod(ellps="GRS80")
    k = math.cos(math.radians(LAT0))
    todos = unary_union([g for _, g in municipios.values()])
    x0, y0, x1, y1 = todos.bounds
    esc = ANCHO / ((x1 - x0) * k)
    alto = round((y1 - y0) * esc)
    proy = lambda g: transform(lambda a, b, z=None: ((a - x0) * k * esc, (y1 - b) * esc), g)

    def trazo(g):
        g = proy(g).simplify(TOLERANCIA, preserve_topology=True)
        partes = getattr(g, "geoms", [g])
        d = []
        for p in partes:
            for anillo in [p.exterior, *p.interiors]:
                pts = list(anillo.coords)[:-1]
                if len(pts) >= 3:
                    d.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z")
        return "".join(d)

    filas, dib = [], []
    for cod in sorted(municipios):
        nombre, g = municipios[cod]
        ha = abs(geod.geometry_area_perimeter(g)[0]) / 10000
        filas.append({"codmun": cod, "nombre": nombre, "ha": round(ha, 1)})
        c = proy(g).representative_point()
        dib.append({"id": cod, "nombre": nombre, "ha": round(ha), "cx": round(c.x, 1), "cy": round(c.y, 1), "d": trazo(g)})
    provincias = [{"id": p, "d": trazo(unary_union([g for c, (_, g) in municipios.items() if c[:2] == p]))} for p in sorted(CYL)]
    os.makedirs(os.path.join(RAIZ, "fuentes", "limites"), exist_ok=True)
    with open(os.path.join(RAIZ, "fuentes", "limites", "municipios.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["codmun", "nombre", "ha"])
        w.writeheader()
        w.writerows(filas)
    json.dump({"fuente": "IGN, Unidades Administrativas (WFS INSPIRE, BDDAE), CC BY 4.0", "w": ANCHO, "h": alto,
               "municipios": dib, "provincias": provincias},
              open(os.path.join(RAIZ, "data", "municipios-dibujo.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{len(dib)} municipios · {os.path.getsize(os.path.join(RAIZ, 'data', 'municipios-dibujo.json')) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
