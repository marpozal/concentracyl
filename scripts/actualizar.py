#!/usr/bin/env python3
"""Descarga el conjunto «Concentración Parcelaria» del portal de datos abiertos
de la Junta de Castilla y León y genera data/zonas.json para la web.

Uso:
  python3 scripts/actualizar.py                 # descarga desde la API
  python3 scripts/actualizar.py --archivo X.json  # usa un archivo ya descargado

Si los datos no superan las comprobaciones, no toca data/zonas.json y termina
con error (GitHub Actions avisa por email).
"""
import json
import os
import sys
import urllib.request

URL = ("https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/"
       "concentracion-parcelaria/exports/json")
SALIDA = os.path.join(os.path.dirname(__file__), "..", "data", "zonas.json")
PROV = {"Ávila": "05", "Burgos": "09", "León": "24", "Palencia": "34", "Salamanca": "37",
        "Segovia": "40", "Soria": "42", "Valladolid": "47", "Zamora": "49"}
FASES = ["Solicitud", "Estudio Técnico Previo", "Declaración de Impacto Ambiental",
         "Declaración de Utilidad Pública de la C.P.", "Bases Provisionales", "Bases Definitivas",
         "Proyecto", "Acuerdo", "Toma de posesión provisional o definitiva de las fincas de reemplazo",
         "Finalizada"]
DOCS = ["Alegaciones", "Recurso", "La Encuesta de Aceptación Social"]
BASE = ("https://agriculturaganaderia.jcyl.es/web/jcyl/AgriculturaGanaderia/es/"
        "Plantilla100Detalle/1246464862173/CParcelaria/{id}/CParcelaria")
CAMPOS = ["titulo", "fechaaprobacioncparcelaria", "fasecparcelaria", "docapresentarcp", "fechafinplazo",
          "provincia", "superficie", "propietarios", "parcelas", "fincas", "identificador",
          "actualizacionmetadatos", "enlace_al_contenido"]


def descargar():
    req = urllib.request.Request(URL, headers={"User-Agent": "Concentra CyL (actualizacion diaria)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def fallo(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


CAMBIOS = os.path.join(os.path.dirname(__file__), "..", "data", "cambios.json")
VIGILAR = ["titulo", "fase", "fecha", "doc", "plazo", "sup", "prop", "parc", "fincas"]


def registrar_cambios(viejo, nuevo):
    """Compara los datos de ayer con los de hoy y añade las diferencias a data/cambios.json.

    Es el historial de la web: el portal solo da la foto del día, así que cada cambio
    (fase, plazo, cifras, zonas nuevas o retiradas) se guarda aquí con su fecha.
    """
    from datetime import datetime, timezone
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def por_id(d):
        c = d["cols"]
        return {str(r[c.index("id")]): dict(zip(c, r)) for r in d["zonas"]}

    a, b = por_id(viejo), por_id(nuevo)
    nuevos = []
    for i, z in b.items():
        if i not in a:
            nuevos.append({"f": hoy, "id": i, "t": "nueva", "a": z["titulo"]})
            continue
        for k in VIGILAR:
            if a[i].get(k) != z.get(k):
                nuevos.append({"f": hoy, "id": i, "t": k, "de": a[i].get(k), "a": z.get(k)})
    for i, z in a.items():
        if i not in b:
            nuevos.append({"f": hoy, "id": i, "t": "retirada", "de": z["titulo"]})
    if not nuevos:
        return
    try:
        with open(CAMBIOS, encoding="utf-8") as f:
            hist = json.load(f)
    except FileNotFoundError:
        hist = {"desde": hoy, "cambios": []}
    hist["cambios"].extend(nuevos)
    with open(CAMBIOS, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(nuevos)} cambios añadidos a data/cambios.json")


def main():
    if "--archivo" in sys.argv:
        with open(sys.argv[sys.argv.index("--archivo") + 1], encoding="utf-8") as f:
            datos = json.load(f)
    else:
        datos = descargar()

    if not isinstance(datos, list) or len(datos) < 2500:
        fallo(f"se esperaban más de 2.500 zonas y han llegado {len(datos) if isinstance(datos, list) else 'otra cosa'}")
    faltan = [c for c in CAMPOS if c not in datos[0]]
    if faltan:
        fallo("el portal ha cambiado los campos; faltan: " + ", ".join(faltan))

    filas, avisos = [], []
    for r in datos:
        t = (r.get("titulo") or "").strip()
        if r.get("provincia") not in PROV or r.get("fasecparcelaria") not in FASES or r.get("docapresentarcp") not in DOCS:
            avisos.append(t)
            continue
        excl = ""
        if (r.get("superficie") or 0) > 100000:  # superficie imposible (más que una comarca entera)
            excl += "s"
        if (r.get("fechaaprobacioncparcelaria") or "9999") < "1950":  # fecha imposible
            excl += "f"
        if "actualmente incluida" in t.lower():  # zona incluida en otra: no se suma dos veces
            excl += "d"
        enlace = r.get("enlace_al_contenido") or ""
        filas.append([t, PROV[r["provincia"]], FASES.index(r["fasecparcelaria"]), DOCS.index(r["docapresentarcp"]),
                      r.get("fechaaprobacioncparcelaria") or "", r.get("fechafinplazo"), r.get("superficie"),
                      r.get("propietarios"), r.get("parcelas"), r.get("fincas"), r.get("identificador"), excl,
                      r.get("actualizacionmetadatos") or "",
                      "" if enlace == BASE.format(id=r.get("identificador")) else enlace])
    if len(avisos) > 50:
        fallo(f"{len(avisos)} zonas con provincia, fase o documento desconocidos: el portal ha cambiado sus valores")

    filas.sort(key=lambda f: f[0].lower())
    salida = {
        "fuente": "Junta de Castilla y León · Datos abiertos · Concentración Parcelaria (CC BY 4.0)",
        "actualizado": max(f[12] for f in filas),
        "fases": FASES, "docs": DOCS,
        "cols": ["titulo", "prov", "fase", "doc", "fecha", "plazo", "sup", "prop", "parc", "fincas", "id", "excl", "act", "enlace"],
        "enlaceBase": BASE, "zonas": filas, "omitidas": avisos,
    }
    nuevo = json.dumps(salida, ensure_ascii=False, separators=(",", ":"))
    try:
        with open(SALIDA, encoding="utf-8") as f:
            viejo = f.read()
    except FileNotFoundError:
        viejo = ""
    if nuevo == viejo:
        print("Sin cambios en el portal.")
        return
    if viejo:
        registrar_cambios(json.loads(viejo), salida)
    with open(SALIDA, "w", encoding="utf-8") as f:
        f.write(nuevo)
    print(f"data/zonas.json actualizado: {len(filas)} zonas, última actualización del portal {salida['actualizado']}"
          + (f", {len(avisos)} omitidas" if avisos else ""))


if __name__ == "__main__":
    main()
