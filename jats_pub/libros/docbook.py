"""Canónico DocBook 5.2 del libro, validado contra el RNG oficial de OASIS.

Es el equivalente del canónico de libros de gbpublisher, implementado por
cuenta propia:
- la ficha del libro va a <info>: ISBN por formato, Thema/BISAC en
  <subjectset>, licencia, financiamiento y colección;
- cada pieza se convierte con Pandoc (Markdown → DocBook) y se envuelve en el
  elemento que le corresponde: <dedication>, <preface>, <chapter>,
  <appendix>, <glossary>, <bibliography> o <colophon>, dentro de <part> si
  pertenece a una parte;
- siglas y glosario salen de la ficha, con remisiones <glossseealso>;
- las citas quedan enlazadas a su entrada de la bibliografía.

gbpublisher valida con jing (Java). Aquí la validación usa lxml, que lee el
mismo RNG sin Java.
"""

import re
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from lxml import etree

from jats_pub.canonico.bibliografia import claves_bibtex, referencias_a_bibtex
from jats_pub.entorno import localizar_pandoc
from jats_pub.estilos import ruta_csl
from jats_pub.libros.cargar import leer_pieza
from jats_pub.libros.citas import formatear_referencia
from jats_pub.libros.indice import filtro_lua
from jats_pub.libros.modelos import PIEZAS_GENERADAS, Libro, Pieza, TipoPieza
from jats_pub.licencias import url_licencia
from jats_pub.modelos.autor import Autor, RolContribuyente

NS_DB = "http://docbook.org/ns/docbook"
NS_XLINK = "http://www.w3.org/1999/xlink"
NS_XML = "http://www.w3.org/XML/1998/namespace"
_NSMAP = {None: NS_DB, "xlink": NS_XLINK}
_RUTA_RNG = Path(__file__).resolve().parent / "esquemas" / "docbook_5_2" / "docbook.rng"

_ELEMENTO_POR_TIPO = {
    TipoPieza.DEDICATORIA: "dedication",
    TipoPieza.PROLOGO: "preface",
    TipoPieza.PREFACIO: "preface",
    TipoPieza.INTRODUCCION: "preface",
    TipoPieza.CAPITULO: "chapter",
    TipoPieza.EPILOGO: "chapter",
    TipoPieza.APENDICE: "appendix",
    TipoPieza.SIGLAS: "glossary",
    TipoPieza.GLOSARIO: "glossary",
    TipoPieza.BIBLIOGRAFIA: "bibliography",
    TipoPieza.INDICE: "index",
    TipoPieza.COLOFON: "colophon",
}

# Filtro Lua propio: tras citeproc, cada cita pasa a ser un enlace interno a
# su entrada de la bibliografia (id "ref-<clave>").
_FILTRO_CITAS = """
function Cite(cita)
  local primera = cita.citations[1]
  if primera == nil then return nil end
  return pandoc.Link(cita.content, "#ref-" .. primera.id)
end
"""


class ConversionPiezaFallida(RuntimeError):
    """Pandoc no pudo convertir una pieza a DocBook."""


@dataclass(frozen=True)
class ResultadoValidacionDocbook:
    valido: bool
    errores: list[str]


def _q(tag: str) -> str:
    return f"{{{NS_DB}}}{tag}"


def _sub(padre: etree._Element, tag: str, texto: str | None = None, **attrs) -> etree._Element:
    elemento = etree.SubElement(padre, _q(tag), **{k: v for k, v in attrs.items() if v})
    if texto is not None:
        elemento.text = texto
    return elemento


def slug(texto: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_).strip("-") or "x"


def ids_de_piezas(libro: Libro) -> list[str]:
    """Id estable de cada pieza: tipo + titulo, sin repetirse."""
    vistos: dict[str, int] = {}
    ids = []
    for pieza in libro.piezas:
        base = pieza.tipo.value if not pieza.titulo else f"{pieza.tipo.value}-{slug(pieza.titulo)}"
        vistos[base] = vistos.get(base, 0) + 1
        ids.append(base if vistos[base] == 1 else f"{base}-{vistos[base]}")
    return ids


# -- Personas ---------------------------------------------------------------------

