"""Exporta las Referencia de un Articulo a BibTeX, para que Quarto/pandoc
genere el <ref-list>/<element-citation> real de JATS via citeproc en vez de
dejarlas como texto plano bajo un encabezado "Referencias".

Las claves BibTeX se calculan en un solo lugar (`claves_bibtex`): pandoc
enlaza cada cita del texto con `rid="ref-<clave>"`, y `enriquecer.py` arma el
<ref-list> definitivo con esos mismos id, asi que ambos tienen que coincidir.
"""

import re
import unicodedata

from jats_pub.modelos.referencia import Referencia, TipoReferencia

_TIPO_BIBTEX = {
    TipoReferencia.REVISTA: "article",
    TipoReferencia.LIBRO: "book",
    TipoReferencia.TESIS: "phdthesis",
    TipoReferencia.INFORME: "techreport",
    TipoReferencia.CONGRESO: "inproceedings",
}


def _clave_base(referencia: Referencia) -> str:
    """Apellido del primer autor + anio. Con coma ('Fals Borda, Orlando') el
    apellido es todo lo anterior a la coma, asi un apellido compuesto da
    'FalsBorda1979' y no 'Fals1979'. Las tildes se reducen a ASCII ('Peña'
    -> 'Pena') para que la clave sea valida en BibTeX.
    """
    autores = referencia.autores.strip()
    if "," in autores:
        apellido = autores.split(",", 1)[0]
    else:
        apellido = re.split(r"[;\s]+", autores)[0]
    ascii_ = unicodedata.normalize("NFKD", apellido).encode("ascii", "ignore").decode()
    return f"{re.sub(r'[^A-Za-z0-9]', '', ascii_)}{referencia.anio}"


def claves_bibtex(referencias: list[Referencia]) -> list[str]:
    """Una clave por referencia, unica: dos 'Ryff1989' pasan a ser
    'Ryff1989a' y 'Ryff1989b' (antes chocaban y pandoc descartaba una).
    """
    bases = [_clave_base(r) for r in referencias]
    repetidas = {b for b in bases if bases.count(b) > 1}
    vistas: dict[str, int] = {}
    claves = []
    for base in bases:
        if base in repetidas:
            indice = vistas.get(base, 0)
            vistas[base] = indice + 1
            claves.append(f"{base}{chr(ord('a') + indice)}")
        else:
            claves.append(base)
    return claves


def _entrada_bibtex(referencia: Referencia, clave: str) -> str:
    tipo = _TIPO_BIBTEX.get(referencia.tipo, "misc")
    campo_fuente = {
        "article": "journal",
        "inproceedings": "booktitle",
        "phdthesis": "school",
        "techreport": "institution",
    }.get(tipo, "howpublished")
    campos = [
        f"  author = {{{referencia.autores}}}",
        f"  title = {{{referencia.titulo}}}",
        f"  year = {{{referencia.anio}}}",
    ]
    if tipo == "book":
        campos.append(f"  publisher = {{{referencia.editorial or referencia.fuente}}}")
    else:
        campos.append(f"  {campo_fuente} = {{{referencia.fuente}}}")
    if referencia.volumen:
        campos.append(f"  volume = {{{referencia.volumen}}}")
    if referencia.numero:
        campos.append(f"  number = {{{referencia.numero}}}")
    if referencia.paginas:
        campos.append(f"  pages = {{{referencia.paginas}}}")
    if referencia.issn:
        campos.append(f"  issn = {{{referencia.issn}}}")
    if referencia.doi:
        campos.append(f"  doi = {{{referencia.doi}}}")
    if referencia.url:
        campos.append(f"  url = {{{referencia.url}}}")
    cuerpo = ",\n".join(campos)
    return f"@{tipo}{{{clave},\n{cuerpo}\n}}"


def referencias_a_bibtex(referencias: list[Referencia]) -> str:
    """Genera el contenido de un archivo .bib a partir de una lista de Referencia."""
    return "\n\n".join(
        _entrada_bibtex(referencia, clave)
        for referencia, clave in zip(referencias, claves_bibtex(referencias), strict=True)
    )
