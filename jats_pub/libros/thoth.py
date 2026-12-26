"""Depósito Thoth (thoth.pub): el libro y sus capítulos como JSON, con la
forma de las entidades de la API de Thoth (Work, Contribution, Publication,
Subject, Funding, Language, WorkRelation, Reference).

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
El envío por la API (crear la obra, subir tapa, PDF y EPUB) queda para la
fase 2. Este JSON es lo que ese envío va a mandar.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from jats_pub.canonico.bibliografia import claves_bibtex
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
            "orcid": f"https://orcid.org/{persona.orcid}" if persona.orcid else None,
            "affiliations": [],
        }
        if persona.afiliacion:
            contribucion["affiliations"].append(
                {
                    "affiliationOrdinal": 1,
                    "institutionName": persona.afiliacion,
                    "ror": f"https://ror.org/{persona.afiliacion_ror}"
                    if persona.afiliacion_ror
                    else None,
                }
            )
        contribuciones.append(contribucion)
    return contribuciones


def _financiamientos(financiadores: list[Financiador]) -> list[dict]:
    return [
        {
            "institutionName": f.nombre,
            "ror": f"https://ror.org/{f.ror}" if f.ror else None,
            "fundrefDoi": _url_doi(f.funder_id),
            "grantNumber": f.numero_proyecto,
        }
        for f in financiadores
    ]


def _idiomas(principal: str, original: str | None) -> list[dict]:
    if original and original != principal:
        return [
            {
                "languageCode": _idioma(principal),
                "languageRelation": "TRANSLATED_INTO",
                "mainLanguage": True,
            },
            {
                "languageCode": _idioma(original),
                "languageRelation": "TRANSLATED_FROM",
                "mainLanguage": False,
            },
        ]
    return [
        {"languageCode": _idioma(principal), "languageRelation": "ORIGINAL", "mainLanguage": True}
    ]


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
        publicaciones.append({"publicationType": tipo, "isbn": libro.isbn_impreso})
    if libro.isbn_del_pdf:
        publicaciones.append({"publicationType": "PDF", "isbn": libro.isbn_del_pdf})
    if libro.isbn_epub:
        publicaciones.append({"publicationType": "EPUB", "isbn": libro.isbn_epub})
    return publicaciones


def _capitulo(libro: Libro, pieza: Pieza, orden: int, carpeta: Path) -> dict:
    claves = claves_bibtex(libro.referencias)
    citadas = claves_citadas(leer_pieza(pieza, carpeta), claves)
    por_clave = dict(zip(claves, libro.referencias, strict=True))
    obra = {
        "workType": "BOOK_CHAPTER",
        "workStatus": "FORTHCOMING",
        "fullTitle": _titulo_completo(pieza.titulo_visible, pieza.subtitulo),
        "title": pieza.titulo_visible,
        "subtitle": pieza.subtitulo,
        "doi": _url_doi(pieza.doi),
        "publicationDate": libro.fecha_publicacion.isoformat() if libro.fecha_publicacion else None,
        "license": url_licencia(libro.licencia),
        "landingPage": pieza.url or libro.url,
        "longAbstract": pieza.resumen,
        "firstPage": pieza.pagina_inicial,
        "lastPage": pieza.pagina_final,
        "contributions": _contribuciones(libro.autores_de(pieza)),
        "languages": _idiomas(libro.idioma_de(pieza), pieza.idioma_original),
        "fundings": _financiamientos(pieza.financiamiento),
        "subjects": [
            {"subjectType": "KEYWORD", "subjectCode": palabra, "subjectOrdinal": i}
            for i, palabra in enumerate(pieza.palabras_clave, start=1)
        ],
        "references": [_referencia(por_clave[c], i) for i, c in enumerate(citadas, start=1)],
    }
    if pieza.titulo_original:
        obra["originalTitle"] = _titulo_completo(pieza.titulo_original, pieza.subtitulo_original)
    return {"relationType": "HAS_CHILD", "relationOrdinal": orden, "relatedWork": obra}


def generar_thoth(libro: Libro, carpeta: Path) -> dict:
    imagenes, cuadros = _contar(libro, carpeta)
    resumen_corto = (
        libro.resumen if libro.resumen and len(libro.resumen) <= LIMITE_RESUMEN_CORTO else None
    )
    obra = {
        "workType": _TIPO_OBRA[libro.tipo_efectivo],
        "workStatus": "FORTHCOMING",
        "fullTitle": _titulo_completo(libro.titulo, libro.subtitulo),
        "title": libro.titulo,
        "subtitle": libro.subtitulo,
        "edition": libro.edicion,
        "doi": _url_doi(libro.doi),
        "publicationDate": libro.fecha_publicacion.isoformat() if libro.fecha_publicacion else None,
        "place": libro.lugar,
        "license": url_licencia(libro.licencia),
        "copyrightHolder": libro.titular_derechos,
        "landingPage": libro.url,
        "shortAbstract": resumen_corto,
        "longAbstract": libro.resumen,
        "imageCount": imagenes,
        "tableCount": cuadros,
    }
    if libro.titulo_original:
        obra["originalTitle"] = _titulo_completo(libro.titulo_original, libro.subtitulo_original)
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
        "version": 1,
        "imprint": libro.editorial,
        "work": obra,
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
