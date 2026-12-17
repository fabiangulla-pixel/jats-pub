"""Enriquece/corrige el JATS que produce Quarto con datos que Quarto no mapea
bien o no mapea en absoluto. Todo lo que se agrega sale de los modelos
(Revista/Articulo), no de adivinar sobre el XML:

- <journal-meta>: Quarto no recibe datos de la REVISTA, asi que nunca escribe
  ISSN, abreviatura ni editorial. Se reconstruye entero.
- <article-id doi>, article-type y xml:lang del articulo.
- Titulo: subtitulo y <trans-title-group> en ingles.
- Contribuyentes: nombre/apellido reales (Quarto parte "Rojas Delgado" como
  given-names="... Rojas", surname="Delgado"), contrib-type segun el rol, ORCID
  como URL (JATS4R), roles CRediT, autor de correspondencia y ROR de la
  afiliacion.
- <author-notes>: correspondencia y declaracion de conflicto de intereses.
- <pub-date>, <volume>, <issue>, <fpage>, <lpage>: Quarto no los escribe, y sin
  pub-date SciELO rechaza el paquete.
- <history>: Quarto deja un <history/> VACIO. La version anterior veia que ya
  existia y no agregaba las fechas, de modo que recepcion/aceptacion nunca
  llegaban al XML aunque estuvieran en el YAML.
- <permissions> con la URL de la licencia (catalogo SPDX de licencias.py).
- <trans-abstract> y <kwd-group xml:lang="en">.
- <funding-group> con financiador, identificador y numero de proyecto.
- <ref-list>: Quarto solo incluye las referencias CITADAS en el texto; las que
  estan en los metadatos pero no se citan desaparecian del XML. Se arma la
  lista completa con <element-citation> estructurado, conservando los id
  `ref-<clave>` que usan las citas del cuerpo.

Cada elemento se inserta en la posicion que exige el modelo de contenido de
JATS 1.2 (`_insertar_en_orden`), no al final: el XSD rechaza el orden
equivocado aunque el contenido este completo.
"""

import re

from lxml import etree

from jats_pub.canonico.bibliografia import claves_bibtex
from jats_pub.identificadores import url_ror
from jats_pub.licencias import url_licencia
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.credit import URL_VOCABULARIO_CREDIT
from jats_pub.modelos.referencia import Referencia, TipoReferencia
from jats_pub.modelos.revista import Revista

NS_XML = "http://www.w3.org/XML/1998/namespace"
NS_XLINK = "http://www.w3.org/1999/xlink"
_XML_LANG = f"{{{NS_XML}}}lang"
_XLINK_HREF = f"{{{NS_XLINK}}}href"

# Modelo de contenido de <article-meta> en JATS Archiving 1.2. Los elementos
# de un mismo rango pueden alternarse entre si (contrib-group/aff).
_ORDEN_ARTICLE_META: tuple[tuple[str, ...], ...] = (
    ("article-id",),
    ("article-version", "article-version-alternatives"),
    ("article-categories",),
    ("title-group",),
    ("contrib-group", "aff", "aff-alternatives"),
    ("author-notes",),
    ("pub-date", "pub-date-not-available"),
    ("volume",),
    ("volume-id",),
    ("volume-series",),
    ("issue",),
    ("issue-id",),
    ("issue-title",),
    ("issue-sponsor",),
    ("issue-part",),
    ("volume-issue-group",),
    ("isbn",),
    ("supplement",),
    ("fpage",),
    ("lpage",),
    ("page-range",),
    ("elocation-id",),
    ("email", "ext-link", "uri", "product", "supplementary-material"),
    ("history",),
    ("pub-history",),
    ("permissions",),
    ("self-uri",),
    ("related-article", "related-object"),
    ("abstract",),
    ("trans-abstract",),
    ("kwd-group",),
    ("funding-group",),
    ("support-group",),
    ("conference",),
    ("counts",),
    ("custom-meta-group",),
)
_RANGO = {tag: i for i, grupo in enumerate(_ORDEN_ARTICLE_META) for tag in grupo}

# Elementos con texto mixto: dentro de ellos los espacios son contenido.
_CONTENIDO_MIXTO = frozenset(
    {
        "p",
        "article-title",
        "subtitle",
        "trans-title",
        "corresp",
        "institution",
        "license-p",
        "title",
        "kwd",
        "string-name",
        "source",
        "aff",
        "mixed-citation",
    }
)

_SEPARADOR_AUTORES = re.compile(r"\s+and\s+|\s*;\s*|\s+&\s+|\s+y\s+")


