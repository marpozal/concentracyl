#!/usr/bin/env python3
"""Hectáreas de regadío de cada municipio y año: genera data/regadio.json.

Fuente: «Superficies de cultivos municipales», datos abiertos de la Junta de
Castilla y León (CC BY 4.0). Cambia una vez al año, así que solo se vuelve a leer
si el portal dice que lo ha modificado.

Se cruza por código INE, nunca por nombre: hasta 2021 el portal trae nombres
estropeados («5» por Ávila, «G5NES» por Gavilanes).

Uso: python3 scripts/regadio.py [--forzar]
Si los datos no superan las comprobaciones, no toca el archivo y termina con error.
"""
import json
import os
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

CONJUNTO = ("https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/"
            "superficies-de-cultivos-municipales")
SALIDA = os.path.join(os.path.dirname(__file__), "..", "data", "regadio.json")
PROV = {"AVILA": "05", "BURGOS": "09", "LEON": "24", "PALENCIA": "34", "SALAMANCA": "37",
        "SEGOVIA": "40", "SORIA": "42", "VALLADOLID": "47", "ZAMORA": "49"}
# Grupos del portal, en el orden en que se guarda el reparto del último año
GRUPOS = ["TIERRAS DE CULTIVO", "PRADOS Y PASTIZALES", "TERRENO FORESTAL", "OTRAS SUPERFICIES"]
MUNICIPIOS = 2248


def fallo(msg):
    sys.exit("ERROR: " + msg)


def leer(ruta="", **consulta):
    url = CONJUNTO + ruta + ("?" + urllib.parse.urlencode(consulta) if consulta else "")
    req = urllib.request.Request(url, headers={"User-Agent": "Concentra CyL (superficies de regadio)"})
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            if intento == 3:
                fallo(f"el portal no responde: {e}")
            time.sleep(5 * (intento + 1))


def provincia(nombre):
    limpio = unicodedata.normalize("NFD", nombre or "").encode("ascii", "ignore").decode().upper().strip()
    if limpio not in PROV:
        fallo(f"provincia desconocida: {nombre!r}")
    return PROV[limpio]


def main():
    modificado = leer()["metas"]["default"]["modified"][:10]
    try:
        with open(SALIDA, encoding="utf-8") as f:
            viejo = json.load(f)
    except FileNotFoundError:
        viejo = None
    if viejo and viejo["modificado"] == modificado and "--forzar" not in sys.argv:
        print(f"Sin cambios en el portal desde el {modificado}.")
        return

    anios = sorted(int(r["ano"]) for r in leer("/records", select="ano", group_by="ano", limit=100)["results"])
    if not anios or anios != list(range(anios[0], anios[-1] + 1)) or (viejo and not set(viejo["anios"]) <= set(anios)):
        fallo(f"faltan años: {anios}")

    serie, reparto, cultivo = {}, {}, {}
    for n, anio in enumerate(anios):
        filas = leer("/records", where=f"ano='{anio}'", limit=20000,
                     select="provincia,codigo_municipio,grupo_de_cultivo,sum(superficie_regadio) as r,sum(superficie_secano) as s",
                     group_by="provincia,codigo_municipio,grupo_de_cultivo")["results"]
        vistos, total = set(), 0
        for x in filas:
            cod = provincia(x["provincia"]) + "%03d" % int(x["codigo_municipio"])
            if x["grupo_de_cultivo"] not in GRUPOS:
                fallo(f"grupo de cultivo desconocido: {x['grupo_de_cultivo']!r}")
            r, s = round(x["r"] or 0), round(x["s"] or 0)
            vistos.add(cod)
            total += r
            serie.setdefault(cod, [None] * len(anios))
            serie[cod][n] = (serie[cod][n] or 0) + r
            if anio == anios[-1]:
                reparto.setdefault(cod, [0] * len(GRUPOS))[GRUPOS.index(x["grupo_de_cultivo"])] += r
                if x["grupo_de_cultivo"] == GRUPOS[0]:
                    cultivo[cod] = cultivo.get(cod, 0) + r + s
        if not MUNICIPIOS - 10 <= len(vistos) <= MUNICIPIOS or not 300_000 <= total <= 1_000_000:
            fallo(f"{anio}: {len(vistos)} municipios y {total} ha de regadío; no es lo esperado")
        print(anio, len(vistos), "municipios,", total, "ha de regadío")

    salida = {
        "fuente": "Junta de Castilla y León · Datos abiertos · Superficies de cultivos municipales (CC BY 4.0)",
        "nota": "municipios: código INE → [hectáreas de regadío de cada año, reparto del último año según «grupos», "
                "tierras de cultivo del último año en secano y regadío]. null: sin dato ese año.",
        "modificado": modificado, "anios": anios, "grupos": GRUPOS,
        "municipios": {c: [serie[c], reparto.get(c), cultivo.get(c)] for c in sorted(serie)},
    }
    with open(SALIDA, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, separators=(",", ":"))
    print(f"data/regadio.json: {len(serie)} municipios, {anios[0]}-{anios[-1]}, portal modificado el {modificado}")


if __name__ == "__main__":
    main()