_OTRO_ROL = {
    RolContribuyente.PROLOGUISTA: "prologuista",
    RolContribuyente.EPILOGUISTA: "epiloguista",
    RolContribuyente.ANOTADOR: "anotador",
    RolContribuyente.COMENTARISTA: "comentarista",
    RolContribuyente.AUTOR_INTRODUCCION: "autor-introduccion",
}


def _persona(padre: etree._Element, autor: Autor) -> None:
    if autor.rol == RolContribuyente.AUTOR:
        elemento = _sub(padre, "author")
    elif autor.rol == RolContribuyente.EDITOR:
        elemento = _sub(padre, "editor")
    elif autor.rol == RolContribuyente.TRADUCTOR:
        elemento = _sub(padre, "othercredit", **{"class": "translator"})
    else:
        elemento = _sub(
            padre, "othercredit", **{"class": "other", "otherclass": _OTRO_ROL[autor.rol]}
        )
    nombre = _sub(elemento, "personname")
    _sub(nombre, "firstname", autor.nombre)
    _sub(nombre, "surname", autor.apellido)
    if autor.afiliacion:
        afiliacion = _sub(elemento, "affiliation")
        org = _sub(afiliacion, "orgname", autor.afiliacion)
        if autor.afiliacion_ror:
            org.set("role", f"https://ror.org/{autor.afiliacion_ror}")
    if autor.email:
        _sub(elemento, "email", autor.email)
    if autor.orcid:
        _sub(elemento, "uri", f"https://orcid.org/{autor.orcid}", type="orcid")


def _grupo_personas(info: etree._Element, personas: list[Autor]) -> None:
    if not personas:
        return
    grupo = _sub(info, "authorgroup")
    for persona in personas:
        _persona(grupo, persona)


def _financiamiento(info: etree._Element, financiadores) -> None:
    for financiador in financiadores:
        partes = [financiador.nombre]
        if financiador.identificador_url:
            partes.append(financiador.identificador_url)
        if financiador.numero_proyecto:
            partes.append(f"proyecto {financiador.numero_proyecto}")
        _sub(info, "bibliomisc", " · ".join(partes), role="financiamiento")


# -- Ficha del libro -------------------------------------------------------------


def _info_libro(libro: Libro, raiz: etree._Element) -> None:
    info = _sub(raiz, "info")
    _sub(info, "title", libro.titulo)
    if libro.subtitulo:
        _sub(info, "subtitle", libro.subtitulo)
    _grupo_personas(info, libro.autores)
    for rol, isbn in (
        ("impreso", libro.isbn_impreso),
        ("pdf", libro.isbn_pdf),
        ("epub", libro.isbn_epub),
    ):
        if isbn:
            _sub(info, "biblioid", isbn, **{"class": "isbn", "role": rol})
    if libro.doi:
        _sub(info, "biblioid", libro.doi, **{"class": "doi"})
    if libro.titulo_original:
        original = _sub(info, "bibliomisc", libro.titulo_original, role="titulo-original")
        original.set(f"{{{NS_XML}}}lang", libro.idioma_original or "")
    if libro.coleccion:
        texto = libro.coleccion.nombre
        if libro.coleccion.numero:
            texto += f", {libro.coleccion.numero}"
        _sub(info, "bibliomisc", texto, role="coleccion")
    if libro.encuadernacion:
        _sub(info, "bibliomisc", libro.encuadernacion.value, role="encuadernacion")
    _financiamiento(info, libro.financiamiento)
    editorial = _sub(info, "publisher")
    _sub(editorial, "publishername", libro.editorial)
    if libro.lugar:
        direccion = _sub(editorial, "address")
        _sub(direccion, "city", libro.lugar)
    if libro.fecha_publicacion:
        _sub(info, "pubdate", libro.fecha_publicacion.isoformat())
    _sub(info, "edition", str(libro.edicion))
    if libro.titular_derechos and libro.anio:
        derechos = _sub(info, "copyright")
        _sub(derechos, "year", str(libro.anio))
        _sub(derechos, "holder", libro.titular_derechos)
    aviso = _sub(info, "legalnotice")
    parrafo = _sub(aviso, "para", f"Licencia {libro.licencia}")
    url = url_licencia(libro.licencia)
    if url:
        parrafo.text = f"Licencia {libro.licencia}: "
        enlace = _sub(parrafo, "link", url)
        enlace.set(f"{{{NS_XLINK}}}href", url)
    for idioma, texto in ((libro.idioma, libro.resumen), ("en", libro.resumen_en)):
        if texto:
            resumen = _sub(info, "abstract")
            resumen.set(f"{{{NS_XML}}}lang", idioma)
            _sub(resumen, "para", texto)
    if libro.palabras_clave:
        claves = _sub(info, "keywordset")
        for palabra in libro.palabras_clave:
            _sub(claves, "keyword", palabra)
    for esquema, codigos in (("thema", libro.thema), ("bisac", libro.bisac)):
        if codigos:
            materias = _sub(info, "subjectset", scheme=esquema)
            for codigo in codigos:
                materia = _sub(materias, "subject")
                _sub(materia, "subjectterm", codigo)


