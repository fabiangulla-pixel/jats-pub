"""Enriquece/corrige el JATS que produce Quarto con datos que Quarto no mapea
bien o no mapea en absoluto:

- Nombre/apellido: Quarto separa el ultimo token del "name" completo como
  surname, lo que rompe apellidos compuestos hispanos (p. ej. "Rojas Delgado"
  queda partido como given-names="Maria Fernanda Rojas", surname="Delgado").
  Se corrige por posicion usando el Autor.nombre/Autor.apellido reales.
- article-type: Quarto no expone un YAML estandar para esto; se fija segun
  Articulo.tipo_articulo.
- <permissions>: Quarto no genera bloque de licencia; se agrega desde
  Revista.licencia.
- <trans-abstract>: JATS permite un resumen adicional en otro idioma
  (xml:lang); se agrega si el articulo tiene resumen_en.
- <journal-meta>/<article-id doi>: Quarto no recibe datos de la REVISTA en su
  YAML (solo del articulo), asi que nunca escribe ISSN ni el DOI del articulo
  — un vacio real que rompe indexacion, no solo un detalle de SciELO. Se
  inyectan aqui desde Revista/Articulo.
- <history>: Quarto no tiene forma de expresar fecha de recepcion/aceptacion;
  se arma desde Articulo.fecha_recepcion/fecha_aceptacion. SciELO lo pide
  (chequeo "historia_recepcion_aceptacion" en indexadores/scielo.py).
"""

from lxml import etree

from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.revista import Revista

NS_XML = "http://www.w3.org/XML/1998/namespace"

_LICENCIAS_URL = {
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC-BY-SA-4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC-BY-NC-4.0": "https://creativecommons.org/licenses/by-nc/4.0/",
}


def _agregar_journal_meta(raiz: etree._Element, revista: Revista) -> None:
    front = raiz.find("front")
    if front is None:
        return

    journal_meta = front.find("journal-meta")
    if journal_meta is None:
        journal_meta = etree.Element("journal-meta")
        front.insert(0, journal_meta)
    else:
        # Vaciar lo que Quarto haya dejado (por ejemplo un journal-meta vacio)
        # para no duplicar si esta funcion se corre mas de una vez.
        for hijo in list(journal_meta):
            journal_meta.remove(hijo)

    titulo_grupo = etree.SubElement(journal_meta, "journal-title-group")
    titulo = etree.SubElement(titulo_grupo, "journal-title")
    titulo.text = revista.nombre

    if revista.issn_electronico:
        issn_e = etree.SubElement(journal_meta, "issn", **{"pub-type": "epub"})
        issn_e.text = revista.issn_electronico
    if revista.issn_impreso:
        issn_p = etree.SubElement(journal_meta, "issn", **{"pub-type": "ppub"})
        issn_p.text = revista.issn_impreso

    publisher = etree.SubElement(journal_meta, "publisher")
    publisher_name = etree.SubElement(publisher, "publisher-name")
    publisher_name.text = revista.institucion_editora


def _agregar_article_id_doi(raiz: etree._Element, articulo: Articulo) -> None:
    if not articulo.doi:
        return
    article_meta = raiz.find(".//article-meta")
    if article_meta is None:
        return
    if article_meta.find("article-id[@pub-id-type='doi']") is not None:
        return

    article_id = etree.Element("article-id", **{"pub-id-type": "doi"})
    article_id.text = articulo.doi
    # article-id debe ser el primer hijo de article-meta segun el modelo JATS.
    article_meta.insert(0, article_id)


def _corregir_nombres_autores(raiz: etree._Element, articulo: Articulo) -> None:
    contribs = raiz.findall(".//contrib-group/contrib[@contrib-type='author']")
    for contrib, autor in zip(contribs, articulo.autores, strict=False):
        nombre_el = contrib.find("name")
        if nombre_el is None:
            continue
        surname = nombre_el.find("surname")
        given_names = nombre_el.find("given-names")
        if surname is not None:
            surname.text = autor.apellido
        if given_names is not None:
            given_names.text = autor.nombre


def _fijar_article_type(raiz: etree._Element, articulo: Articulo) -> None:
    raiz.set("article-type", articulo.tipo_articulo.value)


def _agregar_fecha_history(historia: etree._Element, tipo: str, fecha) -> None:
    date_el = etree.SubElement(historia, "date", **{"date-type": tipo})
    etree.SubElement(date_el, "day").text = f"{fecha.day:02d}"
    etree.SubElement(date_el, "month").text = f"{fecha.month:02d}"
    etree.SubElement(date_el, "year").text = str(fecha.year)


