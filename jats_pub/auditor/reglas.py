"""Motor del auditor: recorre un XML JATS por capas y emite codigos.

Sirve para cualquier JATS, no solo el que genera jats-pub: el de OJS, el de
un proveedor de marcacion o el de otra revista. Las capas se corren en orden
y una falla de buena formacion corta el analisis (no hay arbol que revisar).

Todo es local y determinista: mismo archivo + misma version de jats-pub =
mismo informe. No consulta la red.
"""

import datetime
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import lxml
from lxml import etree

from jats_pub import __version__
from jats_pub.auditor.modelo import InformeAuditoria
from jats_pub.entorno import localizar_xsd_jats_archiving
from jats_pub.identificadores import (
    IdentificadorInvalido,
    normalizar_doi,
    normalizar_issn,
    normalizar_orcid,
    normalizar_ror,
)
from jats_pub.licencias import spdx_desde_url

NS_XLINK = "http://www.w3.org/1999/xlink"
NS_XML = "http://www.w3.org/XML/1998/namespace"
_XLINK_HREF = f"{{{NS_XLINK}}}href"

_DECLARACION_RE = re.compile(rb"^\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"']")
_DOCTYPE_RE = re.compile(r"<!DOCTYPE\s+article\s+PUBLIC\s+\"([^\"]+)\"", re.IGNORECASE)
_VERSION_EN_PUBLIC_ID = re.compile(r"\bv(\d+\.\d+(?:d\d+)?)\b")
_IDIOMA_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
_INICIALES_RE = re.compile(r"^([A-ZÁÉÍÓÚÑ]\.\s*)+$")
_VERSIONES_VERIFICABLES = {"1.0", "1.1", "1.2"}

_MARCAS_CONVERSION: tuple[tuple[str, re.Pattern], ...] = (
    (
        "campo de Word roto",
        re.compile(
            r"(Error! (Reference source|Bookmark) not found|"
            r"¡Error! (Origen de la referencia|Marcador no definido)|"
            r"Error! No se encuentra el origen)",
            re.IGNORECASE,
        ),
    ),
    ("codigo de campo de Word", re.compile(r"\b(HYPERLINK \"|MERGEFORMAT|PAGEREF _Toc)")),
    ("atributo de Markdown", re.compile(r"\{[.#][\w-]+[^}]*\}")),
    ("bloque de Markdown", re.compile(r"(^|\s):::(\s|\{|$)")),
    ("cita de pandoc sin resolver", re.compile(r"\[@[\w:.-]+")),
    ("negrita de Markdown", re.compile(r"\*\*\w[^*]{0,80}\*\*")),
    ("delimitador de LaTeX", re.compile(r"\\\(|\\\)|\\\[|\\\]")),
)

_PALABRAS_LICENCIA = {
    "NC": ("nc", "noncommercial", "nocomercial", "no comercial"),
    "SA": ("sa", "sharealike", "compartirigual", "compartir igual"),
    "ND": ("nd", "noderivatives", "noderivs", "sinderivadas", "sin derivadas", "sinobraderivada"),
}


class _Contexto:
    def __init__(self, raiz: etree._Element, informe: InformeAuditoria, base: Path | None):
        self.raiz = raiz
        self.informe = informe
        self.base = base

    def agregar(self, codigo: str, detalles: list[str] | None = None, ocurrencias: int = 0):
        self.informe.agregar(codigo, detalles, ocurrencias)


def _texto(elemento: etree._Element | None) -> str:
    if elemento is None:
        return ""
    return " ".join("".join(elemento.itertext()).split())


def _linea(elemento: etree._Element) -> str:
    return f"línea {elemento.sourceline}" if elemento.sourceline else "línea ?"


# -- Capa A: identificacion ---------------------------------------------------------


def _capa_identificacion(datos: bytes, informe: InformeAuditoria) -> None:
    coincidencia = _DECLARACION_RE.match(datos[:400])
    declarada = coincidencia.group(1).decode("ascii").lower() if coincidencia else None
    if declarada is None:
        informe.agregar("JP-ENC-02")
        return
    try:
        datos.decode("utf-8")
        es_utf8 = True
    except UnicodeDecodeError:
        es_utf8 = False
    tiene_no_ascii = any(b > 0x7F for b in datos)
    if declarada in ("utf-8", "utf8"):
        if not es_utf8:
            informe.agregar("JP-ENC-01", [f"declara {declarada} pero el contenido no es UTF-8"])
    elif es_utf8 and tiene_no_ascii:
        informe.agregar("JP-ENC-01", [f"declara {declarada} pero el contenido es UTF-8"])


def _version_doctype(texto_inicio: str) -> str | None:
    doctype = _DOCTYPE_RE.search(texto_inicio)
    if not doctype:
        return None
    version = _VERSION_EN_PUBLIC_ID.search(doctype.group(1))
    return version.group(1) if version else None


def _capa_version(texto_inicio: str, raiz: etree._Element, informe: InformeAuditoria) -> None:
    del_doctype = _version_doctype(texto_inicio)
    del_atributo = raiz.get("dtd-version")
    informe.norma_declarada = del_atributo or del_doctype
    if not del_doctype and not del_atributo:
        informe.agregar("JP-DTD-03")
        return
    for version in {v for v in (del_doctype, del_atributo) if v}:
        if "d" in version:
            informe.agregar("JP-DTD-01", [f"versión declarada: {version}"])
            break
    if del_doctype and del_atributo and del_doctype != del_atributo:
        informe.agregar(
            "JP-DTD-02", [f"DOCTYPE dice {del_doctype}; dtd-version dice {del_atributo}"]
        )


# -- Capa C: validez -----------------------------------------------------------------


@lru_cache(maxsize=1)
def _esquema_jats() -> etree.XMLSchema:
    return etree.XMLSchema(etree.parse(str(localizar_xsd_jats_archiving())))


def _capa_validez(raiz: etree._Element, informe: InformeAuditoria) -> None:
    version = (informe.norma_declarada or "1.2").split("d")[0]
    if version not in _VERSIONES_VERIFICABLES:
        informe.agregar("JP-VAL-02", [f"declarada {informe.norma_declarada}; verificada con 1.2"])
    esquema = _esquema_jats()
    informe.norma_verificada = "NISO JATS Archiving 1.2 (XSD)"
    # Se valida una copia sin el DOCTYPE externo: el XSD no lo necesita.
    if not esquema.validate(etree.ElementTree(raiz)):
        errores = [f"línea {e.line}: {e.message}" for e in esquema.error_log]
        informe.agregar("JP-VAL-01", errores, ocurrencias=len(errores))


# -- Capa D: recursos ------------------------------------------------------------------


def _capa_recursos(ctx: _Contexto) -> None:
    if ctx.base is None:
        return
    faltantes = []
    for elemento in ctx.raiz.iter("graphic", "inline-graphic", "media"):
        href = elemento.get(_XLINK_HREF)
        if not href or re.match(r"^[a-z]+://", href):
            continue
        ruta = ctx.base / href
        candidatos = (
            [ruta]
            if ruta.suffix
            else [
                ruta.with_suffix(s)
                for s in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif", ".svg")
            ]
        )
        if not any(c.exists() for c in candidatos):
            faltantes.append(f"{href} ({_linea(elemento)})")
    if faltantes:
        ctx.agregar("JP-RES-01", faltantes)


# -- Capa E: identificadores -------------------------------------------------------------


def _capa_identificadores(ctx: _Contexto) -> None:
    raiz = ctx.raiz
    orcid_malos, orcid_sin_url = [], []
    for contrib_id in raiz.iter("contrib-id"):
        if contrib_id.get("contrib-id-type") != "orcid":
            continue
        valor = _texto(contrib_id)
        try:
            normalizar_orcid(valor)
        except IdentificadorInvalido:
            orcid_malos.append(f"{valor} ({_linea(contrib_id)})")
            continue
        if not valor.startswith("https://orcid.org/"):
            orcid_sin_url.append(valor)
    if orcid_malos:
        ctx.agregar("JP-ID-01", orcid_malos)
    if orcid_sin_url:
        ctx.agregar("JP-ID-06", orcid_sin_url)

    issn_malos = []
    for issn in raiz.iterfind(".//journal-meta/issn"):
        try:
            normalizar_issn(_texto(issn))
        except IdentificadorInvalido:
            issn_malos.append(_texto(issn))
    if issn_malos:
        ctx.agregar("JP-ID-02", issn_malos)

    doi = raiz.find(".//article-meta/article-id[@pub-id-type='doi']")
    if doi is not None:
        valor = _texto(doi)
        try:
            if normalizar_doi(valor) != valor:
                ctx.agregar("JP-ID-03", [f"{valor!r}: lleva prefijo de URL"])
        except IdentificadorInvalido:
            ctx.agregar("JP-ID-03", [repr(valor)])

    ror_malos = []
    for inst_id in raiz.iter("institution-id"):
        if inst_id.get("institution-id-type") != "ror":
            continue
        try:
            normalizar_ror(_texto(inst_id))
        except IdentificadorInvalido:
            ror_malos.append(_texto(inst_id))
    if ror_malos:
        ctx.agregar("JP-ID-04", ror_malos)

    doi_refs = []
    for pub_id in raiz.iterfind(".//ref-list//pub-id[@pub-id-type='doi']"):
        valor = pub_id.text or ""
        try:
            if normalizar_doi(valor) != valor:
                doi_refs.append(repr(valor))
        except IdentificadorInvalido:
            doi_refs.append(repr(valor))
    if doi_refs:
        ctx.agregar("JP-ID-05", doi_refs)


# -- Capa F: coherencia -----------------------------------------------------------------


def _componentes_licencia(texto: str) -> set[str] | None:
    normalizado = texto.lower().replace("_", "-")
    if not re.search(r"\bcc\b|creative commons|cc-by|cc by|atribuci|attribution", normalizado):
        return None
    if "cc0" in normalizado or "dominio publico" in normalizado or "public domain" in normalizado:
        return {"CC0"}
    componentes = set()
    tokens = set(re.split(r"[\s\-/().,;]+", normalizado))
    compacto = re.sub(r"[\s\-]", "", normalizado)
    for clave, palabras in _PALABRAS_LICENCIA.items():
        for palabra in palabras:
            if (len(palabra) == 2 and palabra in tokens) or (
                len(palabra) > 2 and palabra.replace(" ", "") in compacto
            ):
                componentes.add(clave)
    return componentes


def _componentes_spdx(spdx: str) -> set[str]:
    if spdx.startswith("CC0"):
        return {"CC0"}
    return {parte for parte in spdx.split("-") if parte in ("NC", "SA", "ND")}


def _coherencia_licencia(ctx: _Contexto) -> None:
    for licencia in ctx.raiz.iter("license"):
        href = licencia.get(_XLINK_HREF)
        texto = _texto(licencia)
        if not href or not texto:
            continue
        spdx = spdx_desde_url(href)
        del_texto = _componentes_licencia(texto)
        if spdx is None or del_texto is None:
            continue
        if _componentes_spdx(spdx) != del_texto:
            ctx.agregar("JP-COH-01", [f"enlace: {spdx}; texto: {texto[:120]!r}"])


def _coherencia_nombres(ctx: _Contexto) -> None:
    sospechosos = []
    for nombre in ctx.raiz.iterfind(".//contrib-group//name"):
        apellido = _texto(nombre.find("surname"))
        nombres = _texto(nombre.find("given-names"))
        if not apellido:
            continue
        if (
            "," in apellido
            or (nombres and apellido.lower() == nombres.lower())
            or (_INICIALES_RE.match(apellido) and nombres and not _INICIALES_RE.match(nombres))
        ):
            sospechosos.append(f"surname={apellido!r}, given-names={nombres!r}")
    if sospechosos:
        ctx.agregar("JP-COH-02", sospechosos)


def _fecha_jats(elemento: etree._Element | None) -> datetime.date | None:
    if elemento is None:
        return None
    iso = elemento.get("iso-8601-date")
    if iso:
        try:
            return datetime.date.fromisoformat(iso[:10])
        except ValueError:
            pass
    try:
        anio = int(_texto(elemento.find("year")))
        mes = int(_texto(elemento.find("month")) or 1)
        dia = int(_texto(elemento.find("day")) or 1)
        return datetime.date(anio, mes, dia)
    except ValueError:
        return None


def _coherencia_fechas(ctx: _Contexto) -> None:
    recibido = _fecha_jats(ctx.raiz.find(".//history/date[@date-type='received']"))
    aceptado = _fecha_jats(ctx.raiz.find(".//history/date[@date-type='accepted']"))
    publicado = None
    for pub_date in ctx.raiz.iterfind(".//article-meta/pub-date"):
        tipo = pub_date.get("date-type") or pub_date.get("pub-type") or ""
        if tipo in ("pub", "epub", "ppub", "epub-ppub", ""):
            publicado = _fecha_jats(pub_date)
            break
    if recibido and aceptado and recibido == aceptado:
        ctx.agregar("JP-COH-03", [recibido.isoformat()])
    problemas = []
    if recibido and aceptado and aceptado < recibido:
        problemas.append(f"aceptado el {aceptado}, antes de recibido ({recibido})")
    if aceptado and publicado and publicado < aceptado:
        problemas.append(f"publicado el {publicado}, antes de aceptado ({aceptado})")
    if problemas:
        ctx.agregar("JP-COH-04", problemas)


def _coherencia_idiomas(ctx: _Contexto) -> None:
    malos = sorted(
        {
            valor
            for elemento in ctx.raiz.iter()
            if isinstance(elemento.tag, str)
            and (valor := elemento.get(f"{{{NS_XML}}}lang")) is not None
            and not _IDIOMA_RE.match(valor)
        }
    )
    if malos:
        ctx.agregar("JP-COH-05", [repr(v) for v in malos])


def _coherencia_marcas(ctx: _Contexto) -> None:
    hallados: list[str] = []
    total = 0
    for zona in (ctx.raiz.find("front"), ctx.raiz.find("body"), ctx.raiz.find("back")):
        if zona is None:
            continue
        for elemento in zona.iter():
            if not isinstance(elemento.tag, str) or elemento.tag in ("preformat", "code"):
                continue
            for trozo in (elemento.text, elemento.tail):
                if not trozo:
                    continue
                for descripcion, patron in _MARCAS_CONVERSION:
                    for coincidencia in patron.finditer(trozo):
                        total += 1
                        hallados.append(
                            f"{descripcion}: {coincidencia.group(0).strip()[:60]!r} "
                            f"({_linea(elemento)})"
                        )
    if hallados:
        ctx.agregar("JP-COH-06", hallados, ocurrencias=total)


def _coherencia_xref(ctx: _Contexto) -> None:
    ids = {e.get("id") for e in ctx.raiz.iter() if isinstance(e.tag, str) and e.get("id")}
    rotos = []
    for xref in ctx.raiz.iter("xref"):
        for rid in (xref.get("rid") or "").split():
            if rid not in ids:
                rotos.append(f"rid={rid!r} ({_linea(xref)})")
    if rotos:
        ctx.agregar("JP-COH-07", rotos)


def _coherencia_afiliaciones(ctx: _Contexto) -> None:
    sin_aff = []
    for contrib in ctx.raiz.iterfind(".//article-meta/contrib-group/contrib"):
        if contrib.get("contrib-type", "author") != "author":
            continue
        if contrib.find("xref[@ref-type='aff']") is None and contrib.find("aff") is None:
            nombre = _texto(contrib.find("name")) or _texto(contrib.find("string-name")) or "?"
            sin_aff.append(nombre)
    if sin_aff:
        ctx.agregar("JP-COH-08", sin_aff)


# -- Capa G: contenido minimo ----------------------------------------------------------------


def _capa_contenido(ctx: _Contexto) -> None:
    raiz = ctx.raiz
    palabras = len(_texto(raiz.find("body")).split())
    if palabras == 0:
        ctx.agregar("JP-BODY-01")
    elif palabras < 300:
        ctx.agregar("JP-BODY-02", [f"{palabras} palabras en <body>"])

    meta = raiz.find(".//article-meta")
    faltan = []
    if meta is None:
        faltan.append("<article-meta> completo")
    else:
        for xpath, descripcion in (
            ("title-group/article-title", "título del artículo"),
            ("article-id[@pub-id-type='doi']", "DOI del artículo"),
            ("pub-date", "fecha de publicación (pub-date)"),
            ("abstract", "resumen"),
            ("kwd-group", "palabras clave"),
            ("permissions/license", "licencia"),
        ):
            if meta.find(xpath) is None:
                faltan.append(descripcion)
    if not raiz.findall(".//journal-meta/issn"):
        faltan.append("ISSN de la revista")
    if faltan:
        ctx.agregar("JP-META-01", faltan)

    if raiz.get("article-type") in ("research-article", "review-article") and (
        raiz.find(".//back/ref-list/ref") is None
    ):
        ctx.agregar("JP-META-02")


# -- Capa H: JATS4R y accesibilidad -------------------------------------------------------------


def _capa_jats4r(ctx: _Contexto) -> None:
    raiz = ctx.raiz

    figuras_sin_alt = [
        fig.get("id") or _linea(fig)
        for fig in raiz.iter("fig")
        if fig.find(".//alt-text") is None and fig.find(".//long-desc") is None
    ]
    if figuras_sin_alt:
        ctx.agregar("JP-J4R-01", figuras_sin_alt)

    tablas_imagen = [
        tw.get("id") or _linea(tw)
        for tw in raiz.iter("table-wrap")
        if tw.find(".//table") is None and tw.find(".//graphic") is not None
    ]
    if tablas_imagen:
        ctx.agregar("JP-J4R-02", tablas_imagen)

    sin_tipo = [
        c.getparent().get("id") or _linea(c)
        for c in raiz.iter("element-citation", "mixed-citation")
        if not c.get("publication-type")
    ]
    if sin_tipo:
        ctx.agregar("JP-J4R-03", sin_tipo)

    sin_rol = sum(1 for pg in raiz.iter("person-group") if not pg.get("person-group-type"))
    if sin_rol:
        ctx.agregar("JP-J4R-04", ocurrencias=sin_rol)

    financiamiento = []
    for award in raiz.iter("award-group"):
        fuente = award.find("funding-source")
        nombre = _texto(fuente)[:80] or "(sin nombre)"
        if fuente is None or fuente.find(".//institution-id") is None:
            financiamiento.append(f"{nombre}: sin identificador del financiador")
    if financiamiento:
        ctx.agregar("JP-J4R-05", financiamiento)

    aff_sin_id = [
        _texto(aff)[:80] for aff in raiz.iter("aff") if aff.find(".//institution-id") is None
    ]
    if aff_sin_id:
        ctx.agregar("JP-J4R-06", aff_sin_id)

    tablas_sin_titulo = [
        tw.get("id") or _linea(tw)
        for tw in raiz.iter("table-wrap")
        if tw.find("caption") is None and tw.find("label") is None
    ]
    if tablas_sin_titulo:
        ctx.agregar("JP-J4R-07", tablas_sin_titulo)

    repetidas = []
    for fig in raiz.iter("fig"):
        alt = _texto(fig.find(".//alt-text")).lower().rstrip(".")
        epigrafe = _texto(fig.find("caption")).lower().rstrip(".")
        if alt and epigrafe and alt == epigrafe:
            repetidas.append(fig.get("id") or _linea(fig))
    if repetidas:
        ctx.agregar("JP-J4R-08", repetidas)


# -- Entrada -----------------------------------------------------------------------------------


def auditar_bytes(
    datos: bytes, nombre: str = "<memoria>", carpeta_base: Path | None = None
) -> InformeAuditoria:
    """Audita el contenido de un XML JATS. `carpeta_base` habilita el chequeo
    de imagenes referenciadas (capa D); sin ella se omite.
    """
    informe = InformeAuditoria(
        archivo=nombre,
        sha256=hashlib.sha256(datos).hexdigest(),
        bytes=len(datos),
        fecha=datetime.datetime.now(tz=datetime.UTC).isoformat(timespec="seconds"),
        version_jats_pub=__version__,
        version_lxml=".".join(str(n) for n in lxml.etree.LXML_VERSION),
        norma_declarada=None,
        norma_verificada=None,
    )

    _capa_identificacion(datos, informe)

    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, remove_comments=False
    )
    try:
        raiz = etree.fromstring(datos, parser=parser)
    except etree.XMLSyntaxError as error:
        informe.agregar("JP-WF-01", [f"línea {error.lineno}: {error.msg}"])
        informe.ordenar()
        return informe

    _capa_version(datos[:2000].decode("utf-8", errors="replace"), raiz, informe)
    _capa_validez(raiz, informe)

    ctx = _Contexto(raiz, informe, carpeta_base)
    _capa_recursos(ctx)
    _capa_identificadores(ctx)
    _coherencia_licencia(ctx)
    _coherencia_nombres(ctx)
    _coherencia_fechas(ctx)
    _coherencia_idiomas(ctx)
    _coherencia_marcas(ctx)
    _coherencia_xref(ctx)
    _coherencia_afiliaciones(ctx)
    _capa_contenido(ctx)
    _capa_jats4r(ctx)

    informe.ordenar()
    return informe


def auditar_archivo(ruta: Path, verificar_imagenes: bool = True) -> InformeAuditoria:
    try:
        datos = ruta.read_bytes()
    except OSError as error:
        informe = auditar_bytes(b"", nombre=ruta.name)
        informe.hallazgos.clear()
        informe.agregar("JP-IO-01", [str(error)])
        return informe
    return auditar_bytes(
        datos, nombre=ruta.name, carpeta_base=ruta.parent if verificar_imagenes else None
    )
