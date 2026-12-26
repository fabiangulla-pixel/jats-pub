"""Orquestador de punta a punta: .docx + metadatos YAML -> JATS canonico
validado + PDF + HTML en una carpeta de salidas.

Es el equivalente al flujo completo de gbpublisher (Word -> MD -> canonico ->
tuberias de salida), en una sola llamada. Cada salida parte del mismo cuerpo
Markdown + los mismos metadatos: single source publishing.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from jats_pub.auditor import InformeAuditoria, auditar_bytes, informe_html
from jats_pub.calidad import ResultadoCalidad, chequear_calidad_texto
from jats_pub.canonico.bibliografia import referencias_a_bibtex
from jats_pub.canonico.enriquecer import enriquecer_jats
from jats_pub.canonico.generar_qmd import construir_qmd
from jats_pub.canonico.metadatos_html import inyectar_metadatos_scholarly
from jats_pub.canonico.pdfa import ResultadoValidacionPdfa, generar_pdfa, validar_pdfa
from jats_pub.canonico.render import renderizar_a_archivo, renderizar_jats
from jats_pub.canonico.validar import ResultadoValidacion, validar_contra_jats_archiving
from jats_pub.entorno import localizar_xsd_jats_archiving
from jats_pub.estilos import ruta_csl
from jats_pub.indexadores.crossref import (
    ResultadoValidacionCrossref,
    generar_deposito,
    validar_deposito,
)
from jats_pub.indexadores.doaj import (
    ResultadoValidacionDoaj,
    generar_articulo_doaj,
    validar_articulo_doaj,
)
from jats_pub.indexadores.redalyc import ResultadoRedalyc, chequear_completitud_redalyc
from jats_pub.indexadores.scielo import ResultadoScielo, chequear_estilo_scielo
from jats_pub.metadatos import cargar_metadatos
from jats_pub.normalizador_word.convertir import docx_a_markdown
from jats_pub.normalizador_word.limpieza import ReporteLimpieza, limpiar_markdown
from jats_pub.normalizador_word.secciones import extraer_cuerpo
from jats_pub.validadores_web import ResultadoValidacionWeb, validar_epub, validar_html

FORMATOS_VALIDOS = (
    "jats",
    "pdf",
    "pdfa",
    "html",
    "epub",
    "crossref",
    "doaj",
    "scielo",
    "redalyc",
    "calidad",
    "auditoria",
)


class FormatoDesconocido(ValueError):
    """Se lanza cuando se pide un formato de salida que el pipeline no conoce."""


@dataclass
class ResultadoPipeline:
    salidas: dict[str, Path] = field(default_factory=dict)
    reporte_limpieza: ReporteLimpieza | None = None
    validacion_jats: ResultadoValidacion | None = None
    validacion_crossref: ResultadoValidacionCrossref | None = None
    validacion_doaj: ResultadoValidacionDoaj | None = None
    validacion_pdfa: ResultadoValidacionPdfa | None = None
    validacion_epub: ResultadoValidacionWeb | None = None
    validacion_html: ResultadoValidacionWeb | None = None
    chequeo_scielo: ResultadoScielo | None = None
    chequeo_redalyc: ResultadoRedalyc | None = None
    chequeo_calidad: ResultadoCalidad | None = None
    auditoria: InformeAuditoria | None = None


def procesar_articulo(
    ruta_docx: Path,
    ruta_metadatos: Path,
    carpeta_salidas: Path,
    formatos: tuple[str, ...] = FORMATOS_VALIDOS,
) -> ResultadoPipeline:
    """Corre el pipeline completo y deja cada salida en `carpeta_salidas`.

    El JATS solo se considera exitoso si valida contra el XSD real de NISO
    JATS Archiving; si no valida, se guarda igual (para inspeccion) pero el
    resultado lo reporta como invalido.
    """
    desconocidos = set(formatos) - set(FORMATOS_VALIDOS)
    if desconocidos:
        raise FormatoDesconocido(
            f"Formatos no soportados: {sorted(desconocidos)}. Validos: {FORMATOS_VALIDOS}"
        )

    revista, articulo = cargar_metadatos(ruta_metadatos)
    resultado = ResultadoPipeline()

    markdown_crudo = docx_a_markdown(ruta_docx)
    markdown_limpio, resultado.reporte_limpieza = limpiar_markdown(markdown_crudo)
    cuerpo = extraer_cuerpo(markdown_limpio)

    carpeta_salidas.mkdir(parents=True, exist_ok=True)
    base = ruta_docx.stem

    csl = ruta_csl(revista.estilo_cita)
    ruta_bib: Path | None = None
    if articulo.referencias:
        ruta_bib = carpeta_salidas / f"{base}.bib"
        ruta_bib.write_text(referencias_a_bibtex(articulo.referencias), encoding="utf-8")
        resultado.salidas["bib"] = ruta_bib

    # SciELO y el auditor revisan el JATS canonico: se genera si se pidio
    # "jats", "scielo" o "auditoria" (sin que esos dos impliquen escribir el
    # .xml como salida si el usuario no lo pidio explicitamente).
    jats_final: str | None = None
    if {"jats", "scielo", "auditoria"} & set(formatos):
        qmd_jats = construir_qmd(
            articulo,
            cuerpo,
            ruta_bib=ruta_bib.name if ruta_bib else None,
            csl=csl,
            idioma=revista.idioma,
            formato="jats_archiving",
        )
        jats_borrador = renderizar_jats(qmd_jats, ruta_bib=ruta_bib)
        jats_final = enriquecer_jats(jats_borrador, articulo, revista)

    if "jats" in formatos:
        assert jats_final is not None
        resultado.validacion_jats = validar_contra_jats_archiving(
            jats_final, localizar_xsd_jats_archiving()
        )
        ruta_jats = carpeta_salidas / f"{base}.xml"
        ruta_jats.write_text(jats_final, encoding="utf-8")
        resultado.salidas["jats"] = ruta_jats

    if "scielo" in formatos:
        assert jats_final is not None
        resultado.chequeo_scielo = chequear_estilo_scielo(jats_final)

    if "auditoria" in formatos:
        assert jats_final is not None
        resultado.auditoria = auditar_bytes(jats_final.encode("utf-8"), nombre=f"{base}.xml")
        ruta_auditoria = carpeta_salidas / f"{base}_auditoria.html"
        ruta_auditoria.write_text(
            informe_html([resultado.auditoria], titulo=f"Auditoría JATS: {base}"),
            encoding="utf-8",
        )
        resultado.salidas["auditoria"] = ruta_auditoria

    if "redalyc" in formatos:
        resultado.chequeo_redalyc = chequear_completitud_redalyc(revista, articulo)

    if "calidad" in formatos:
        resultado.chequeo_calidad = chequear_calidad_texto(cuerpo)

    if "pdf" in formatos:
        qmd_pdf = construir_qmd(
            articulo,
            cuerpo,
            ruta_bib=ruta_bib.name if ruta_bib else None,
            csl=csl,
            idioma=revista.idioma,
            formato="pdf",
        )
        resultado.salidas["pdf"] = renderizar_a_archivo(
            qmd_pdf, "pdf", carpeta_salidas / f"{base}.pdf", ruta_bib=ruta_bib
        )

    if "pdfa" in formatos:
        ruta_pdfa = generar_pdfa(
            articulo,
            cuerpo,
            carpeta_salidas / f"{base}_pdfa.pdf",
            ruta_bib=ruta_bib,
            idioma=f"{revista.idioma}-CO" if revista.idioma == "es" else revista.idioma,
            csl=csl,
        )
        resultado.validacion_pdfa = validar_pdfa(ruta_pdfa)
        resultado.salidas["pdfa"] = ruta_pdfa

    if "html" in formatos:
        qmd_html = construir_qmd(
            articulo,
            cuerpo,
            ruta_bib=ruta_bib.name if ruta_bib else None,
            csl=csl,
            idioma=revista.idioma,
            formato="html",
        )
        ruta_html = renderizar_a_archivo(
            qmd_html, "html", carpeta_salidas / f"{base}.html", ruta_bib=ruta_bib
        )
        html_con_metadatos = inyectar_metadatos_scholarly(
            ruta_html.read_text(encoding="utf-8"), articulo, revista
        )
        ruta_html.write_text(html_con_metadatos, encoding="utf-8")
        resultado.salidas["html"] = ruta_html
        # Se valida ya con los metadatos inyectados: también se revisa lo nuestro.
        resultado.validacion_html = validar_html(ruta_html)

    if "epub" in formatos:
        qmd_epub = construir_qmd(
            articulo,
            cuerpo,
            ruta_bib=ruta_bib.name if ruta_bib else None,
            csl=csl,
            idioma=revista.idioma,
            formato="epub",
        )
        resultado.salidas["epub"] = renderizar_a_archivo(
            qmd_epub, "epub", carpeta_salidas / f"{base}.epub", ruta_bib=ruta_bib
        )
        resultado.validacion_epub = validar_epub(resultado.salidas["epub"])

    if "crossref" in formatos:
        deposito = generar_deposito(revista, articulo)
        resultado.validacion_crossref = validar_deposito(deposito)
        ruta_deposito = carpeta_salidas / f"{base}_crossref.xml"
        ruta_deposito.write_text(deposito, encoding="utf-8")
        resultado.salidas["crossref"] = ruta_deposito

    if "doaj" in formatos:
        payload = generar_articulo_doaj(revista, articulo)
        resultado.validacion_doaj = validar_articulo_doaj(payload)
        ruta_doaj = carpeta_salidas / f"{base}_doaj.json"
        ruta_doaj.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        resultado.salidas["doaj"] = ruta_doaj

    return resultado
