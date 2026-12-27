#!/usr/bin/env python3
"""Genera el calendario con los plazos de las zonas, para suscribirse desde el móvil o el ordenador.

Se hace al publicar, con data/zonas.json. Incluye los plazos del último año: si se
quitaran al vencer, desaparecerían de los calendarios de quien esté suscrito.

Uso: python3 scripts/calendario.py _site/data/plazos.ics
"""
import json
import os
import re
import sys
from datetime import date, timedelta

DATOS = os.path.join(os.path.dirname(__file__), "..", "data", "zonas.json")
WEB = "https://marpozal.github.io/concentracyl/"
QUE = ["alegaciones", "recurso", "encuesta de aceptación social"]
FASES = ["Solicitud", "Estudio técnico previo", "Impacto ambiental", "Utilidad pública", "Bases provisionales",
         "Bases definitivas", "Proyecto", "Acuerdo", "Toma de posesión", "Finalizada"]


def texto(s):
    return re.sub(r"([\\;,])", r"\\\1", s).replace("\n", "\\n")


def plegar(linea):
    """Líneas de 75 bytes como máximo, sin partir ninguna letra (RFC 5545)."""
    partes, actual = [], ""
    for c in linea:
        if len((actual + c).encode()) > (75 if not partes else 74):
            partes.append(actual)
            actual = ""
        actual += c
    return "\r\n ".join(partes + [actual])


def calendario(datos, hoy):
    zonas = [dict(zip(datos["cols"], z)) for z in datos["zonas"]]
    desde = (hoy - timedelta(days=365)).isoformat()
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Concentra CyL//Plazos//ES", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", "X-WR-CALNAME:Plazos · Concentra CyL", "REFRESH-INTERVAL;VALUE=DURATION:P1D",
              "X-PUBLISHED-TTL:P1D"]
    n = 0
    for z in sorted(zonas, key=lambda z: (z["plazo"] or "", str(z["id"]))):
        if not z["plazo"] or z["plazo"] < desde:
            continue
        dia, n = date.fromisoformat(z["plazo"]), n + 1
        lineas += [
            "BEGIN:VEVENT", f"UID:zona-{z['id']}-{z['plazo']}@concentracyl",
            f"DTSTAMP:{(z['act'] or z['plazo']).replace('-', '')}T000000Z",
            f"DTSTART;VALUE=DATE:{dia:%Y%m%d}", f"DTEND;VALUE=DATE:{dia + timedelta(days=1):%Y%m%d}",
            "SUMMARY:" + texto(f"Acaba el plazo ({QUE[z['doc']]}): {z['titulo']}"),
            "DESCRIPTION:" + texto(f"Fase: {FASES[z['fase']]}.\nÚltimo día según el portal de datos abiertos de la Junta. "
                                   f"Confírmalo en la ficha oficial.\n{WEB}#zona-{z['id']}"),
            f"URL:{WEB}#zona-{z['id']}", "TRANSP:TRANSPARENT",
            "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + texto(f"Quedan 3 días: {z['titulo']}"), "TRIGGER:-P3D", "END:VALARM",
            "END:VEVENT"]
    return "\r\n".join(plegar(x) for x in lineas + ["END:VCALENDAR"]) + "\r\n", n


if __name__ == "__main__":
    with open(DATOS, encoding="utf-8") as f:
        ics, n = calendario(json.load(f), date.today())
    with open(sys.argv[1], "w", encoding="utf-8", newline="") as f:
        f.write(ics)
    print(f"{sys.argv[1]}: {n} plazos")