# -- Piezas ----------------------------------------------------------------------


def _info_pieza(libro: Libro, pieza: Pieza, elemento: etree._Element) -> None:
    info = _sub(elemento, "info")
    _sub(info, "title", pieza.titulo_visible)
    if pieza.subtitulo:
        _sub(info, "subtitle", pieza.subtitulo)
    if pieza.autores:
        _grupo_personas(info, pieza.autores)
    if pieza.doi:
        _sub(info, "biblioid", pieza.doi, **{"class": "doi"})
    if pieza.titulo_original:
        texto = pieza.titulo_original
        if pieza.subtitulo_original:
            texto += f": {pieza.subtitulo_original}"
        original = _sub(info, "bibliomisc", texto, role="titulo-original")
        original.set(f"{{{NS_XML}}}lang", pieza.idioma_original or "")
    _financiamiento(info, pieza.financiamiento)
    if pieza.resumen:
        resumen = _sub(info, "abstract")
        _sub(resumen, "para", pieza.resumen)
    if pieza.palabras_clave:
        claves = _sub(info, "keywordset")
        for palabra in pieza.palabras_clave:
            _sub(claves, "keyword", palabra)


_PREFIJO = "t-"
_ID_BIBLIOGRAFIA = "jp-bibliografia-compuesta"


def _convertir_piezas(
    textos: dict[str, str],
    ruta_bib: Path,
    idioma: str,
    csl: Path | None,
    filtro_indice: str | None = None,
) -> dict[str, list]:
    """Convierte el Markdown de todas las piezas en UNA pasada de Pandoc y
    devuelve, por id de pieza, sus elementos DocBook (sin el titulo).

    Una sola pasada importa: con un estilo numerico (IEEE, Vancouver),
    citeproc numera en el orden de aparicion en todo el libro; pieza por
    pieza, cada capitulo volvia a empezar en [1]. Ademas Pandoc evita que dos
    secciones de capitulos distintos repitan id.
    """
    textos = {k: v for k, v in textos.items() if v.strip()}
    con_bibliografia = ruta_bib.exists() and ruta_bib.stat().st_size > 0
    if con_bibliografia:
        # La bibliografia compuesta por citeproc en el estilo elegido, al
        # final: la toma `_bibliografia` (numerada si el estilo es numerico).
        textos[_ID_BIBLIOGRAFIA] = "::: {#refs}\n:::"
    if not textos:
        return {}
    documento = "\n\n".join(
        f"# {id_pieza} {{#{id_pieza}}}\n\n{texto}" for id_pieza, texto in textos.items()
    )
    with tempfile.TemporaryDirectory(prefix="jats_pub_docbook_") as temporal:
        carpeta = Path(temporal)
        entrada = carpeta / "libro.md"
        entrada.write_text(documento, encoding="utf-8")
        filtro = carpeta / "citas.lua"
        filtro.write_text(_FILTRO_CITAS, encoding="utf-8")
        orden = [
            str(localizar_pandoc()),
            str(entrada),
            "-f",
            "markdown+ascii_identifiers",
            "-t",
            "docbook5",
            "--top-level-division=chapter",
            f"--id-prefix={_PREFIJO}",
            "-M",
            f"lang={idioma}",
        ]
        if con_bibliografia:
            orden += ["--citeproc", "--bibliography", str(ruta_bib), "-M", "nocite=@*"]
            if csl is not None:
                orden += ["--csl", str(csl)]
        orden += ["--lua-filter", str(filtro)]
        if filtro_indice:
            # Marca los términos del índice analítico con <indexterm>.
            ruta_indice = carpeta / "indice.lua"
            ruta_indice.write_text(filtro_indice, encoding="utf-8")
            orden += ["--lua-filter", str(ruta_indice)]
        resultado = subprocess.run(
            orden, capture_output=True, text=True, encoding="utf-8", check=False
        )
    if resultado.returncode != 0:
        raise ConversionPiezaFallida(f"Pandoc falló al convertir las piezas:\n{resultado.stderr}")
    apertura = f'<envoltura xmlns="{NS_DB}" xmlns:xlink="{NS_XLINK}">'
    envoltura = etree.fromstring(f"{apertura}{resultado.stdout}</envoltura>".encode())
    # Pandoc antepone el prefijo tambien a los enlaces de cita: se quita para
    # que apunten a la bibliografia del libro.
    for enlace in envoltura.iter(_q("link")):
        destino = enlace.get("linkend", "")
        if destino.startswith(f"{_PREFIJO}ref-"):
            enlace.set("linkend", destino[len(_PREFIJO) :])
    contenido: dict[str, list] = {}
    for capitulo in envoltura.findall(_q("chapter")):
        id_pieza = capitulo.get(f"{{{NS_XML}}}id", "")[len(_PREFIJO) :]
        contenido[id_pieza] = [h for h in capitulo if h.tag != _q("title")]
    return contenido


