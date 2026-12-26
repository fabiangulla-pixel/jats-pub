"""Generacion, validacion y envio del XML de deposito para CrossRef (schema 5.5.0).

A diferencia de gbpublisher (que genera 5.4.0), se usa la version vigente del
esquema, vendorizada en esquemas/crossref_5_5_0/ desde el GitLab oficial de
CrossRef. La validacion es local con `xmlschema` (lxml/libxml2 no puede cargar
este esquema por sus modulos MathML3), asi que el editor sabe si el deposito
es valido ANTES de subirlo, sin depender del sandbox.

Ademas de los datos minimos (titulo, autores, fecha, DOI), el deposito lleva
lo que Crossref distribuye a todos los que consumen sus metadatos:

- resumenes (jats:abstract) en cada idioma;
- afiliaciones con ROR y ORCID de cada autor;
- financiamiento (fundref) con Funder ID o ROR y numero de proyecto;
- licencia (AccessIndicators), sin la cual la reutilizacion no es legible
  por maquina;
- fecha de aceptacion;
- lista de referencias (citation_list), que es lo que activa "Cited-by" y
  los conteos de citas.
"""

import datetime
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import requests
import xmlschema
from lxml import etree

from jats_pub.canonico.bibliografia import claves_bibtex
from jats_pub.identificadores import url_ror
from jats_pub.licencias import url_licencia
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia, TipoReferencia
from jats_pub.modelos.revista import Revista

NS_CROSSREF = "http://www.crossref.org/schema/5.5.0"
NS_JATS = "http://www.ncbi.nlm.nih.gov/JATS1"
NS_FUNDREF = "http://www.crossref.org/fundref.xsd"
NS_AI = "http://www.crossref.org/AccessIndicators.xsd"
NS_XML = "http://www.w3.org/XML/1998/namespace"
_RUTA_ESQUEMA = Path(__file__).resolve().parent / "esquemas" / "crossref_5_5_0"

URL_DEPOSITO_PRODUCCION = "https://doi.crossref.org/servlet/deposit"
URL_DEPOSITO_PRUEBA = "https://test.crossref.org/servlet/deposit"

_ROL_CROSSREF = {
    RolContribuyente.AUTOR: "author",
    RolContribuyente.EDITOR: "editor",
    RolContribuyente.TRADUCTOR: "translator",
}

_TIPO_CITA_CROSSREF = {
    TipoReferencia.REVISTA: "journal_article",
    TipoReferencia.LIBRO: "book",
    TipoReferencia.TESIS: "dissertation",
    TipoReferencia.INFORME: "report",
    TipoReferencia.CONGRESO: "conference_paper",
    TipoReferencia.DATOS: "dataset",
    TipoReferencia.SOFTWARE: "software",
    TipoReferencia.WEB: "web_resource",
    TipoReferencia.PREPRINT: "preprint",
    TipoReferencia.OTRO: "other",
}


class DepositoIncompleto(ValueError):
    """Se lanza cuando faltan campos obligatorios para el deposito CrossRef."""


@dataclass(frozen=True)
class ResultadoValidacionCrossref:
    valido: bool
    errores: list[str]


@dataclass(frozen=True)
class RespuestaCrossref:
    exito: bool
    detalle: str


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


def _sub(padre: etree._Element, tag: str, texto: str | None = None, **attrs) -> etree._Element:
    elemento = etree.SubElement(padre, tag, **attrs)
    if texto is not None:
        elemento.text = texto
    return elemento


def _fecha(padre: etree._Element, tag: str, fecha: datetime.date) -> None:
    elemento = _sub(padre, tag, None, media_type="online")
    _sub(elemento, "month", f"{fecha.month:02d}")
    _sub(elemento, "day", f"{fecha.day:02d}")
    _sub(elemento, "year", str(fecha.year))


def _contribuyentes(journal_article: etree._Element, autores: list[Autor]) -> None:
    depositables = [a for a in autores if a.rol in _ROL_CROSSREF]
    if not depositables:
        return
    contributors = _sub(journal_article, "contributors")
    primero_puesto = False
    for autor in depositables:
        rol = _ROL_CROSSREF[autor.rol]
        es_primero = rol == "author" and not primero_puesto
        primero_puesto = primero_puesto or es_primero
        person = _sub(
            contributors,
            "person_name",
            None,
            sequence="first" if es_primero else "additional",
            contributor_role=rol,
        )
        _sub(person, "given_name", autor.nombre)
        _sub(person, "surname", autor.apellido)
        if autor.afiliacion or autor.afiliacion_ror:
            affiliations = _sub(person, "affiliations")
            institution = _sub(affiliations, "institution")
            if autor.afiliacion:
                _sub(institution, "institution_name", autor.afiliacion)
            if autor.afiliacion_ror:
                _sub(institution, "institution_id", url_ror(autor.afiliacion_ror), type="ror")
        if autor.orcid:
            _sub(person, "ORCID", f"https://orcid.org/{autor.orcid}", authenticated="false")


