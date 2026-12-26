"""Pipeline de libros: ficha YAML + piezas → DocBook, PDF, HTML, EPUB,
depósito Crossref y depósito Thoth.

Una salida que falla no detiene las demás. Cada problema queda en el
resultado, y el informe lo muestra junto a lo que sí se generó.
"""

from dataclasses import dataclass, field
from pathlib import Path

from jats_pub.canonico.pdfa import ResultadoValidacionPdfa, validar_pdfa
from jats_pub.indexadores.crossref import (
    DepositoIncompleto,
    ResultadoValidacionCrossref,
    validar_deposito,
)
from jats_pub.libros.cargar import cargar_libro
from jats_pub.libros.crossref_libro import generar_deposito_libro, piezas_depositables
from jats_pub.libros.docbook import ResultadoValidacionDocbook, generar_docbook, validar_docbook
from jats_pub.libros.quarto_libro import FORMATOS_LIBRO, RenderLibroFallido, renderizar_libro
from jats_pub.libros.thoth import RevisionThoth, generar_thoth, revisar_thoth, thoth_a_json
from jats_pub.validadores_web import (
    ResultadoValidacionWeb,
    falla,
    lineas_validacion_web,
    validar_epub,
    validar_html,
)

FORMATOS_LIBRO_VALIDOS = ("docbook", "pdf", "pdfa", "html", "epub", "crossref", "thoth")


class FormatoLibroDesconocido(ValueError):
    pass


@dataclass
class ResultadoLibro:
    titulo: str = ""
    archivos: dict[str, Path] = field(default_factory=dict)
    validacion_docbook: ResultadoValidacionDocbook | None = None
    validacion_crossref: ResultadoValidacionCrossref | None = None
    validacion_pdfa: ResultadoValidacionPdfa | None = None
    validacion_epub: ResultadoValidacionWeb | None = None
    validacion_html: ResultadoValidacionWeb | None = None
    capitulos_crossref: int = 0
    revision_thoth: RevisionThoth | None = None
    errores: list[str] = field(default_factory=list)


def procesar_libro(
    ruta_yaml: Path,
    salidas: Path,
    formatos: tuple[str, ...] = ("docbook", "pdf", "html", "epub"),
    nombre_base: str | None = None,
) -> ResultadoLibro:
    desconocidos = [f for f in formatos if f not in FORMATOS_LIBRO_VALIDOS]
    if desconocidos:
        raise FormatoLibroDesconocido(
            f"Formatos no válidos para libros: {', '.join(desconocidos)}. "
            f"Válidos: {', '.join(FORMATOS_LIBRO_VALIDOS)}"
        )
    libro = cargar_libro(ruta_yaml)
    carpeta = ruta_yaml.parent
    base = nombre_base or ruta_yaml.stem
    salidas.mkdir(parents=True, exist_ok=True)
    resultado = ResultadoLibro(titulo=libro.titulo)

    if "docbook" in formatos:
        docbook = generar_docbook(libro, carpeta)
        ruta = salidas / f"{base}_docbook.xml"
        ruta.write_text(docbook, encoding="utf-8")
        resultado.archivos["docbook"] = ruta
        resultado.validacion_docbook = validar_docbook(docbook)

    if "crossref" in formatos:
        try:
            deposito = generar_deposito_libro(libro, carpeta)
        except DepositoIncompleto as error:
            resultado.errores.append(f"[crossref] {error}")
        else:
            ruta = salidas / f"{base}_crossref.xml"
            ruta.write_text(deposito, encoding="utf-8")
            resultado.archivos["crossref"] = ruta
            resultado.validacion_crossref = validar_deposito(deposito)
            resultado.capitulos_crossref = len(piezas_depositables(libro))

    if "thoth" in formatos:
        resultado.revision_thoth = revisar_thoth(libro)
        ruta = salidas / f"{base}_thoth.json"
        ruta.write_text(thoth_a_json(generar_thoth(libro, carpeta)), encoding="utf-8")
        resultado.archivos["thoth"] = ruta

    a_componer = [f for f in FORMATOS_LIBRO if f in formatos]
    if a_componer:
        try:
            compuestos = renderizar_libro(libro, carpeta, salidas, base, a_componer)
        except RenderLibroFallido as error:
            resultado.errores.append(f"[composición] {error}")
        else:
            resultado.archivos.update(compuestos.archivos)
            if "pdfa" in compuestos.archivos:
                resultado.validacion_pdfa = validar_pdfa(compuestos.archivos["pdfa"])
            if "epub" in compuestos.archivos:
                resultado.validacion_epub = validar_epub(compuestos.archivos["epub"])
            if "html" in compuestos.archivos:
                # Todo el libro en HTML, no solo la portada.
                resultado.validacion_html = validar_html(compuestos.archivos["html"].parent)

    return resultado


def lineas_reporte_libro(resultado: ResultadoLibro) -> list[str]:
    lineas = [f"[libro] {resultado.titulo}"]
    for formato, ruta in resultado.archivos.items():
        lineas.append(f"[salida] {formato}: {ruta}")
    if resultado.validacion_docbook is not None:
        if resultado.validacion_docbook.valido:
            lineas.append("[docbook] VÁLIDO contra DocBook 5.2 (RNG oficial de OASIS)")
        else:
            lineas.append("[docbook] INVÁLIDO:")
            lineas += [f"  - {e}" for e in resultado.validacion_docbook.errores[:20]]
    if resultado.validacion_crossref is not None:
        if resultado.validacion_crossref.valido:
            lineas.append(
                "[crossref] VÁLIDO contra el esquema oficial Crossref 5.5.0 "
                f"(libro + {resultado.capitulos_crossref} capítulos con DOI)"
            )
        else:
            lineas.append("[crossref] INVÁLIDO:")
            lineas += [f"  - {e[:300]}" for e in resultado.validacion_crossref.errores[:10]]
    if resultado.validacion_pdfa is not None:
        if resultado.validacion_pdfa.valido:
            lineas.append("[pdfa] VÁLIDO PDF/A-2b (veraPDF)")
        else:
            lineas.append(f"[pdfa] INVÁLIDO: {resultado.validacion_pdfa.detalle[:1500]}")
    if resultado.validacion_epub is not None:
        lineas += lineas_validacion_web(resultado.validacion_epub, "epub")
    if resultado.validacion_html is not None:
        lineas += lineas_validacion_web(resultado.validacion_html, "html")
    if resultado.revision_thoth is not None:
        revision = resultado.revision_thoth
        lineas.append("[thoth] apto para enviar" if revision.apto else "[thoth] NO apto:")
        lineas += [f"  - ERROR: {e}" for e in revision.errores]
        lineas += [f"  - aviso: {a}" for a in revision.avisos]
    lineas += resultado.errores
    return lineas


def hubo_fallo_libro(resultado: ResultadoLibro) -> bool:
    return bool(
        resultado.errores
        or (resultado.validacion_docbook and not resultado.validacion_docbook.valido)
        or (resultado.validacion_crossref and not resultado.validacion_crossref.valido)
        or (resultado.validacion_pdfa and not resultado.validacion_pdfa.valido)
        or (resultado.revision_thoth and not resultado.revision_thoth.apto)
        or falla(resultado.validacion_epub)
        or falla(resultado.validacion_html)
    )
