"""Generacion y validacion del XML de deposito para CrossRef (schema 5.5.0).

A diferencia de gbpublisher (que genera 5.3.1), se usa la version vigente del
esquema, vendorizada en esquemas/crossref_5_5_0/ desde el GitLab oficial de
CrossRef. La validacion es local con `xmlschema` (lxml/libxml2 no puede cargar
este esquema por sus modulos MathML3), asi que el editor sabe si el deposito
es valido ANTES de subirlo, sin depender del sandbox.
"""

import datetime
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import xmlschema
from lxml import etree

from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import RolContribuyente
from jats_pub.modelos.revista import Revista

NS_CROSSREF = "http://www.crossref.org/schema/5.5.0"
_RUTA_ESQUEMA = Path(__file__).resolve().parent / "esquemas" / "crossref_5_5_0"


class DepositoIncompleto(ValueError):
    """Se lanza cuando faltan campos obligatorios para el deposito CrossRef."""


@dataclass(frozen=True)
class ResultadoValidacionCrossref:
    valido: bool
    errores: list[str]


def _campos_faltantes(revista: Revista, articulo: Articulo) -> list[str]:
    faltantes = []
    if not articulo.doi:
        faltantes.append("articulo.doi")
    if not articulo.url:
        faltantes.append("articulo.url (URL de aterrizaje del DOI)")
    if not articulo.fecha_publicacion:
        faltantes.append("articulo.fecha_publicacion")
    if not (revista.issn_electronico or revista.issn_impreso):
        faltantes.append("revista.issn_electronico o revista.issn_impreso")
    if not (revista.depositante_email or revista.email):
        faltantes.append("revista.depositante_email o revista.email")
    return faltantes


def generar_deposito(
    revista: Revista,
    articulo: Articulo,
    marca_tiempo: datetime.datetime | None = None,
) -> str:
    """Construye el XML de deposito CrossRef 5.5.0 para un articulo de revista.

    Lanza DepositoIncompleto con la lista exacta de campos faltantes (requisito
    del spec de Flujo Editorial: "Registro de campos incompletos").
    """
    faltantes = _campos_faltantes(revista, articulo)
    if faltantes:
        raise DepositoIncompleto(
            "Faltan campos obligatorios para el deposito CrossRef: " + ", ".join(faltantes)
        )

    ahora = marca_tiempo or datetime.datetime.now(tz=datetime.UTC)
    nsmap = {None: NS_CROSSREF}

    raiz = etree.Element("doi_batch", nsmap=nsmap, version="5.5.0")

    head = etree.SubElement(raiz, "head")
    etree.SubElement(head, "doi_batch_id").text = ahora.strftime("jatspub_%Y%m%d%H%M%S")
    etree.SubElement(head, "timestamp").text = ahora.strftime("%Y%m%d%H%M%S")
    depositor = etree.SubElement(head, "depositor")
    etree.SubElement(depositor, "depositor_name").text = (
        revista.depositante_nombre or revista.institucion_editora
    )
    etree.SubElement(depositor, "email_address").text = revista.depositante_email or revista.email
    etree.SubElement(head, "registrant").text = revista.registrante or revista.institucion_editora

    body = etree.SubElement(raiz, "body")
    journal = etree.SubElement(body, "journal")

    journal_metadata = etree.SubElement(journal, "journal_metadata", language=revista.idioma)
    etree.SubElement(journal_metadata, "full_title").text = revista.nombre
    if revista.issn_electronico:
        issn_e = etree.SubElement(journal_metadata, "issn", media_type="electronic")
        issn_e.text = revista.issn_electronico
    if revista.issn_impreso:
        issn_p = etree.SubElement(journal_metadata, "issn", media_type="print")
        issn_p.text = revista.issn_impreso

    if articulo.volumen or articulo.numero:
        journal_issue = etree.SubElement(journal, "journal_issue")
        fecha_numero = etree.SubElement(journal_issue, "publication_date", media_type="online")
        etree.SubElement(fecha_numero, "year").text = str(articulo.fecha_publicacion.year)
        if articulo.volumen:
            journal_volume = etree.SubElement(journal_issue, "journal_volume")
            etree.SubElement(journal_volume, "volume").text = articulo.volumen
        if articulo.numero:
            etree.SubElement(journal_issue, "issue").text = articulo.numero

    journal_article = etree.SubElement(journal, "journal_article", publication_type="full_text")
    titles = etree.SubElement(journal_article, "titles")
    etree.SubElement(titles, "title").text = articulo.titulo

    contributors = etree.SubElement(journal_article, "contributors")
    for i, autor in enumerate(articulo.autores):
        if autor.rol != RolContribuyente.AUTOR:
            continue
        person = etree.SubElement(
            contributors,
            "person_name",
            sequence="first" if i == 0 else "additional",
            contributor_role="author",
        )
        etree.SubElement(person, "given_name").text = autor.nombre
        etree.SubElement(person, "surname").text = autor.apellido
        if autor.afiliacion:
            affiliations = etree.SubElement(person, "affiliations")
            institution = etree.SubElement(affiliations, "institution")
            etree.SubElement(institution, "institution_name").text = autor.afiliacion
        if autor.orcid:
            orcid = etree.SubElement(person, "ORCID", authenticated="false")
            orcid.text = f"https://orcid.org/{autor.orcid}"

    fecha = etree.SubElement(journal_article, "publication_date", media_type="online")
    etree.SubElement(fecha, "month").text = f"{articulo.fecha_publicacion.month:02d}"
    etree.SubElement(fecha, "day").text = f"{articulo.fecha_publicacion.day:02d}"
    etree.SubElement(fecha, "year").text = str(articulo.fecha_publicacion.year)

    if articulo.primera_pagina:
        pages = etree.SubElement(journal_article, "pages")
        etree.SubElement(pages, "first_page").text = articulo.primera_pagina
        if articulo.ultima_pagina:
            etree.SubElement(pages, "last_page").text = articulo.ultima_pagina

    doi_data = etree.SubElement(journal_article, "doi_data")
    etree.SubElement(doi_data, "doi").text = articulo.doi
    etree.SubElement(doi_data, "resource").text = articulo.url

    return etree.tostring(raiz, pretty_print=True, xml_declaration=True, encoding="UTF-8").decode(
        "utf-8"
    )


@lru_cache(maxsize=1)
def _esquema_crossref() -> xmlschema.XMLSchema11:
    # XMLSchema11 es obligatorio: el esquema declara vc:minVersion="1.1" y un
    # procesador XSD 1.0 esta OBLIGADO por especificacion a ignorar todo su
    # contenido en silencio (registra 0 elementos y "valida" cualquier cosa).
    # La carga tarda varios segundos (importa JATS publishing y MathML3
    # completos); se cachea para validar N depositos en un lote.
    return xmlschema.XMLSchema11(
        _RUTA_ESQUEMA / "crossref5.5.0.xsd",
        locations={
            "http://www.w3.org/1998/Math/MathML": (
                _RUTA_ESQUEMA / "standard-modules" / "mathml3" / "mathml3.xsd"
            ).as_uri(),
        },
    )


def validar_deposito(deposito_xml: str) -> ResultadoValidacionCrossref:
    """Valida el XML de deposito contra el esquema oficial CrossRef 5.5.0, en local."""
    errores = [str(error) for error in _esquema_crossref().iter_errors(deposito_xml)]
    return ResultadoValidacionCrossref(valido=not errores, errores=errores)