def _agregar_history(raiz: etree._Element, articulo: Articulo) -> None:
    if not articulo.fecha_recepcion and not articulo.fecha_aceptacion:
        return
    article_meta = raiz.find(".//article-meta")
    if article_meta is None:
        return
    if article_meta.find("history") is not None:
        return

    historia = etree.Element("history")
    if articulo.fecha_recepcion:
        _agregar_fecha_history(historia, "received", articulo.fecha_recepcion)
    if articulo.fecha_aceptacion:
        _agregar_fecha_history(historia, "accepted", articulo.fecha_aceptacion)

    # Orden exigido por el modelo de contenido de JATS: ... history?,
    # pub-history?, permissions?, self-uri*, ..., abstract* ... Insertarlo
    # antes de permissions/abstract (lo que exista primero) o al final.
    permissions = article_meta.find("permissions")
    abstract_es = article_meta.find("abstract")
    if permissions is not None:
        permissions.addprevious(historia)
    elif abstract_es is not None:
        abstract_es.addprevious(historia)
    else:
        article_meta.append(historia)


def _agregar_permisos(raiz: etree._Element, licencia: str) -> None:
    article_meta = raiz.find(".//article-meta")
    if article_meta is None:
        return
    if article_meta.find("permissions") is not None:
        return

    permissions = etree.Element("permissions")
    license_el = etree.SubElement(permissions, "license")
    url_licencia = _LICENCIAS_URL.get(licencia)
    if url_licencia:
        license_el.set("{http://www.w3.org/1999/xlink}href", url_licencia)
    license_p = etree.SubElement(license_el, "license-p")
    license_p.text = licencia

    # Orden exigido por el modelo de contenido de JATS: ... history?,
    # permissions?, self-uri*, abstract* ... Insertarlo al final de
    # <article-meta> (despues de abstract/kwd-group) rompe el orden y la
    # validacion XSD lo rechaza.
    historia = article_meta.find("history")
    abstract_es = article_meta.find("abstract")
    if historia is not None:
        historia.addnext(permissions)
    elif abstract_es is not None:
        abstract_es.addprevious(permissions)
    else:
        article_meta.append(permissions)


def _envolver_texto_suelto_en_p(elemento: etree._Element) -> None:
    """JATS exige que <abstract>/<trans-abstract> tengan contenido element-only:
    si Quarto dejo el resumen como texto directo (sin <p>), se envuelve.
    """
    if elemento.text and elemento.text.strip() and len(elemento) == 0:
        texto = elemento.text
        elemento.text = None
        p = etree.SubElement(elemento, "p")
        p.text = texto.strip()


def _agregar_trans_abstract(raiz: etree._Element, articulo: Articulo) -> None:
    article_meta = raiz.find(".//article-meta")
    if article_meta is None:
        return

    abstract_es = article_meta.find("abstract")
    if abstract_es is not None:
        _envolver_texto_suelto_en_p(abstract_es)

    if not articulo.resumen_en:
        return
    if article_meta.find("trans-abstract") is not None:
        return

    trans_abstract = etree.Element("trans-abstract")
    trans_abstract.set(f"{{{NS_XML}}}lang", "en")
    p = etree.SubElement(trans_abstract, "p")
    p.text = articulo.resumen_en

    if abstract_es is not None:
        abstract_es.addnext(trans_abstract)
    else:
        article_meta.append(trans_abstract)


def enriquecer_jats(jats_xml: str, articulo: Articulo, revista: Revista) -> str:
    """Aplica todas las correcciones/enriquecimientos y devuelve el XML final."""
    parser = etree.XMLParser(remove_blank_text=False)
    raiz = etree.fromstring(jats_xml.encode("utf-8"), parser=parser)

    _agregar_journal_meta(raiz, revista)
    _agregar_article_id_doi(raiz, articulo)
    _corregir_nombres_autores(raiz, articulo)
    _fijar_article_type(raiz, articulo)
    _agregar_history(raiz, articulo)
    _agregar_permisos(raiz, revista.licencia)
    _agregar_trans_abstract(raiz, articulo)

    doctype = (
        '<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving '
        'and Interchange DTD v1.2 20190208//EN" "JATS-archivearticle1.dtd">'
    )
    cuerpo = etree.tostring(raiz, pretty_print=True, encoding="unicode")
    return f'<?xml version="1.0" encoding="utf-8" ?>\n{doctype}\n\n{cuerpo}'
