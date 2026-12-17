"""Chequeo de reglas de estilo SciELO sobre el JATS canonico.

SciELO Publishing Schema (SPS) = JATS Journal Publishing DTD + un conjunto de
"reglas de estilo" propias de SciELO (documentadas en
https://github.com/scieloorg/scielo_publishing_schema). La libreria oficial
`packtools` implementa estas reglas, pero esta fosilizada: fija Pillow~=6.2
(2019) y Werkzeug==0.16.1, sin wheels para Python moderno — no es viable como
dependencia. En su lugar, se replican aqui las reglas de estilo mas
determinantes para indexacion, operando directamente sobre el JATS canonico
que ya generamos (no hace falta un perfil de salida separado).

Como en gbpublisher: par clave-valor (regla -> encontrado si/no), separando
critico (SciELO rechaza el paquete) de recomendado (entra pero degradado).
"""

from dataclasses import dataclass

from lxml import etree


@dataclass(frozen=True)
class ChequeoEstilo:
    regla: str
    critico: bool
    cumple: bool
    detalle: str


@dataclass(frozen=True)
class ResultadoScielo:
    chequeos: list[ChequeoEstilo]

    @property
    def valido(self) -> bool:
        return all(c.cumple for c in self.chequeos if c.critico)

    @property
    def recomendaciones_pendientes(self) -> list[ChequeoEstilo]:
        return [c for c in self.chequeos if not c.critico and not c.cumple]


def _chequear_issn(raiz: etree._Element) -> ChequeoEstilo:
    issns = raiz.findall(".//journal-meta/issn")
    return ChequeoEstilo("issn_presente", True, bool(issns), f"{len(issns)} ISSN declarado(s)")


def _chequear_doi(raiz: etree._Element) -> ChequeoEstilo:
    doi = raiz.find(".//article-id[@pub-id-type='doi']")
    return ChequeoEstilo(
        "doi_presente",
        True,
        doi is not None and bool((doi.text or "").strip()),
        "DOI declarado en article-id" if doi is not None else "sin article-id pub-id-type=doi",
    )


def _chequear_todo_contrib_tiene_afiliacion(raiz: etree._Element) -> ChequeoEstilo:
    # Regla dura de SPS: cada <contrib> debe enlazar a un <aff> via xref rid=.
    contribs = raiz.findall(".//contrib-group/contrib[@contrib-type='author']")
    ids_aff = {aff.get("id") for aff in raiz.findall(".//aff") if aff.get("id")}
    sin_afiliacion = []
    for contrib in contribs:
        xrefs = contrib.findall("xref[@ref-type='aff']")
        rids = {x.get("rid") for x in xrefs}
        if not rids or not (rids & ids_aff):
            nombre = contrib.findtext("string-name") or contrib.findtext("name/surname") or "?"
            sin_afiliacion.append(nombre)
    return ChequeoEstilo(
        "todo_autor_enlaza_afiliacion",
        True,
        not sin_afiliacion,
        "OK" if not sin_afiliacion else f"sin afiliacion enlazada: {', '.join(sin_afiliacion)}",
    )


def _chequear_licencia(raiz: etree._Element) -> ChequeoEstilo:
    licencia = raiz.find(".//permissions/license")
    return ChequeoEstilo(
        "licencia_declarada",
        True,
        licencia is not None,
        "OK" if licencia is not None else "SciELO exige licencia abierta declarada",
    )


def _chequear_resumen_bilingue(raiz: etree._Element) -> ChequeoEstilo:
    # SPS recomienda fuertemente resumen en ingles ademas del idioma original
    # (mejora real de indexacion/alcance, no bloqueante).
    trans_abstract = raiz.find(".//trans-abstract")
    return ChequeoEstilo(
        "resumen_bilingue",
        False,
        trans_abstract is not None,
        "OK"
        if trans_abstract is not None
        else "sin trans-abstract: recomendado para alcance internacional",
    )


def _chequear_palabras_clave(raiz: etree._Element) -> ChequeoEstilo:
    kwd_groups = raiz.findall(".//kwd-group")
    tiene_kwds = any(kg.findall("kwd") for kg in kwd_groups)
    return ChequeoEstilo(
        "palabras_clave_presentes",
        False,
        tiene_kwds,
        "OK" if tiene_kwds else "sin kwd-group: afecta descubribilidad",
    )


def _chequear_historia_fechas(raiz: etree._Element) -> ChequeoEstilo:
    historia = raiz.find(".//history")
    tiene_fechas = historia is not None and len(historia.findall("date")) > 0
    return ChequeoEstilo(
        "historia_recepcion_aceptacion",
        False,
        tiene_fechas,
        "OK" if tiene_fechas else "sin fechas de recepcion/aceptacion en <history>",
    )


def _chequear_fecha_publicacion(raiz: etree._Element) -> ChequeoEstilo:
    # SPS exige pub-date: sin ella el paquete no entra a la coleccion.
    fecha = raiz.find(".//article-meta/pub-date")
    return ChequeoEstilo(
        "fecha_publicacion",
        True,
        fecha is not None,
        "OK" if fecha is not None else "sin <pub-date> en article-meta",
    )


def _chequear_titulo_traducido(raiz: etree._Element) -> ChequeoEstilo:
    trans = raiz.find(".//title-group/trans-title-group")
    return ChequeoEstilo(
        "titulo_traducido",
        False,
        trans is not None,
        "OK" if trans is not None else "sin trans-title-group: recomendado titulo en ingles",
    )


def _chequear_autor_correspondencia(raiz: etree._Element) -> ChequeoEstilo:
    tiene = (
        raiz.find(".//contrib[@corresp='yes']") is not None
        or raiz.find(".//author-notes/corresp") is not None
    )
    return ChequeoEstilo(
        "autor_correspondencia",
        False,
        tiene,
        "OK" if tiene else "sin autor de correspondencia declarado",
    )


def _chequear_referencias(raiz: etree._Element) -> ChequeoEstilo:
    refs = raiz.findall(".//back/ref-list/ref")
    return ChequeoEstilo(
        "lista_referencias",
        False,
        bool(refs),
        f"{len(refs)} referencias" if refs else "sin <ref-list>: las citas no se registran",
    )


def chequear_estilo_scielo(jats_xml: str) -> ResultadoScielo:
    """Corre el checklist de reglas de estilo SciELO sobre el JATS canonico."""
    raiz = etree.fromstring(jats_xml.encode("utf-8"))
    chequeos = [
        _chequear_issn(raiz),
        _chequear_doi(raiz),
        _chequear_todo_contrib_tiene_afiliacion(raiz),
        _chequear_licencia(raiz),
        _chequear_resumen_bilingue(raiz),
        _chequear_palabras_clave(raiz),
        _chequear_historia_fechas(raiz),
        _chequear_fecha_publicacion(raiz),
        _chequear_titulo_traducido(raiz),
        _chequear_autor_correspondencia(raiz),
        _chequear_referencias(raiz),
    ]
    return ResultadoScielo(chequeos=chequeos)
