#!/usr/bin/env python3
"""Añade a la web publicada una política de seguridad de contenidos (CSP).

Calcula la huella del código de la página y le dice al navegador que solo ejecute
ese código y solo cargue archivos de la propia web. Se aplica al preparar la
publicación, así que no hay que tocarlo al cambiar index.html.

Uso: python3 scripts/csp.py _site/index.html
"""
import base64
import hashlib
import re
import sys

ruta = sys.argv[1]
with open(ruta, encoding="utf-8") as f:
    html = f.read()

scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
if not scripts:
    sys.exit("ERROR: no se ha encontrado el código de la página")
huellas = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'"
                   for s in scripts)
politica = ("default-src 'self'; script-src " + huellas + "; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https://www.ign.es; font-src 'self'; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; form-action 'none'; upgrade-insecure-requests")
meta = '<meta http-equiv="Content-Security-Policy" content="' + politica + '">'
if 'http-equiv="Content-Security-Policy"' in html:
    sys.exit("ERROR: la página ya trae una política de seguridad")
html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n' + meta, 1)
with open(ruta, "w", encoding="utf-8") as f:
    f.write(html)
print("Política de seguridad añadida (" + str(len(scripts)) + " bloque de código)")
