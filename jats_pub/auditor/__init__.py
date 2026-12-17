"""Auditor de XML JATS: verifica cualquier archivo JATS (propio o ajeno) por
capas y emite un informe con codigo, impacto, consecuencia y remedio.
"""

from jats_pub.auditor.catalogo import CATALOGO, Impacto
from jats_pub.auditor.modelo import Hallazgo, InformeAuditoria
from jats_pub.auditor.reglas import auditar_archivo, auditar_bytes
from jats_pub.auditor.salida import informe_html, informe_json, lineas_informe

__all__ = [
    "CATALOGO",
    "Hallazgo",
    "Impacto",
    "InformeAuditoria",
    "auditar_archivo",
    "auditar_bytes",
    "informe_html",
    "informe_json",
    "lineas_informe",
]
