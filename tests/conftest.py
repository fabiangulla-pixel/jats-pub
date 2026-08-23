"""Configuracion compartida de la suite.

El pipeline de renderizado (PDF, PDF/A, HTML y la conversion docx -> markdown)
depende de Quarto, que es una herramienta externa y no una dependencia de pip.
En una maquina sin Quarto esos tests no pueden pasar, pero tampoco deben
FALLAR: un fallo dice "el codigo esta roto", y lo que ocurre es que falta una
herramienta. Se saltan con el motivo explicito, y quien tenga Quarto instalado
los ve ejecutarse de verdad.
"""

import socket

import pytest

from jats_pub.entorno import HerramientaNoEncontrada, localizar_quarto


def _hay_quarto() -> bool:
    try:
        localizar_quarto()
    except HerramientaNoEncontrada:
        return False
    return True


def _hay_red() -> bool:
    try:
        socket.create_connection(("api.crossref.org", 443), timeout=3).close()
    except OSError:
        return False
    return True


HAY_QUARTO = _hay_quarto()
HAY_RED = _hay_red()

requiere_quarto = pytest.mark.skipif(
    not HAY_QUARTO,
    reason=(
        "Quarto no esta en el PATH. Instalalo desde https://quarto.org/docs/download/ "
        "para ejecutar los tests de renderizado (jats-pub doctor lo verifica)."
    ),
)

requiere_red = pytest.mark.skipif(
    not HAY_RED,
    reason="Sin conexion a api.crossref.org: se salta el cruce real de referencias.",
)
