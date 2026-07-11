"""Reglas de limpieza para el Markdown que produce Pandoc a partir de un .docx.

Cada regla es independiente y puede activarse/desactivarse. Nunca se modifica
el texto de entrada in-place: siempre se devuelve un texto nuevo mas un reporte
de cuantas veces se aplico cada regla, para que el cambio sea auditable (una
de las reglas de negocio explicitas del modulo "normalizador de archivos Word"
del paquete de especificaciones de Flujo Editorial).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Regla:
    nombre: str
    categoria: str
    aplicar: Callable[[str], tuple[str, int]]
    activa: bool = True


def _colapsar_espacios_multiples(texto: str) -> tuple[str, int]:
    resultado, cuenta = re.subn(r"[^\S\n]{2,}", " ", texto)
    return resultado, cuenta


def _quitar_espacios_antes_de_puntuacion(texto: str) -> tuple[str, int]:
    resultado, cuenta = re.subn(r"\s+([,.;:!?])", r"\1", texto)
    return resultado, cuenta


def _normalizar_comillas_rectas_a_tipograficas(texto: str) -> tuple[str, int]:
    cuenta = 0

    def reemplazar_par(match: re.Match[str]) -> str:
        nonlocal cuenta
        cuenta += 1
        return f"“{match.group(1)}”"

    resultado = re.sub(r'"([^"]*)"', reemplazar_par, texto)
    return resultado, cuenta


REGLAS_POR_DEFECTO: tuple[Regla, ...] = (
    Regla("espacios_multiples", "espaciado", _colapsar_espacios_multiples),
    Regla("espacio_antes_de_puntuacion", "espaciado", _quitar_espacios_antes_de_puntuacion),
    Regla("comillas_tipograficas", "tipografia", _normalizar_comillas_rectas_a_tipograficas),
)


@dataclass(frozen=True)
class ReporteLimpieza:
    ocurrencias_por_regla: dict[str, int]

    @property
    def total_cambios(self) -> int:
        return sum(self.ocurrencias_por_regla.values())


def limpiar_markdown(
    texto: str, reglas: tuple[Regla, ...] = REGLAS_POR_DEFECTO
) -> tuple[str, ReporteLimpieza]:
    """Aplica las reglas activas en orden y devuelve el texto limpio + reporte.

    No modifica `texto` in-place (los str de Python son inmutables de por si,
    pero se documenta la garantia porque es una regla de negocio explicita).
    """
    resultado = texto
    ocurrencias: dict[str, int] = {}
    for regla in reglas:
        if not regla.activa:
            continue
        resultado, cuenta = regla.aplicar(resultado)
        ocurrencias[regla.nombre] = cuenta
    return resultado, ReporteLimpieza(ocurrencias_por_regla=ocurrencias)