def _insertar_en_orden(article_meta: etree._Element, elemento: etree._Element) -> None:
    """Inserta `elemento` antes del primer hijo que deba ir despues de el."""
    rango = _RANGO[elemento.tag]
    for hijo in article_meta:
        if not isinstance(hijo.tag, str):
            continue
        if _RANGO.get(hijo.tag, -1) > rango:
            hijo.addprevious(elemento)
            return
    article_meta.append(elemento)


def _sub(padre: etree._Element, tag: str, texto: str | None = None, **attrs) -> etree._Element:
    elemento = etree.SubElement(padre, tag, **attrs)
    if texto is not None:
        elemento.text = texto
    return elemento


# -- journal-meta ---------------------------------------------------------------


def _agregar_journal_meta(front: etree._Element, revista: Revista) -> None:
    journal_meta = front.find("journal-meta")
    if journal_meta is None:
        journal_meta = etree.Element("journal-meta")
        front.insert(0, journal_meta)
    else:
        # Vaciar lo que Quarto haya dejado para no duplicar si esta funcion se
        # corre mas de una vez sobre el mismo XML.
        for hijo in list(journal_meta):
            journal_meta.remove(hijo)

    titulo_grupo = _sub(journal_meta, "journal-title-group")
    _sub(titulo_grupo, "journal-title", revista.nombre)
    if revista.abreviatura:
        _sub(titulo_grupo, "abbrev-journal-title", revista.abreviatura, **{"abbrev-type": "pubmed"})

    if revista.issn_electronico:
        _sub(journal_meta, "issn", revista.issn_electronico, **{"pub-type": "epub"})
    if revista.issn_impreso:
        _sub(journal_meta, "issn", revista.issn_impreso, **{"pub-type": "ppub"})

    publisher = _sub(journal_meta, "publisher")
    _sub(publisher, "publisher-name", revista.institucion_editora)


# -- article-meta: identificacion y titulo -------------------------------------


def _agregar_article_id_doi(article_meta: etree._Element, articulo: Articulo) -> None:
    if not articulo.doi or article_meta.find("article-id[@pub-id-type='doi']") is not None:
        return
    article_id = etree.Element("article-id", **{"pub-id-type": "doi"})
    article_id.text = articulo.doi
    article_meta.insert(0, article_id)


def _completar_titulos(article_meta: etree._Element, articulo: Articulo) -> None:
    title_group = article_meta.find("title-group")
    if title_group is None:
        title_group = etree.Element("title-group")
        _sub(title_group, "article-title", articulo.titulo)
        _insertar_en_orden(article_meta, title_group)

    titulo = title_group.find("article-title")
    if articulo.subtitulo and title_group.find("subtitle") is None and titulo is not None:
        subtitulo = etree.Element("subtitle")
        subtitulo.text = articulo.subtitulo
        titulo.addnext(subtitulo)

    if articulo.titulo_en and title_group.find("trans-title-group") is None:
        trans = etree.Element("trans-title-group", **{_XML_LANG: "en"})
        _sub(trans, "trans-title", articulo.titulo_en)
        # trans-title-group va despues de article-title/subtitle y antes de
        # alt-title/fn-group.
        siguiente = title_group.find("alt-title")
        if siguiente is None:
            siguiente = title_group.find("fn-group")
        if siguiente is not None:
            siguiente.addprevious(trans)
        else:
            title_group.append(trans)


# -- contribuyentes ---------------------------------------------------------------


def _ids_aff(contrib: etree._Element) -> list[str]:
    return [x.get("rid") for x in contrib.findall("xref[@ref-type='aff']") if x.get("rid")]


def _agregar_ror_a_aff(raiz: etree._Element, aff_id: str, ror: str) -> None:
    aff = raiz.find(f".//aff[@id='{aff_id}']")
    if aff is None or aff.find(".//institution-id") is not None:
        return
    wrap = aff.find("institution-wrap")
    if wrap is None:
        institucion = aff.find("institution")
        wrap = etree.Element("institution-wrap")
        if institucion is not None:
            institucion.addprevious(wrap)
            wrap.append(institucion)
        else:
            aff.append(wrap)
    _sub(wrap, "institution-id", url_ror(ror), **{"institution-id-type": "ror"})


