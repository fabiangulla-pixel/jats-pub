"""Texto armado de una referencia, al estilo APA 7.

Lo usan la <bibliography> del DocBook y las citas no estructuradas de los
depósitos de Crossref y Thoth. Thoth pide el texto «armado como en el
libro», además de sus campos por separado. En la salida PDF, HTML y EPUB las
citas las compone citeproc con el estilo CSL que se elija.
"""

from jats_pub.modelos.referencia import Referencia, TipoReferencia


def _punto(texto: str) -> str:
    texto = texto.strip()
    return texto if texto.endswith((".", "?", "!")) else texto + "."


def formatear_referencia(referencia: Referencia) -> str:
    autores = referencia.autores.replace(" and ", "; ")
    partes = [f"{_punto(autores)} ({referencia.anio}).", _punto(referencia.titulo)]
    if referencia.tipo == TipoReferencia.LIBRO:
        partes.append(_punto(referencia.editorial or referencia.fuente))
    else:
        fuente = referencia.fuente
        if referencia.volumen:
            fuente += f", {referencia.volumen}"
            if referencia.numero:
                fuente += f"({referencia.numero})"
        if referencia.paginas:
            fuente += f", {referencia.paginas}"
        partes.append(_punto(fuente))
    if referencia.doi:
        partes.append(f"https://doi.org/{referencia.doi}")
    elif referencia.url:
        partes.append(referencia.url)
    return " ".join(partes)
