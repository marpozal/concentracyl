#!/usr/bin/env python3
"""Lee los sumarios del BOCyL publicados desde la última vez y rehace los enlaces.

Pide solo el sumario de cada día (bocyl.jcyl.es/boletin.do), que su robots.txt permite.
Lo nuevo se añade a fuentes/boletines/bocyl-diario.csv y data/bocyl.json guarda hasta qué
boletín se ha leído. Las disposiciones que nombran a personas no se guardan (el repositorio
es público). Si un día no se puede leer, se para ahí y se vuelve a intentar al día siguiente:
la fecha de lectura nunca salta por encima de un día sin leer.
"""
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anonimizar import titulo_publicable  # noqa: E402
from boletines import BOCYL_SUM, CAMPOS, CARPETA, PAUSA, RAIZ, leer, sumario_bocyl  # noqa: E402

ESTADO = os.path.join(RAIZ, "data", "bocyl.json")
ENLACES = os.path.join(RAIZ, "data", "boletines.json")
DIARIO = os.path.join(CARPETA, "bocyl-diario.csv")
MAX_PERDIDOS = 20  # enlaces que pueden desaparecer de un día para otro (zonas que cambian de nombre)
MAX_SIN_LEER = 10  # días seguidos sin ningún boletín: algo ha cambiado en la web del BOCyL
# Actos dirigidos a alguien concreto: ni se guardan ni se enlazan
PARTICULAR = re.compile(r"(?i)^\W*notificaci|\brecursos?\b|\badjudica|\bexpedientes? sancionador|\bherederos?\b|\binterpuest|\ba nombre de\b|\binstancia de\b")


def publicable(titulo):
    """False si el título nombra o puede nombrar a una persona. Ante la duda, fuera."""
    return titulo_publicable(titulo) == titulo and not PARTICULAR.search(titulo)


def leer_nuevos(desde, hoy, bajar=leer, pausa=PAUSA):
    """Sumarios de los días laborables posteriores a «desde», hasta hoy.
    Devuelve (filas, último día leído, error o None)."""
    filas, ultimo, d = [], desde, desde + dt.timedelta(days=1)
    while d <= hoy:
        if d.weekday() < 5:
            raw = bajar(BOCYL_SUM.format(d))
            if raw is None:
                return filas, ultimo, f"no se ha podido leer el sumario del {d}"
            nuevas, total = sumario_bocyl(raw, d)
            if nuevas is not None:  # None: festivo, o el boletín de hoy aún no ha salido
                if not total:
                    return filas, ultimo, f"el sumario del {d} no tiene el formato de siempre"
                filas.extend(f for f in nuevas if publicable(f["titulo"]))
                ultimo = d
            time.sleep(pausa)
        d += dt.timedelta(days=1)
    if (hoy - ultimo).days > MAX_SIN_LEER:
        return filas, ultimo, f"no hay boletines desde el {ultimo}"
    return filas, ultimo, None


def enlaces():
    with open(ENLACES, encoding="utf-8") as f:
        return sum(len(v) for v in json.load(f)["zonas"].values())


def main():
    with open(ESTADO, encoding="utf-8") as f:
        desde = dt.date.fromisoformat(json.load(f)["hasta"])
    filas, ultimo, error = leer_nuevos(desde, dt.date.today())
    copia = {}
    for ruta in (DIARIO, ENLACES):
        if os.path.exists(ruta):
            with open(ruta, "rb") as f:
                copia[ruta] = f.read()
    antes = enlaces()
    if filas:
        nuevo = DIARIO not in copia
        with open(DIARIO, "a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=CAMPOS)
            if nuevo:
                w.writeheader()
            w.writerows(filas)
    try:  # se rehacen siempre: también cambian cuando el portal añade zonas
        subprocess.run([sys.executable, os.path.join(RAIZ, "scripts", "enlazar_boletines.py")], check=True)
        ahora = enlaces()
        if ahora < antes - MAX_PERDIDOS:
            raise ValueError(f"se perderían {antes - ahora} enlaces")
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        for ruta in (DIARIO, ENLACES):
            if ruta in copia:
                with open(ruta, "wb") as f:
                    f.write(copia[ruta])
            elif os.path.exists(ruta):
                os.remove(ruta)
        sys.exit(f"ERROR: se mantienen los enlaces anteriores. {e}")
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump({"hasta": ultimo.isoformat()}, f)
    print(f"BOCyL leído hasta el {ultimo}: {len(filas)} disposiciones nuevas, {ahora - antes:+d} enlaces")
    with open(ENLACES, encoding="utf-8") as f:
        enlazadas = {x[2] for v in json.load(f)["zonas"].values() for x in v}
    for x in filas:  # no es un fallo: puede hablar de varias zonas o de una que aún no está en el portal
        if x["id"] not in enlazadas:
            print(f"::warning::Disposición nueva sin zona: {x['id']} · {x['titulo'][:200]}")
    if error:
        sys.exit("ERROR: " + error)


if __name__ == "__main__":
    main()
