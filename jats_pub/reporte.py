"""Construye el reporte textual de un `ResultadoPipeline`: una lista de lineas
en espaniol, listas para imprimir. Vive separado de la CLI para que la GUI
(jats_pub/gui/) muestre exactamente el mismo reporte sin duplicar la logica
de formato -- un solo lugar que sabe interpretar cada validacion/chequeo.
"""

from jats_pub.auditor import lineas_informe
from jats_pub.pipeline import ResultadoPipeline
from jats_pub.validadores_web import falla, lineas_validacion_web


def lineas_reporte(resultado: ResultadoPipeline) -> list[str]:
    """Devuelve el reporte completo como lineas de texto, en el mismo orden
    en que se corren las etapas del pipeline.
    """
    lineas: list[str] = []

    if resultado.reporte_limpieza is not None:
        lineas.append(f"[limpieza] {resultado.reporte_limpieza.total_cambios} cambios aplicados")

    for formato, ruta in resultado.salidas.items():
        lineas.append(f"[salida] {formato}: {ruta}")

    if resultado.validacion_jats is not None:
        if resultado.validacion_jats.valido:
            lineas.append("[jats] VÁLIDO contra NISO JATS Archiving 1.2")
        else:
            lineas.append("[jats] INVÁLIDO:")
            lineas += [f"  - {error}" for error in resultado.validacion_jats.errores]

    if resultado.validacion_crossref is not None:
        if resultado.validacion_crossref.valido:
            lineas.append("[crossref] VÁLIDO contra el esquema oficial Crossref 5.5.0")
        else:
            lineas.append("[crossref] INVÁLIDO:")
            lineas += [f"  - {error}" for error in resultado.validacion_crossref.errores]

    if resultado.validacion_doaj is not None:
        if resultado.validacion_doaj.valido:
            lineas.append("[doaj] VÁLIDO según las reglas de la API de DOAJ")
        else:
            lineas.append("[doaj] INVÁLIDO (DOAJ lo rechazaría):")
            lineas += [f"  - {error}" for error in resultado.validacion_doaj.errores]
        lineas += [
            f"  [doaj:advertencia] {advertencia}"
            for advertencia in resultado.validacion_doaj.advertencias
        ]

    if resultado.validacion_pdfa is not None:
        if resultado.validacion_pdfa.valido:
            lineas.append("[pdfa] VÁLIDO PDF/A-2b (veraPDF)")
        else:
            lineas.append(f"[pdfa] INVÁLIDO:\n  {resultado.validacion_pdfa.detalle}")

    if resultado.validacion_html is not None:
        lineas += lineas_validacion_web(resultado.validacion_html, "html")
    if resultado.validacion_epub is not None:
        lineas += lineas_validacion_web(resultado.validacion_epub, "epub")

    if resultado.chequeo_scielo is not None:
        if resultado.chequeo_scielo.valido:
            lineas.append("[scielo] cumple las reglas de estilo críticas de SPS")
        else:
            lineas.append("[scielo] NO cumple reglas críticas de estilo SPS:")
            lineas += [
                f"  - {chequeo.regla}: {chequeo.detalle}"
                for chequeo in resultado.chequeo_scielo.chequeos
                if chequeo.critico and not chequeo.cumple
            ]
        lineas += [
            f"  [scielo:recomendado] {chequeo.regla}: {chequeo.detalle}"
            for chequeo in resultado.chequeo_scielo.recomendaciones_pendientes
        ]

    if resultado.chequeo_redalyc is not None:
        if resultado.chequeo_redalyc.completo:
            lineas.append("[redalyc] metadatos completos según las guías de autor públicas")
        else:
            lineas.append("[redalyc] metadatos incompletos (no bloqueante, sin esquema oficial):")
            lineas += [
                f"  - {chequeo.campo}: {chequeo.detalle}"
                for chequeo in resultado.chequeo_redalyc.faltantes
            ]

    if resultado.chequeo_calidad is not None:
        if resultado.chequeo_calidad.sin_problemas:
            lineas.append("[calidad] sin problemas de comillas ni repeticiones cercanas")
        else:
            lineas.append("[calidad] problemas detectados (no bloqueante):")
            lineas += [
                f"  - comillas {problema.tipo}: {problema.detalle}"
                for problema in resultado.chequeo_calidad.problemas_comillas
            ]
            lineas += [
                f"  - repetición '{rep.palabra}' a {rep.distancia} caracteres "
                f"(posiciones {rep.posicion_primera} y {rep.posicion_segunda})"
                for rep in resultado.chequeo_calidad.repeticiones_cercanas
            ]

    if resultado.auditoria is not None:
        lineas += lineas_informe(resultado.auditoria, con_remedios=False)

    return lineas


def hubo_fallo(resultado: ResultadoPipeline) -> bool:
    """Solo las validaciones bloqueantes cuentan como fallo: JATS, CrossRef,
    DOAJ, PDF/A, las reglas criticas de SciELO y los hallazgos bloqueantes
    del auditor. Redalyc, calidad y los hallazgos no bloqueantes del auditor
    son recomendaciones (igual que en gbpublisher/SciELO real).
    """
    return any(
        [
            resultado.validacion_jats is not None and not resultado.validacion_jats.valido,
            resultado.validacion_crossref is not None and not resultado.validacion_crossref.valido,
            resultado.validacion_doaj is not None and not resultado.validacion_doaj.valido,
            resultado.validacion_pdfa is not None and not resultado.validacion_pdfa.valido,
            resultado.chequeo_scielo is not None and not resultado.chequeo_scielo.valido,
            resultado.auditoria is not None and not resultado.auditoria.apto,
            falla(resultado.validacion_html),
            falla(resultado.validacion_epub),
        ]
    )