def _siglas(libro: Libro, elemento: etree._Element) -> None:
    for sigla in sorted(libro.siglas, key=lambda s: s.sigla.upper()):
        entrada = _sub(elemento, "glossentry", **{f"{{{NS_XML}}}id": f"sigla-{slug(sigla.sigla)}"})
        termino = _sub(entrada, "glossterm")
        _sub(termino, "acronym", sigla.sigla)
        definicion = _sub(entrada, "glossdef")
        parrafo = _sub(definicion, "para")
        if sigla.idioma and sigla.idioma != libro.idioma:
            extranjera = _sub(parrafo, "foreignphrase", sigla.desarrollo)
            extranjera.set(f"{{{NS_XML}}}lang", sigla.idioma)
        else:
            parrafo.text = sigla.desarrollo


def _glosario(libro: Libro, elemento: etree._Element) -> None:
    for entrada_glosario in sorted(libro.glosario, key=lambda e: slug(e.termino)):
        entrada = _sub(
            elemento, "glossentry", **{f"{{{NS_XML}}}id": f"glos-{slug(entrada_glosario.termino)}"}
        )
        _sub(entrada, "glossterm", entrada_glosario.termino)
        definicion = _sub(entrada, "glossdef")
        _sub(definicion, "para", entrada_glosario.definicion)
        for destino in entrada_glosario.vease:
            _sub(definicion, "glossseealso", otherterm=f"glos-{slug(destino)}")


def _bibliografia(libro: Libro, elemento: etree._Element, compuesta: list) -> None:
    """Entradas de la bibliografia. Si citeproc la compuso (`compuesta`), se
    usa su texto, en el estilo y el orden del estilo de cita; si no, el
    formato APA propio."""
    entradas = [p for p in compuesta if (p.get(f"{{{NS_XML}}}id") or "").startswith("ref-")]
    if entradas:
        for parrafo in entradas:
            id_ref = parrafo.get(f"{{{NS_XML}}}id")
            entrada = _sub(elemento, "bibliomixed", **{f"{{{NS_XML}}}id": id_ref})
            entrada.text = parrafo.text
            for hijo in parrafo:
                entrada.append(hijo)
        return
    for referencia, clave in zip(libro.referencias, claves_bibtex(libro.referencias), strict=True):
        entrada = _sub(elemento, "bibliomixed", **{f"{{{NS_XML}}}id": f"ref-{clave}"})
        entrada.text = formatear_referencia(referencia)