def _resumenes(journal_article: etree._Element, articulo: Articulo, idioma: str) -> None:
    for texto, lang in ((articulo.resumen_es, idioma), (articulo.resumen_en, "en")):
        if not texto:
            continue
        abstract = _sub(journal_article, f"{{{NS_JATS}}}abstract", None)
        abstract.set(f"{{{NS_XML}}}lang", lang)
        _sub(abstract, f"{{{NS_JATS}}}p", texto)


def _fundref(journal_article: etree._Element, financiamiento: list[Financiador]) -> None:
    if not financiamiento:
        return
    programa = _sub(journal_article, f"{{{NS_FUNDREF}}}program", None, name="fundref")
    assertion = f"{{{NS_FUNDREF}}}assertion"
    for financiador in financiamiento:
        grupo = _sub(programa, assertion, None, name="fundgroup")
        if financiador.ror and not financiador.funder_id:
            _sub(grupo, assertion, url_ror(financiador.ror), name="ror")
        else:
            nombre = _sub(grupo, assertion, financiador.nombre, name="funder_name")
            if financiador.funder_id:
                _sub(
                    nombre,
                    assertion,
                    financiador.identificador_url,
                    name="funder_identifier",
                )
        if financiador.numero_proyecto:
            _sub(grupo, assertion, financiador.numero_proyecto, name="award_number")


def _licencia(journal_article: etree._Element, spdx: str, fecha: datetime.date | None) -> None:
    url = url_licencia(spdx)
    if not url:
        return
    programa = _sub(journal_article, f"{{{NS_AI}}}program", None, name="AccessIndicators")
    _sub(programa, f"{{{NS_AI}}}free_to_read")
    atributos = {"applies_to": "vor"}
    if fecha:
        atributos["start_date"] = fecha.isoformat()
    _sub(programa, f"{{{NS_AI}}}license_ref", url, **atributos)


def _cita_no_estructurada(referencia: Referencia) -> str:
    partes = [f"{referencia.autores} ({referencia.anio}). {referencia.titulo}. {referencia.fuente}"]
    if referencia.volumen:
        volumen = referencia.volumen
        if referencia.numero:
            volumen += f"({referencia.numero})"
        partes.append(volumen)
    if referencia.paginas:
        partes.append(referencia.paginas)
    texto = ", ".join(partes) + "."
    if referencia.doi:
        texto += f" https://doi.org/{referencia.doi}"
    return texto


def _citas(journal_article: etree._Element, referencias: list[Referencia]) -> None:
    if not referencias:
        return
    lista = _sub(journal_article, "citation_list")
    for referencia, clave in zip(referencias, claves_bibtex(referencias), strict=True):
        cita = _sub(
            lista, "citation", None, key=f"ref-{clave}", type=_TIPO_CITA_CROSSREF[referencia.tipo]
        )
        if referencia.issn:
            _sub(cita, "issn", referencia.issn)
        if referencia.tipo == TipoReferencia.REVISTA:
            _sub(cita, "journal_title", referencia.fuente)
        primer_autor = referencia.autores.split(" and ")[0].split(";")[0].strip()
        if primer_autor:
            _sub(cita, "author", primer_autor)
        if referencia.volumen:
            _sub(cita, "volume", referencia.volumen)
        if referencia.numero:
            _sub(cita, "issue", referencia.numero)
        if referencia.pagina_inicial:
            _sub(cita, "first_page", referencia.pagina_inicial)
        _sub(cita, "cYear", str(referencia.anio))
        if referencia.doi:
            _sub(cita, "doi", referencia.doi)
        if referencia.tipo == TipoReferencia.LIBRO:
            _sub(cita, "volume_title", referencia.titulo)
        else:
            _sub(cita, "article_title", referencia.titulo)
        _sub(cita, "unstructured_citation", _cita_no_estructurada(referencia))


