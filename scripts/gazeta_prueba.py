#!/usr/bin/env python3
"""Prueba corta (issue #5): por qué no se aceptan los sumarios de 1960."""
import datetime as dt
import re
import sys
import time
sys.argv = ["x"]
sys.path.insert(0, "scripts")
import gazeta as g

for d in [dt.date(1960, 2, 10), dt.date(1960, 5, 30)]:
    doy = d.timetuple().tm_yday
    dom = sum(1 for k in range(doy) if (d - dt.timedelta(days=k)).weekday() == 6)
    for n in range(doy - dom - 3, doy - dom + 2):
        u = g.SUMARIO.format(d=d, n=n)
        r = g.leer(u)
        cab = re.sub(r"[^a-z0-9]", "", g.sin_tildes(g.paginas(r)[0][:1500])) if r else ""
        print(d, n, "bytes", len(r) if r else r, "|", cab[:300])