def _corregir_contribuyentes(
    raiz: etree._Element, article_meta: etree._Element, articulo: Articulo
) -> None:
    contribs = article_meta.findall("contrib-group/contrib")
    for contrib, autor in zip(contribs, articulo.autores, strict=False):
        contrib.set("contrib-type", autor.rol.value)

        nombre_el = contrib.find("name")
        if nombre_el is not None:
            surname = nombre_el.find("surname")
            given_names = nombre_el.find("given-names")
            if surname is not None:
                surname.text = autor.apellido
            if given_names is not None:
                given_names.text = autor.nombre

        contrib_id = contrib.find("contrib-id[@contrib-id-type='orcid']")
        if autor.orcid:
            if contrib_id is None:
                contrib_id = etree.Element("contrib-id", **{"contrib-id-type": "orcid"})
                contrib.insert(0, contrib_id)
            contrib_id.text = f"https://orcid.org/{autor.orcid}"

        _agregar_roles_credit(contrib, autor)

        if autor.correspondencia:
            contrib.set("corresp", "yes")
            if contrib.find("xref[@ref-type='corresp']") is None:
                _sub(contrib, "xref", None, **{"ref-type": "corresp", "rid": "cor1"})

        if autor.afiliacion_ror:
            for aff_id in _ids_aff(contrib):
                _agregar_ror_a_aff(raiz, aff_id, autor.afiliacion_ror)


def _agregar_roles_credit(contrib: etree._Element, autor: Autor) -> None:
    if not autor.roles_credit or contrib.find("role[@vocab='credit']") is not None:
        return
    for rol in autor.roles_credit:
        _sub(
            contrib,
            "role",
            rol.nombre_en,
            vocab="credit",
            **{
                "vocab-identifier": URL_VOCABULARIO_CREDIT,
                "vocab-term": rol.nombre_en,
                "vocab-term-identifier": rol.url,
            },
        )


def _agregar_author_notes(article_meta: etree._Element, articulo: Articulo) -> None:
    correspondiente = next((a for a in articulo.autores if a.correspondencia), None)
    if correspondiente is None and not articulo.conflicto_intereses:
        return
    if article_meta.find("author-notes") is not None:
        return

    notas = etree.Element("author-notes")
    if correspondiente is not None:
        corresp = _sub(notas, "corresp", None, id="cor1")
        corresp.text = f"Autor de correspondencia: {correspondiente.nombre_completo}"
        if correspondiente.email:
            corresp.text += ". "
            _sub(corresp, "email", correspondiente.email)
    if articulo.conflicto_intereses:
        nota = _sub(notas, "fn", None, **{"fn-type": "coi-statement"})
        _sub(nota, "p", articulo.conflicto_intereses)
    _insertar_en_orden(article_meta, notas)


# -- fechas y numeracion ---------------------------------------------------------


def _agregar_fecha(padre: etree._Element, fecha, con_dia: bool = True) -> None:
    if con_dia:
        _sub(padre, "day", f"{fecha.day:02d}")
        _sub(padre, "month", f"{fecha.month:02d}")
    _sub(padre, "year", str(fecha.year))


def _agregar_publicacion(article_meta: etree._Element, articulo: Articulo) -> None:
    if articulo.fecha_publicacion and article_meta.find("pub-date") is None:
        fecha = articulo.fecha_publicacion
        pub_date = etree.Element(
            "pub-date",
            **{
                "publication-format": "electronic",
                "date-type": "pub",
                "iso-8601-date": fecha.isoformat(),
            },
        )
        _agregar_fecha(pub_date, fecha)
        _insertar_en_orden(article_meta, pub_date)
        if articulo.volumen or articulo.numero:
            coleccion = etree.Element(
                "pub-date", **{"publication-format": "electronic", "date-type": "collection"}
            )
            _agregar_fecha(coleccion, fecha, con_dia=False)
            _insertar_en_orden(article_meta, coleccion)

    for tag, valor in (
        ("volume", articulo.volumen),
        ("issue", articulo.numero),
        ("fpage", articulo.primera_pagina),
        ("lpage", articulo.ultima_pagina),
    ):
        if valor and article_meta.find(tag) is None:
            elemento = etree.Element(tag)
            elemento.text = valor
            _insertar_en_orden(article_meta, elemento)


def _agregar_history(article_meta: etree._Element, articulo: Articulo) -> None:
    if not articulo.fecha_recepcion and not articulo.fecha_aceptacion:
        # Un <history/> vacio no aporta nada y algunos validadores lo marcan.
        historia = article_meta.find("history")
        if historia is not None and len(historia) == 0:
            article_meta.remove(historia)
        return

    historia = article_meta.find("history")
    if historia is not None and historia.find("date") is not None:
        return
    if historia is None:
        historia = etree.Element("history")
        _insertar_en_orden(article_meta, historia)

    for tipo, fecha in (
        ("received", articulo.fecha_recepcion),
        ("accepted", articulo.fecha_aceptacion),
    ):
        if fecha:
            date_el = _sub(
                historia, "date", None, **{"date-type": tipo, "iso-8601-date": fecha.isoformat()}
            )
            _agregar_fecha(date_el, fecha)


