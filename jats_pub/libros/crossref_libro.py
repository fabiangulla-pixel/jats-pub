"""Depósito Crossref 5.5.0 de un libro: la ficha del libro y un <content_item>
por cada pieza que tenga DOI.

Se registran con DOI propio las piezas con contenido o autoría propia
(prólogo, introducción, capítulos, epílogo, apéndices). Cada capítulo lleva en
<citation_list> solo las obras que cita su texto. gbpublisher manda la lista
entera del libro; aquí se miran las citas [@clave] de cada pieza.
"""

import datetime
import re
from pathlib import Path

from lxml import etree

from jats_pub.canonico.bibliografia import claves_bibtex
from jats_pub.indexadores.crossref import (
    NS_JATS,
    NS_XML,
    DepositoIncompleto,
    _citas,
    _contribuyentes,
    _fundref,
    _licencia,
    _lote,
    _sub,
)
from jats_pub.libros.cargar import leer_pieza
from jats_pub.libros.modelos import PIEZAS_CON_CONTENIDO, Libro, Pieza, TipoLibro, TipoPieza

_TIPO_LIBRO_CROSSREF = {
    TipoLibro.MONOGRAFIA: "monograph",
    TipoLibro.OBRA_COLECTIVA: "edited_book",
    TipoLibro.MANUAL: "other",
}
_CITA_RE = re.compile(r"@([A-Za-z0-9_][A-Za-z0-9_:.#$%&+?<>~/-]*)")


def _faltantes(libro: Libro) -> list[str]:
    faltantes = []
    if not libro.doi:
        faltantes.append("libro.doi")
    if not libro.url:
        faltantes.append("libro.url (página de aterrizaje del DOI)")
    if not libro.fecha_publicacion:
        faltantes.append("libro.fecha_publicacion")
    if not libro.depositante_email:
        faltantes.append("libro.depositante_email")
    return faltantes


def _titulos(
    padre: etree._Element,
    titulo: str,
    subtitulo: str | None,
    original: str | None,
    subtitulo_original: str | None,
    idioma_original: str | None,
) -> None:
    titles = _sub(padre, "titles")
    _sub(titles, "title", titulo)
    if subtitulo:
        _sub(titles, "subtitle", subtitulo)
    if original:
        _sub(titles, "original_language_title", original, language=idioma_original or "en")
        if subtitulo_original:
            _sub(titles, "subtitle", subtitulo_original)


def _resumen(padre: etree._Element, texto: str | None, idioma: str) -> None:
    if not texto:
        return
    abstract = _sub(padre, f"{{{NS_JATS}}}abstract")
    abstract.set(f"{{{NS_XML}}}lang", idioma)
    _sub(abstract, f"{{{NS_JATS}}}p", texto)


def _fechas(padre: etree._Element, fecha: datetime.date, medios: tuple[str, ...]) -> None:
    for medio in medios:
        elemento = _sub(padre, "publication_date", media_type=medio)
        _sub(elemento, "month", f"{fecha.month:02d}")
        _sub(elemento, "day", f"{fecha.day:02d}")
        _sub(elemento, "year", str(fecha.year))


def claves_citadas(markdown: str, claves: list[str]) -> list[str]:
    """Claves de la bibliografia que aparecen citadas en el texto, en orden."""
    conocidas = set(claves)
    vistas: list[str] = []
    for coincidencia in _CITA_RE.finditer(markdown):
        clave = coincidencia.group(1).rstrip(".,;:")
        if clave in conocidas and clave not in vistas:
            vistas.append(clave)
    return vistas


