"""Chequeos de calidad editorial del cuerpo del articulo, deterministas (no
LLM). Se ejecutan sobre el Markdown ya limpio, antes de renderizar, para que
el editor los vea junto al resto de validaciones del pipeline.

El cruce de referencias contra CrossRef vive aparte
(`referencias_crossref.py`) porque requiere red y es lento: no se corre por
defecto en el pipeline, solo bajo pedido explicito (CLI `verificar-refs`).
"""

from dataclasses import dataclass

from jats_pub.calidad.estilo import (
    ProblemaComillas,
    RepeticionCercana,
    chequear_balance_comillas,
    chequear_repeticiones_cercanas,
)

__all__ = [
    "ProblemaComillas",
    "RepeticionCercana",
    "ResultadoCalidad",
    "chequear_balance_comillas",
    "chequear_calidad_texto",
    "chequear_repeticiones_cercanas",
]


@dataclass(frozen=True)
class ResultadoCalidad:
    problemas_comillas: list[ProblemaComillas]
    repeticiones_cercanas: list[RepeticionCercana]

    @property
    def sin_problemas(self) -> bool:
        return not self.problemas_comillas and not self.repeticiones_cercanas


def chequear_calidad_texto(texto: str, ventana_repeticion: int = 80) -> ResultadoCalidad:
    """Corre los chequeos locales (sin red) de calidad editorial sobre un texto."""
    return ResultadoCalidad(
        problemas_comillas=chequear_balance_comillas(texto),
        repeticiones_cercanas=chequear_repeticiones_cercanas(texto, ventana=ventana_repeticion),
    )
