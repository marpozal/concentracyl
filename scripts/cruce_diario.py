#!/usr/bin/env python3
"""Rehace el cruce de zonas y municipios después de bajar los datos del día.

Ejecuta vincular.py, que enlaza también las zonas nuevas o que han cambiado de
nombre, y comprueba el resultado antes de darlo por bueno. Si vincular.py falla
o demasiadas zonas pierden su municipio de golpe, deja los archivos como estaban
y termina con error: la web se publica con el cruce anterior.
"""
import json
import os
import subprocess
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ZONAS = os.path.join(RAIZ, "data", "zonas.json")
VINCULOS = os.path.join(RAIZ, "data", "vinculos.json")
INFORME = os.path.join(RAIZ, "fuentes", "ngmep", "informe.md")
MAX_PERDIDAS = 20  # zonas que siguen en el portal y se quedan sin municipio de un día para otro


def ids_del_portal():
    with open(ZONAS, encoding="utf-8") as f:
        d = json.load(f)
    c = d["cols"].index("id")
    return {str(z[c]) for z in d["zonas"]}


def perdidas(antes, ahora, portal):
    """Zonas que tenían municipio, siguen en el portal y ya no lo tienen."""
    return {z for z in antes if z in portal and z not in ahora}


def main():
    copia = {}
    for ruta in (VINCULOS, INFORME):
        with open(ruta, "rb") as f:
            copia[ruta] = f.read()
    antes = json.loads(copia[VINCULOS])["zonas"]
    try:
        subprocess.run([sys.executable, os.path.join(RAIZ, "scripts", "vincular.py")], check=True)
        with open(VINCULOS, encoding="utf-8") as f:
            ahora = json.load(f)["zonas"]
        portal = ids_del_portal()
        fuera = perdidas(antes, ahora, portal)
        if len(fuera) > MAX_PERDIDAS:
            raise ValueError(f"{len(fuera)} zonas perderían su municipio (máximo {MAX_PERDIDAS})")
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        for ruta, contenido in copia.items():
            with open(ruta, "wb") as f:
                f.write(contenido)
        print(f"ERROR: se mantiene el cruce anterior. {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Con municipio por primera vez: {len(set(ahora) - set(antes))} · lo pierden: {len(fuera)} · "
          f"sin municipio: {len(portal - set(ahora))}")


if __name__ == "__main__":
    main()
