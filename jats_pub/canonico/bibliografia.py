"""Exporta las Referencia de un Articulo a BibTeX, para que Quarto/pandoc
genere el <ref-list>/<element-citation> real de JATS via citeproc en vez de
dejarlas como texto plano bajo un encabezado "Referencias".
"""

import re

from jats_pub.modelos.referencia import Referencia


def _clave_bibtex(referencia: Referencia) -> str:
    primer_autor = re.split(r"[,\s]+", referencia.autores.strip())[0]
    primer_autor_normalizado = re.sub(r"[^A-Za-z0-9]", "", primer_autor)
    return f"{primer_autor_normalizado}{referencia.anio}"


def _entrada_bibtex(referencia: Referencia) -> str:
    clave = _clave_bibtex(referencia)
    campos = [
        f"  author = {{{referencia.autores}}}",
        f"  title = {{{referencia.titulo}}}",
        f"  year = {{{referencia.anio}}}",
        f"  journal = {{{referencia.fuente}}}",
    ]
    if referencia.volumen:
        campos.append(f"  volume = {{{referencia.volumen}}}")
    if referencia.numero:
        campos.append(f"  number = {{{referencia.numero}}}")
    if referencia.paginas:
        campos.append(f"  pages = {{{referencia.paginas}}}")
    if referencia.doi:
        campos.append(f"  doi = {{{referencia.doi}}}")
    if referencia.url:
        campos.append(f"  url = {{{referencia.url}}}")
    cuerpo = ",\n".join(campos)
    return f"@article{{{clave},\n{cuerpo}\n}}"


def referencias_a_bibtex(referencias: list[Referencia]) -> str:
    """Genera el contenido de un archivo .bib a partir de una lista de Referencia."""
    return "\n\n".join(_entrada_bibtex(referencia) for referencia in referencias)