def _lote(
    ahora: datetime.datetime, depositante: str, email: str | None, registrante: str
) -> tuple[etree._Element, etree._Element]:
    """<doi_batch> con su <head>; devuelve la raiz y el <body> vacio."""
    nsmap = {None: NS_CROSSREF, "jats": NS_JATS, "fr": NS_FUNDREF, "ai": NS_AI}
    raiz = etree.Element("doi_batch", nsmap=nsmap, version="5.5.0")
    head = _sub(raiz, "head")
    _sub(head, "doi_batch_id", ahora.strftime("jatspub_%Y%m%d%H%M%S"))
    _sub(head, "timestamp", ahora.strftime("%Y%m%d%H%M%S"))
    depositor = _sub(head, "depositor")
    _sub(depositor, "depositor_name", depositante)
    _sub(depositor, "email_address", email)
    _sub(head, "registrant", registrante)
    return raiz, _sub(raiz, "body")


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
    assert articulo.fecha_publicacion is not None

    ahora = marca_tiempo or datetime.datetime.now(tz=datetime.UTC)

    raiz, body = _lote(
        ahora,
        revista.depositante_nombre or revista.institucion_editora,
        revista.depositante_email or revista.email,
        revista.registrante or revista.institucion_editora,
    )
    journal = _sub(body, "journal")

    journal_metadata = _sub(journal, "journal_metadata", None, language=revista.idioma)
    _sub(journal_metadata, "full_title", revista.nombre)
    if revista.abreviatura:
        _sub(journal_metadata, "abbrev_title", revista.abreviatura)
    if revista.issn_electronico:
        _sub(journal_metadata, "issn", revista.issn_electronico, media_type="electronic")
    if revista.issn_impreso:
        _sub(journal_metadata, "issn", revista.issn_impreso, media_type="print")

    if articulo.volumen or articulo.numero:
        journal_issue = _sub(journal, "journal_issue")
        fecha_numero = _sub(journal_issue, "publication_date", None, media_type="online")
        _sub(fecha_numero, "year", str(articulo.fecha_publicacion.year))
        if articulo.volumen:
            journal_volume = _sub(journal_issue, "journal_volume")
            _sub(journal_volume, "volume", articulo.volumen)
        if articulo.numero:
            _sub(journal_issue, "issue", articulo.numero)

    journal_article = _sub(
        journal, "journal_article", None, publication_type="full_text", language=revista.idioma
    )
    titles = _sub(journal_article, "titles")
    _sub(titles, "title", articulo.titulo)
    if articulo.subtitulo:
        _sub(titles, "subtitle", articulo.subtitulo)

    _contribuyentes(journal_article, articulo.autores)
    _resumenes(journal_article, articulo, revista.idioma)
    _fecha(journal_article, "publication_date", articulo.fecha_publicacion)
    if articulo.fecha_aceptacion:
        _fecha(journal_article, "acceptance_date", articulo.fecha_aceptacion)

    if articulo.primera_pagina:
        pages = _sub(journal_article, "pages")
        _sub(pages, "first_page", articulo.primera_pagina)
        if articulo.ultima_pagina:
            _sub(pages, "last_page", articulo.ultima_pagina)

    _fundref(journal_article, articulo.financiamiento)
    _licencia(journal_article, revista.licencia, articulo.fecha_publicacion)

    doi_data = _sub(journal_article, "doi_data")
    _sub(doi_data, "doi", articulo.doi)
    _sub(doi_data, "resource", articulo.url)

    _citas(journal_article, articulo.referencias)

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


def enviar_deposito(
    deposito_xml: str,
    usuario: str,
    clave: str,
    prueba: bool = True,
    nombre_archivo: str = "deposito.xml",
    timeout: int = 60,
) -> RespuestaCrossref:
    """Sube el deposito al servicio de Crossref (HTTPS POST, operation=doMDUpload).

    `prueba=True` usa test.crossref.org: los DOI no se registran de verdad.
    Crossref responde 200 cuando RECIBE el archivo; el resultado del proceso
    (aceptado o con errores) llega despues por correo al depositante.
    """
    url = URL_DEPOSITO_PRUEBA if prueba else URL_DEPOSITO_PRODUCCION
    respuesta = requests.post(
        url,
        data={"operation": "doMDUpload", "login_id": usuario, "login_passwd": clave},
        files={"fname": (nombre_archivo, deposito_xml.encode("utf-8"), "application/xml")},
        timeout=timeout,
    )
    if respuesta.status_code == 200:
        return RespuestaCrossref(
            exito=True,
            detalle=(
                "Crossref recibio el deposito"
                + (" (servidor de PRUEBA)" if prueba else "")
                + ": el resultado llega por correo al depositante."
            ),
        )
    return RespuestaCrossref(
        exito=False, detalle=f"HTTP {respuesta.status_code}: {respuesta.text[:500]}"
    )