# -- licencia, resumenes, palabras clave, financiamiento -------------------------


def _agregar_permisos(article_meta: etree._Element, revista: Revista) -> None:
    if article_meta.find("permissions") is not None:
        return
    permissions = etree.Element("permissions")
    license_el = _sub(permissions, "license")
    url = url_licencia(revista.licencia)
    if url:
        license_el.set(_XLINK_HREF, url)
        license_el.set("license-type", "open-access")
    _sub(license_el, "license-p", revista.licencia)
    _insertar_en_orden(article_meta, permissions)


def _envolver_texto_suelto_en_p(elemento: etree._Element) -> None:
    """JATS exige que <abstract>/<trans-abstract> tengan contenido element-only:
    si Quarto dejo el resumen como texto directo (sin <p>), se envuelve.
    """
    if elemento.text and elemento.text.strip() and len(elemento) == 0:
        texto = elemento.text
        elemento.text = None
        _sub(elemento, "p", texto.strip())


def _agregar_resumenes(article_meta: etree._Element, articulo: Articulo, revista: Revista) -> None:
    abstract = article_meta.find("abstract")
    if abstract is not None:
        _envolver_texto_suelto_en_p(abstract)

    if articulo.resumen_en and article_meta.find("trans-abstract") is None:
        trans_abstract = etree.Element("trans-abstract", **{_XML_LANG: "en"})
        _sub(trans_abstract, "p", articulo.resumen_en)
        _insertar_en_orden(article_meta, trans_abstract)


def _agregar_palabras_clave(
    article_meta: etree._Element, articulo: Articulo, revista: Revista
) -> None:
    grupos = article_meta.findall("kwd-group")
    for grupo in grupos:
        if grupo.get(_XML_LANG) is None:
            grupo.set(_XML_LANG, revista.idioma)

    if not grupos and articulo.palabras_clave_es:
        grupo = etree.Element(
            "kwd-group", **{"kwd-group-type": "author", _XML_LANG: revista.idioma}
        )
        for palabra in articulo.palabras_clave_es:
            _sub(grupo, "kwd", palabra)
        _insertar_en_orden(article_meta, grupo)

    ya_hay_en = article_meta.find(f"kwd-group[@{_XML_LANG}='en']") is not None
    if articulo.palabras_clave_en and not ya_hay_en:
        grupo_en = etree.Element("kwd-group", **{"kwd-group-type": "author", _XML_LANG: "en"})
        for palabra in articulo.palabras_clave_en:
            _sub(grupo_en, "kwd", palabra)
        _insertar_en_orden(article_meta, grupo_en)


def _agregar_financiamiento(article_meta: etree._Element, articulo: Articulo) -> None:
    if not articulo.financiamiento or article_meta.find("funding-group") is not None:
        return
    grupo = etree.Element("funding-group")
    for i, financiador in enumerate(articulo.financiamiento, start=1):
        award = _sub(grupo, "award-group", None, id=f"fund-{i}")
        fuente = _sub(award, "funding-source")
        wrap = _sub(fuente, "institution-wrap")
        _sub(wrap, "institution", financiador.nombre)
        if financiador.identificador_url:
            _sub(
                wrap,
                "institution-id",
                financiador.identificador_url,
                **{"institution-id-type": financiador.tipo_identificador},
            )
        if financiador.numero_proyecto:
            _sub(award, "award-id", financiador.numero_proyecto)
    _insertar_en_orden(article_meta, grupo)


# -- referencias ------------------------------------------------------------------


def _element_citation(referencia: Referencia) -> etree._Element:
    cita = etree.Element("element-citation", **{"publication-type": referencia.tipo.value})
    grupo = _sub(cita, "person-group", None, **{"person-group-type": "author"})
    for nombre in _SEPARADOR_AUTORES.split(referencia.autores.strip()):
        if nombre.strip():
            _sub(grupo, "string-name", nombre.strip())

    if referencia.tipo in (TipoReferencia.LIBRO, TipoReferencia.TESIS, TipoReferencia.INFORME):
        _sub(cita, "source", referencia.titulo)
        editorial = referencia.editorial or referencia.fuente
        if editorial:
            _sub(cita, "publisher-name", editorial)
    else:
        _sub(cita, "article-title", referencia.titulo)
        _sub(cita, "source", referencia.fuente)

    _sub(cita, "year", str(referencia.anio))
    if referencia.volumen:
        _sub(cita, "volume", referencia.volumen)
    if referencia.numero:
        _sub(cita, "issue", referencia.numero)
    if referencia.pagina_inicial:
        _sub(cita, "fpage", referencia.pagina_inicial)
    if referencia.pagina_final:
        _sub(cita, "lpage", referencia.pagina_final)
    if referencia.issn:
        _sub(cita, "issn", referencia.issn)
    if referencia.doi:
        _sub(cita, "pub-id", referencia.doi, **{"pub-id-type": "doi"})
    if referencia.url:
        _sub(
            cita,
            "ext-link",
            referencia.url,
            **{"ext-link-type": "uri", _XLINK_HREF: referencia.url},
        )
    return cita