def _pieza(libro: Libro, pieza: Pieza, id_pieza: str, contenido: dict[str, list]) -> etree._Element:
    tag = _ELEMENTO_POR_TIPO[pieza.tipo]
    elemento = etree.Element(_q(tag), nsmap=_NSMAP)
    elemento.set(f"{{{NS_XML}}}id", id_pieza)
    if tag in ("preface", "chapter") and pieza.tipo.value not in ("prefacio", "capitulo"):
        elemento.set("role", pieza.tipo.value)
    if pieza.tipo == TipoPieza.SIGLAS:
        elemento.set("role", "siglas")
    idioma = libro.idioma_de(pieza)
    if idioma != libro.idioma:
        elemento.set(f"{{{NS_XML}}}lang", idioma)
    _info_pieza(libro, pieza, elemento)

    if pieza.tipo == TipoPieza.SIGLAS:
        _siglas(libro, elemento)
    elif pieza.tipo == TipoPieza.GLOSARIO:
        _glosario(libro, elemento)
    elif pieza.tipo == TipoPieza.BIBLIOGRAFIA:
        _bibliografia(libro, elemento, contenido.get(_ID_BIBLIOGRAFIA, []))
    elif pieza.tipo == TipoPieza.INDICE:
        # Vacío a propósito: DocBook lo arma de los <indexterm> del texto.
        pass
    else:
        for hijo in contenido.get(id_pieza, []):
            elemento.append(hijo)
        if len(elemento) == 1:
            # Pieza sin texto: DocBook exige contenido despues de <info>.
            _sub(elemento, "para")
    return elemento


def generar_docbook(libro: Libro, carpeta: Path) -> str:
    """Devuelve el canonico DocBook 5.2 del libro como texto XML."""
    raiz = etree.Element(_q("book"), nsmap=_NSMAP, version="5.2")
    raiz.set(f"{{{NS_XML}}}lang", libro.idioma)
    raiz.set(f"{{{NS_XML}}}id", slug(libro.titulo))
    _info_libro(libro, raiz)

    ids = dict(zip(map(id, libro.piezas), ids_de_piezas(libro), strict=True))
    textos = {
        ids[id(pieza)]: leer_pieza(pieza, carpeta)
        for pieza in libro.piezas
        if pieza.tipo not in PIEZAS_GENERADAS
    }
    with tempfile.TemporaryDirectory(prefix="jats_pub_bib_") as temporal:
        ruta_bib = Path(temporal) / "referencias.bib"
        ruta_bib.write_text(referencias_a_bibtex(libro.referencias), encoding="utf-8")
        contenido = _convertir_piezas(
            textos,
            ruta_bib,
            libro.idioma,
            ruta_csl(libro.estilo_cita),
            filtro_lua(libro) if libro.indice else None,
        )

    for nombre_parte, piezas in libro.partes():
        destino = raiz
        if nombre_parte:
            destino = _sub(raiz, "part", **{f"{{{NS_XML}}}id": f"parte-{slug(nombre_parte)}"})
            info_parte = _sub(destino, "info")
            _sub(info_parte, "title", nombre_parte)
        for pieza in piezas:
            destino.append(_pieza(libro, pieza, ids[id(pieza)], contenido))

    etree.indent(raiz, space="  ")
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", pretty_print=True).decode(
        "utf-8"
    )


@lru_cache(maxsize=1)
def _rng_docbook() -> etree.RelaxNG:
    return etree.RelaxNG(etree.parse(str(_RUTA_RNG)))


def validar_docbook(docbook_xml: str) -> ResultadoValidacionDocbook:
    """Valida contra el RNG de DocBook 5.2 y comprueba que cada enlace
    interno (cita, remision del glosario) apunte a un id existente: el RNG
    solo mira la forma, no si el destino existe."""
    try:
        documento = etree.fromstring(docbook_xml.encode("utf-8"))
    except etree.XMLSyntaxError as error:
        return ResultadoValidacionDocbook(False, [f"XML mal formado: {error}"])
    esquema = _rng_docbook()
    errores = []
    if not esquema.validate(documento):
        # Los errores de IDREF los reporta tambien la comprobacion de abajo,
        # con su linea (lxml los da con linea 0).
        errores += [
            f"línea {e.line}: {e.message}" for e in esquema.error_log if "IDREF" not in e.message
        ]
    ids = {e.get(f"{{{NS_XML}}}id") for e in documento.iter() if e.get(f"{{{NS_XML}}}id")}
    for elemento in documento.iter():
        for atributo in ("linkend", "otherterm"):
            destino = elemento.get(atributo)
            if destino and destino not in ids:
                errores.append(
                    f"línea {elemento.sourceline}: {atributo}={destino!r} no apunta a ningún id"
                )
    return ResultadoValidacionDocbook(not errores, errores)
