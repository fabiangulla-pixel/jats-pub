"""Depósito Thoth (thoth.pub): el libro y sus capítulos como JSON, con la
forma de las entidades de la API GraphQL de Thoth (Work, Title, Abstract,
Contribution/Contributor, Publication, Subject, Funding/Institution,
Language, WorkRelation, Reference), tal como es el esquema en diciembre
de 2026: el título y los resúmenes son entidades aparte con su idioma, el
ORCID va en la persona y no en la contribución, y el ISBN va con guiones.

Lo mismo que gbpublisher 0.0.485 manda a Thoth:
- el libro como «de próxima aparición» (el paso a publicado se hace en la web
  de Thoth);
- las piezas con contenido o autoría propia como BOOK_CHAPTER;
- materias Thema, BISAC y palabras clave;
- financiamiento;
- una publicación por formato con su ISBN;
- cantidad de imágenes y cuadros;
- referencias con su texto armado y, cuando se puede, con sus campos por
  separado.

Antes de exportar, `revisar_thoth` frena los errores y avisa lo que falta.
`jats_pub.libros.thoth_api` manda este mismo JSON a la API.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from jats_pub.canonico.bibliografia import claves_bibtex
from jats_pub.identificadores import IdentificadorInvalido, isbn_con_guiones
from jats_pub.libros.cargar import leer_pieza
from jats_pub.libros.citas import formatear_referencia
from jats_pub.libros.crossref_libro import claves_citadas
from jats_pub.libros.modelos import (
    PIEZAS_CON_CONTENIDO,
    Encuadernacion,
    Libro,
    Pieza,
    TipoLibro,
)
from jats_pub.licencias import url_licencia
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia, TipoReferencia

# Thoth limita el resumen corto; gbpublisher frena antes de enviar si se pasa.
LIMITE_RESUMEN_CORTO = 350

_TIPO_OBRA = {
    TipoLibro.MONOGRAFIA: "MONOGRAPH",
    TipoLibro.OBRA_COLECTIVA: "EDITED_BOOK",
    TipoLibro.MANUAL: "TEXTBOOK",
}
_TIPO_CONTRIBUCION = {
    RolContribuyente.AUTOR: "AUTHOR",
    RolContribuyente.EDITOR: "EDITOR",
    RolContribuyente.TRADUCTOR: "TRANSLATOR",
    RolContribuyente.PROLOGUISTA: "FOREWORD_BY",
    RolContribuyente.EPILOGUISTA: "AFTERWORD_BY",
    RolContribuyente.AUTOR_INTRODUCCION: "INTRODUCTION_BY",
    RolContribuyente.ANOTADOR: "CONTRIBUTIONS_BY",
    RolContribuyente.COMENTARISTA: "CONTRIBUTIONS_BY",
}
# Thoth usa ISO 639-2/B en mayusculas.
_IDIOMA_639_2B = {
    "es": "SPA",
    "en": "ENG",
    "pt": "POR",
    "fr": "FRE",
    "de": "GER",
    "it": "ITA",
    "ca": "CAT",
    "gl": "GLG",
    "eu": "BAQ",
    "la": "LAT",
    "qu": "QUE",
    "gn": "GRN",
}
_IMAGEN_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_CUADRO_RE = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$", re.MULTILINE)


@dataclass
class RevisionThoth:
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def apto(self) -> bool:
        return not self.errores


def _idioma(codigo: str) -> str:
    return _IDIOMA_639_2B.get(codigo, codigo.upper())


def _locale(codigo: str) -> str:
    """Código BCP-47 al estilo de Thoth: 'es' -> 'ES', 'es-CO' -> 'ES_CO'."""
    return codigo.replace("-", "_").upper()


def _isbn(isbn: str) -> str:
    try:
        return isbn_con_guiones(isbn)
    except IdentificadorInvalido:
        return isbn  # revisar_thoth lo marca como error antes de enviar


def _titulos(
    titulo: str,
    subtitulo: str | None,
    idioma: str,
    original: str | None = None,
    subtitulo_original: str | None = None,
    idioma_original: str | None = None,
) -> list[dict]:
    titulos = [
        {
            "localeCode": _locale(idioma),
            "fullTitle": _titulo_completo(titulo, subtitulo),
            "title": titulo,
            "subtitle": subtitulo,
            "canonical": True,
        }
    ]
    if original and idioma_original:
        titulos.append(
            {
                "localeCode": _locale(idioma_original),
                "fullTitle": _titulo_completo(original, subtitulo_original),
                "title": original,
                "subtitle": subtitulo_original,
                "canonical": False,
            }
        )
    return [{k: v for k, v in t.items() if v is not None} for t in titulos]


def _resumenes(textos: list[tuple[str | None, str]]) -> list[dict]:
    """[(texto, idioma)]: el primero es el canónico. Cada resumen va como LONG
    y, si entra en el límite, también como SHORT."""
    resumenes = []
    for orden, (texto, idioma) in enumerate(textos):
        if not texto:
            continue
        tipos = ["LONG"] + (["SHORT"] if len(texto) <= LIMITE_RESUMEN_CORTO else [])
        resumenes += [
            {
                "content": texto,
                "localeCode": _locale(idioma),
                "abstractType": tipo,
                "canonical": orden == 0,
            }
            for tipo in tipos
        ]
    return resumenes


def _institucion(nombre: str, ror: str | None = None, doi: str | None = None) -> dict:
    institucion = {"institutionName": nombre}
    if ror:
        institucion["ror"] = f"https://ror.org/{ror}"
    if doi:
        institucion["institutionDoi"] = _url_doi(doi)
    return institucion


def _url_doi(doi: str | None) -> str | None:
    return f"https://doi.org/{doi}" if doi else None


def _titulo_completo(titulo: str, subtitulo: str | None) -> str:
    return f"{titulo}: {subtitulo}" if subtitulo else titulo


def _contribuciones(personas: list[Autor]) -> list[dict]:
    contribuciones = []
    for orden, persona in enumerate(personas, start=1):
        contribucion = {
            "contributionType": _TIPO_CONTRIBUCION[persona.rol],
            "mainContribution": persona.rol in (RolContribuyente.AUTOR, RolContribuyente.EDITOR),
            "contributionOrdinal": orden,
            "firstName": persona.nombre,
            "lastName": persona.apellido,
            "fullName": persona.nombre_completo,
            "contributor": {
                "firstName": persona.nombre,
                "lastName": persona.apellido,
                "fullName": persona.nombre_completo,
            },
            "affiliations": [],
        }
        if persona.orcid:
            contribucion["contributor"]["orcid"] = f"https://orcid.org/{persona.orcid}"
        if persona.afiliacion:
            contribucion["affiliations"].append(
                {
                    "affiliationOrdinal": 1,
                    "institution": _institucion(persona.afiliacion, persona.afiliacion_ror),
                }
            )
        contribuciones.append(contribucion)
    return contribuciones


def _financiamientos(financiadores: list[Financiador]) -> list[dict]:
    financiamientos = []
    for f in financiadores:
        financiamiento = {"institution": _institucion(f.nombre, f.ror, f.funder_id)}
        if f.numero_proyecto:
            financiamiento["grantNumber"] = f.numero_proyecto
        financiamientos.append(financiamiento)
    return financiamientos


def _idiomas(principal: str, original: str | None) -> list[dict]:
    if original and original != principal:
        return [
            {"languageCode": _idioma(principal), "languageRelation": "TRANSLATED_INTO"},
            {"languageCode": _idioma(original), "languageRelation": "TRANSLATED_FROM"},
        ]
    return [{"languageCode": _idioma(principal), "languageRelation": "ORIGINAL"}]


def _referencia(referencia: Referencia, orden: int) -> dict:
    datos = {
        "referenceOrdinal": orden,
        "unstructuredCitation": formatear_referencia(referencia),
        "doi": _url_doi(referencia.doi),
        "author": referencia.autores.split(" and ")[0].split(";")[0].strip(),
        "publicationDate": f"{referencia.anio}-01-01",
        "volume": referencia.volumen,
        "issue": referencia.numero,
        "firstPage": referencia.pagina_inicial,
        "issn": referencia.issn,
        "url": referencia.url,
    }
    if referencia.tipo == TipoReferencia.REVISTA:
        datos["journalTitle"] = referencia.fuente
        datos["articleTitle"] = referencia.titulo
    else:
        datos["volumeTitle"] = referencia.titulo
    return {k: v for k, v in datos.items() if v is not None}


def _contar(libro: Libro, carpeta: Path) -> tuple[int, int]:
    imagenes = cuadros = 0
    for pieza in libro.piezas:
        texto = leer_pieza(pieza, carpeta)
        imagenes += len(_IMAGEN_RE.findall(texto))
        cuadros += len(_CUADRO_RE.findall(texto))
    return imagenes, cuadros


def _publicaciones(libro: Libro) -> list[dict]:
    publicaciones = []
    if libro.isbn_impreso:
        tipo = "HARDBACK" if libro.encuadernacion == Encuadernacion.TAPA_DURA else "PAPERBACK"
        publicaciones.append({"publicationType": tipo, "isbn": _isbn(libro.isbn_impreso)})
    if libro.isbn_pdf:
        publicaciones.append({"publicationType": "PDF", "isbn": _isbn(libro.isbn_pdf)})
    elif libro.isbn_impreso:
        # Thoth no admite el mismo ISBN en dos publicaciones: el PDF que
        # comparte el del impreso va sin ISBN propio.
        publicaciones.append({"publicationType": "PDF"})
    if libro.isbn_epub:
        publicaciones.append({"publicationType": "EPUB", "isbn": _isbn(libro.isbn_epub)})
    return publicaciones


def _capitulo(libro: Libro, pieza: Pieza, orden: int, carpeta: Path) -> dict:
    claves = claves_bibtex(libro.referencias)
    citadas = claves_citadas(leer_pieza(pieza, carpeta), claves)
    por_clave = dict(zip(claves, libro.referencias, strict=True))
    idioma = libro.idioma_de(pieza)
    obra = {
        "work": _sin_vacios(
            {
                "workType": "BOOK_CHAPTER",
                "workStatus": "FORTHCOMING",
                "doi": _url_doi(pieza.doi),
                "publicationDate": libro.fecha_publicacion.isoformat()
                if libro.fecha_publicacion
                else None,
                "license": url_licencia(libro.licencia),
                "landingPage": pieza.url or libro.url,
                "firstPage": pieza.pagina_inicial,
                "lastPage": pieza.pagina_final,
            }
        ),
        "titles": _titulos(
            pieza.titulo_visible,
            pieza.subtitulo,
            idioma,
            pieza.titulo_original,
            pieza.subtitulo_original,
            pieza.idioma_original,
        ),
        "abstracts": _resumenes([(pieza.resumen, idioma)]),
        "contributions": _contribuciones(libro.autores_de(pieza)),
        "languages": _idiomas(idioma, pieza.idioma_original),
        "fundings": _financiamientos(pieza.financiamiento),
        "subjects": [
            {"subjectType": "KEYWORD", "subjectCode": palabra, "subjectOrdinal": i}
            for i, palabra in enumerate(pieza.palabras_clave, start=1)
        ],
        "references": [_referencia(por_clave[c], i) for i, c in enumerate(citadas, start=1)],
    }
    return {"relationType": "HAS_CHILD", "relationOrdinal": orden, "relatedWork": obra}


def _sin_vacios(datos: dict) -> dict:
    return {k: v for k, v in datos.items() if v is not None}


def generar_thoth(libro: Libro, carpeta: Path) -> dict:
    imagenes, cuadros = _contar(libro, carpeta)
    obra = _sin_vacios(
        {
            "workType": _TIPO_OBRA[libro.tipo_efectivo],
            "workStatus": "FORTHCOMING",
            "edition": libro.edicion,
            "doi": _url_doi(libro.doi),
            "publicationDate": libro.fecha_publicacion.isoformat()
            if libro.fecha_publicacion
            else None,
            "place": libro.lugar,
            "license": url_licencia(libro.licencia),
            "copyrightHolder": libro.titular_derechos,
            "landingPage": libro.url,
            "imageCount": imagenes,
            "tableCount": cuadros,
        }
    )
    materias = []
    for tipo, codigos in (
        ("THEMA", libro.thema),
        ("BISAC", libro.bisac),
        ("KEYWORD", libro.palabras_clave),
    ):
        materias += [
            {"subjectType": tipo, "subjectCode": codigo, "subjectOrdinal": i}
            for i, codigo in enumerate(codigos, start=1)
        ]
    capitulos = [p for p in libro.piezas if p.tipo in PIEZAS_CON_CONTENIDO]
    return {
        "formato": "jats-pub/thoth",
        "version": 2,
        "imprint": libro.editorial,
        "work": obra,
        "titles": _titulos(
            libro.titulo,
            libro.subtitulo,
            libro.idioma,
            libro.titulo_original,
            libro.subtitulo_original,
            libro.idioma_original,
        ),
        "abstracts": _resumenes([(libro.resumen, libro.idioma), (libro.resumen_en, "en")]),
        "contributions": _contribuciones(libro.autores),
        "languages": _idiomas(libro.idioma, libro.idioma_original),
        "publications": _publicaciones(libro),
        "subjects": materias,
        "fundings": _financiamientos(libro.financiamiento),
        "references": [_referencia(r, i) for i, r in enumerate(libro.referencias, start=1)],
        "relations": [
            _capitulo(libro, pieza, orden, carpeta)
            for orden, pieza in enumerate(capitulos, start=1)
        ],
    }


def revisar_thoth(libro: Libro) -> RevisionThoth:
    """Lo que Thoth rechazaria (errores) y lo que conviene completar (avisos).
    ISBN, DOI, ORCID y ROR ya llegan validados por el modelo."""
    revision = RevisionThoth()
    if not libro.fecha_publicacion:
        revision.errores.append("Falta la fecha de publicación (Thoth la pide para la obra).")
    if not (libro.isbn_impreso or libro.isbn_pdf or libro.isbn_epub):
        revision.errores.append(
            "Ningún formato tiene ISBN: Thoth necesita al menos una publicación."
        )
    for etiqueta, isbn in (
        ("impreso", libro.isbn_impreso),
        ("PDF", libro.isbn_pdf),
        ("EPUB", libro.isbn_epub),
    ):
        if isbn:
            try:
                isbn_con_guiones(isbn)
            except IdentificadorInvalido as error:
                revision.errores.append(f"ISBN {etiqueta}: {error} (Thoth lo pide con guiones).")
    if libro.isbn_impreso and not libro.isbn_pdf:
        revision.avisos.append(
            "El PDF comparte el ISBN del impreso: en Thoth va sin ISBN, porque no admite "
            "el mismo ISBN en dos publicaciones."
        )
    if libro.resumen and len(libro.resumen) > LIMITE_RESUMEN_CORTO:
        revision.avisos.append(
            f"El resumen tiene {len(libro.resumen)} caracteres: no entra como resumen corto "
            f"(máximo {LIMITE_RESUMEN_CORTO}); va solo como resumen largo."
        )
    if not libro.resumen:
        revision.avisos.append("Falta el resumen del libro.")
    if not libro.thema:
        revision.avisos.append("Sin materias Thema: los distribuidores las usan para clasificar.")
    if not libro.doi:
        revision.avisos.append("El libro no tiene DOI.")
    if not libro.url:
        revision.avisos.append("Falta la página de aterrizaje (url) del libro.")
    for pieza in libro.piezas:
        if pieza.tipo in PIEZAS_CON_CONTENIDO and not pieza.doi:
            revision.avisos.append(f"La pieza «{pieza.titulo_visible}» no tiene DOI.")
    return revision


def thoth_a_json(datos: dict) -> str:
    return json.dumps(datos, ensure_ascii=False, indent=2)