def _reconstruir_ref_list(raiz: etree._Element, articulo: Articulo, revista: Revista) -> None:
    if not articulo.referencias:
        return
    back = raiz.find("back")
    if back is None:
        back = _sub(raiz, "back")

    anterior = back.find("ref-list")
    titulo = "References" if revista.idioma == "en" else "Referencias"
    if anterior is not None and anterior.findtext("title"):
        titulo = anterior.findtext("title")

    ref_list = etree.Element("ref-list")
    _sub(ref_list, "title", titulo)
    for referencia, clave in zip(
        articulo.referencias, claves_bibtex(articulo.referencias), strict=True
    ):
        ref = _sub(ref_list, "ref", None, id=f"ref-{clave}")
        ref.append(_element_citation(referencia))

    if anterior is not None:
        anterior.addprevious(ref_list)
        back.remove(anterior)
    else:
        back.append(ref_list)


def _es_mixto(elemento: etree._Element) -> bool:
    if elemento.tag in _CONTENIDO_MIXTO:
        return True
    if elemento.text and elemento.text.strip():
        return True
    return any(hijo.tail and hijo.tail.strip() for hijo in elemento)


def _reindentar(elemento: etree._Element, nivel: int) -> None:
    """Indenta `elemento` y su descendencia SIN entrar en elementos de
    contenido mixto: dentro de un <p> los espacios entre etiquetas son texto
    (etree.indent los reemplaza por saltos de linea). Quarto ademas deja
    lineas vacias entre elementos, que aqui se normalizan.
    """
    if not isinstance(elemento.tag, str) or len(elemento) == 0 or _es_mixto(elemento):
        return
    sangria_hijos = "\n" + "  " * (nivel + 1)
    elemento.text = sangria_hijos
    hijos = list(elemento)
    for hijo in hijos:
        _reindentar(hijo, nivel + 1)
        hijo.tail = sangria_hijos
    hijos[-1].tail = "\n" + "  " * nivel


# -- punto de entrada -------------------------------------------------------------


def enriquecer_jats(jats_xml: str, articulo: Articulo, revista: Revista) -> str:
    """Aplica todas las correcciones/enriquecimientos y devuelve el XML final."""
    # remove_blank_text=False: en el cuerpo hay contenido mixto donde un
    # espacio entre dos elementos es texto real ("<italic>a</italic> <bold>b").
    parser = etree.XMLParser(remove_blank_text=False)
    raiz = etree.fromstring(jats_xml.encode("utf-8"), parser=parser)

    raiz.set("article-type", articulo.tipo_articulo.value)
    raiz.set(_XML_LANG, revista.idioma)

    front = raiz.find("front")
    if front is not None:
        _agregar_journal_meta(front, revista)
        article_meta = front.find("article-meta")
        if article_meta is not None:
            _agregar_article_id_doi(article_meta, articulo)
            _completar_titulos(article_meta, articulo)
            _corregir_contribuyentes(raiz, article_meta, articulo)
            _agregar_author_notes(article_meta, articulo)
            _agregar_publicacion(article_meta, articulo)
            _agregar_history(article_meta, articulo)
            _agregar_permisos(article_meta, revista)
            _agregar_resumenes(article_meta, articulo, revista)
            _agregar_palabras_clave(article_meta, articulo, revista)
            _agregar_financiamiento(article_meta, articulo)

    _reconstruir_ref_list(raiz, articulo, revista)

    doctype = (
        '<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving '
        'and Interchange DTD v1.2 20190208//EN" "JATS-archivearticle1.dtd">'
    )
    # Se reindenta solo lo que este modulo reescribe (front y back); el
    # cuerpo queda como lo dejo Quarto.
    for zona in (raiz.find("front"), raiz.find("back")):
        if zona is not None:
            _reindentar(zona, 0)
    cuerpo = etree.tostring(raiz, encoding="unicode")
    return f'<?xml version="1.0" encoding="utf-8" ?>\n{doctype}\n\n{cuerpo}\n'