def _content_item(
    libro: Libro, pieza: Pieza, numero: int | None, carpeta: Path, padre: etree._Element
) -> None:
    item = _sub(
        padre,
        "content_item",
        component_type="chapter",
        publication_type="full_text",
        language=libro.idioma_de(pieza),
    )
    _contribuyentes(item, libro.autores_de(pieza))
    _titulos(
        item,
        pieza.titulo_visible,
        pieza.subtitulo,
        pieza.titulo_original,
        pieza.subtitulo_original,
        pieza.idioma_original,
    )
    _resumen(item, pieza.resumen, libro.idioma_de(pieza))
    if numero is not None:
        _sub(item, "component_number", str(numero))
    assert libro.fecha_publicacion is not None
    _fechas(item, libro.fecha_publicacion, ("online",))
    if pieza.pagina_inicial:
        paginas = _sub(item, "pages")
        _sub(paginas, "first_page", pieza.pagina_inicial)
        if pieza.pagina_final:
            _sub(paginas, "last_page", pieza.pagina_final)
    _fundref(item, pieza.financiamiento)
    _licencia(item, libro.licencia, libro.fecha_publicacion)
    doi_data = _sub(item, "doi_data")
    _sub(doi_data, "doi", pieza.doi)
    _sub(doi_data, "resource", pieza.url or libro.url)

    claves = claves_bibtex(libro.referencias)
    citadas = set(claves_citadas(leer_pieza(pieza, carpeta), claves))
    _citas(item, [r for r, c in zip(libro.referencias, claves, strict=True) if c in citadas])


def piezas_depositables(libro: Libro) -> list[Pieza]:
    return [p for p in libro.piezas if p.tipo in PIEZAS_CON_CONTENIDO and p.doi]


def generar_deposito_libro(
    libro: Libro, carpeta: Path, marca_tiempo: datetime.datetime | None = None
) -> str:
    faltantes = _faltantes(libro)
    if faltantes:
        raise DepositoIncompleto(
            "Faltan campos obligatorios para el depósito Crossref del libro: "
            + ", ".join(faltantes)
        )
    assert libro.fecha_publicacion is not None
    ahora = marca_tiempo or datetime.datetime.now(tz=datetime.UTC)
    raiz, body = _lote(
        ahora,
        libro.depositante_nombre or libro.editorial,
        libro.depositante_email,
        libro.registrante or libro.editorial,
    )
    book = _sub(body, "book", book_type=_TIPO_LIBRO_CROSSREF[libro.tipo_efectivo])
    meta = _sub(book, "book_metadata", language=libro.idioma)
    _contribuyentes(meta, libro.autores)
    _titulos(
        meta,
        libro.titulo,
        libro.subtitulo,
        libro.titulo_original,
        libro.subtitulo_original,
        libro.idioma_original,
    )
    _resumen(meta, libro.resumen, libro.idioma)
    _resumen(meta, libro.resumen_en, "en")
    if libro.edicion > 1:
        _sub(meta, "edition_number", str(libro.edicion))
    medios = ("print", "online") if libro.isbn_impreso else ("online",)
    _fechas(meta, libro.fecha_publicacion, medios)
    isbns = [
        (libro.isbn_impreso, "print"),
        (libro.isbn_pdf, "electronic"),
        (libro.isbn_epub, "electronic"),
    ]
    if any(isbn for isbn, _ in isbns):
        for isbn, medio in isbns:
            if isbn:
                _sub(meta, "isbn", isbn, media_type=medio)
    else:
        _sub(meta, "noisbn", reason="monograph")
    editorial = _sub(meta, "publisher")
    _sub(editorial, "publisher_name", libro.editorial)
    if libro.lugar:
        _sub(editorial, "publisher_place", libro.lugar)
    _fundref(meta, libro.financiamiento)
    _licencia(meta, libro.licencia, libro.fecha_publicacion)
    doi_data = _sub(meta, "doi_data")
    _sub(doi_data, "doi", libro.doi)
    _sub(doi_data, "resource", libro.url)
    _citas(meta, libro.referencias)

    numero = 0
    for pieza in libro.piezas:
        es_capitulo = pieza.tipo == TipoPieza.CAPITULO
        numero += es_capitulo
        if pieza in piezas_depositables(libro):
            _content_item(libro, pieza, numero if es_capitulo else None, carpeta, book)

    return etree.tostring(raiz, pretty_print=True, xml_declaration=True, encoding="UTF-8").decode(
        "utf-8"
    )
