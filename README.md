# Concentra CyL

Web de las zonas de concentración parcelaria de Castilla y León con los datos abiertos de la Junta. Se actualiza sola cada día y se publica gratis en GitHub Pages, en una dirección del tipo `https://TU_USUARIO.github.io/concentracyl/`.

## Qué hay en la carpeta

- `index.html`: la web entera, en cuatro vistas de las que solo se ve una cada vez: **Mapa** (buscador, filtros, lista o ficha, y mapa o tabla), **Plazos**, **Cifras** y **Metodología**.
- `data/zonas.json`: las zonas, generado por `scripts/actualizar.py`. No lo edites a mano.
- `data/provincias-dibujo.json`: el mapa de provincias, hecho con los límites municipales de la Junta de Castilla y León (CC BY 4.0).
- Fondos «Satélite» y «Topográfico» del mapa de municipios: imágenes del Instituto Geográfico Nacional (PNOA y MTN), que el navegador pide a www.ign.es solo si se eligen esas vistas.
- `data/vinculos.json`: qué municipios y entidades afectan a cada zona, generado por `scripts/vincular.py`. Nivel «oficial» si lo dice una fuente oficial leída (BOE, BOCyL, memorias de la Junta) y «nombre» si solo se deduce del nombre de la zona. Se rehace cada día con `scripts/cruce_diario.py`, que enlaza las zonas nuevas; si algo falla, la web conserva el cruce anterior y GitHub avisa por correo.
- `data/boletines.json`: disposiciones del BOE (1953-1988) y del BOCyL (desde 1983) de cada zona, emparejadas por el nombre de la zona en su título (sin comprobar). Se genera con `scripts/enlazar_boletines.py` a partir de `fuentes/boletines/*.csv`, que descarga `scripts/boletines.py` (rama buscador/5-boe). No incluye las notificaciones a particulares.
- `data/bocyl.json`: hasta qué BOCyL se ha leído. Cada día `scripts/bocyl_diario.py` lee los sumarios nuevos, los guarda en `fuentes/boletines/bocyl-diario.csv` sin las disposiciones que nombran a personas y rehace los enlaces. Si un día falla, la web sale con los anteriores, GitHub avisa por correo y se reintenta al día siguiente.
- `data/cambios.json`: qué ha cambiado cada día en el portal. Lo rellena `scripts/actualizar.py` y se ve en «Novedades».
- `data/regadio.json`: hectáreas de regadío de cada municipio y año, generado por `scripts/regadio.py`. Lo lee también Balsas de Riego CyL: no cambies su nombre ni su formato.
- `data/plazos.ics`: calendario con los plazos. No está en el repositorio: lo genera `scripts/calendario.py` al publicar.
- `fuentes/revisiones.csv`: vínculos revisados a mano (nivel «plano» u «oficial», con su fuente y quién los revisó). Prevalecen sobre todo lo demás.
- `fuentes/lecturas.csv`: zonas dudosas o sin municipio que se han leído una a una en su decreto, con lo que dice la fuente y su referencia. Prevalecen sobre el cruce automático y ceden ante `revisiones.csv`. Una zona con el municipio vacío queda sin vincular a propósito. Al ejecutar `scripts/vincular.py` sale un aviso si el título de una zona nombra un pueblo cercano que no tiene enlazado; la lista está en `fuentes/ngmep/informe.md`.
- `scripts/anonimizar.py`: quita los nombres de persona de todo lo que se guarda en `fuentes/`. Los flujos lo ejecutan antes de guardar.
- `fuentes/ngmep/`: entidades de población de Castilla y León sacadas del Nomenclátor Geográfico de Municipios y Entidades de Población (NGMEP) del IGN, más el informe del último cruce. No se publica en la web.
- `fonts/`: las tipografías, alojadas aquí para no depender de servidores de terceros.
- `.github/workflows/publicar.yml`: una vez al día (programado a las 5:37 UTC, aunque GitHub suele lanzarlo horas más tarde) descarga los datos del portal, guarda los cambios y publica la web. También se ejecuta al subir cambios.

## Direcciones

- Vistas: `#mapa` (la de entrada), `#plazos`, `#cifras`, `#cifras-fase`, `#metodologia` y `#limites`. Siguen valiendo las antiguas `#buscar`, `#municipios` (abre el mapa de municipios) y `#recientes`.
- Fichas: `#zona-ID`, `#lugar-mINE` (municipio) y `#lugar-eID` (pueblo). Balsas de Riego CyL enlaza a ellas: no se pueden cambiar.
- Filtros: van en la dirección, así que cualquier búsqueda se puede guardar o compartir. Por ejemplo, `?provincia=09&fase=6`. Son `buscar`, `provincia` (código INE), `fase` (0 a 9), `estado` (`curso` o `fin`), `plazo=abierto`, `ha` y `anio` (`mínimo-máximo`), `orden` (`nombre`, `fecha` o `sup`) y `ver=tabla`.

## Puesta en marcha (una vez)

1. En GitHub, crea un repositorio **público** llamado, por ejemplo, `concentracyl` (con la cuenta gratuita, GitHub Pages solo funciona en repositorios públicos).
2. Sube todo el contenido de esta carpeta, incluida la carpeta `.github`. Los pasos detallados están en el PDF «Guía de publicación en GitHub».
3. En el repositorio: **Settings › Pages › Build and deployment › Source: GitHub Actions**.
4. Pestaña **Actions** › «Actualizar y publicar» › **Run workflow**. En un par de minutos la web estará en `https://TU_USUARIO.github.io/concentracyl/`.

## Si algo falla

Si el portal cambia sus campos o devuelve datos raros, la actualización se para sin tocar la web publicada y GitHub te avisa por email de que la ejecución ha fallado. La web sigue mostrando los últimos datos buenos.

## Privacidad

Sin cookies ni analítica. Todo se sirve desde la propia web, salvo las imágenes de Satélite y Topográfico, que el navegador pide al Instituto Geográfico Nacional solo si se eligen.
Actualizado
Publicación 14/12/2026
Datos comprobados el 14/12/2026
