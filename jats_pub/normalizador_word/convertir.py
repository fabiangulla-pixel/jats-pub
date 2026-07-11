"""Convierte un .docx a Markdown usando Pandoc como motor.

Esta es la primera etapa del pipeline (equivalente al conversor Word->Markdown
que gbpublisher trae integrado): produce un Markdown "mas o menos limpio" que
luego pasa por las reglas de limpieza (limpieza.py) y el marcado semantico.
"""

import subprocess
from pathlib import Path

from jats_pub.entorno import localizar_pandoc


class ConversionFallida(RuntimeError):
    """Se lanza cuando Pandoc no logra convertir el archivo de entrada."""


def docx_a_markdown(ruta_docx: Path) -> str:
    """Convierte un archivo .docx a texto Markdown (GitHub-flavored).

    Lanza ConversionFallida si el archivo no existe, no es .docx valido, o
    Pandoc termina con error.
    """
    if not ruta_docx.exists():
        raise ConversionFallida(f"No existe el archivo: {ruta_docx}")
    if ruta_docx.suffix.lower() != ".docx":
        raise ConversionFallida(f"Se esperaba un archivo .docx, se recibio: {ruta_docx.suffix}")

    pandoc = localizar_pandoc()
    resultado = subprocess.run(
        [str(pandoc), str(ruta_docx), "--from", "docx", "--to", "gfm", "--wrap=preserve"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if resultado.returncode != 0:
        raise ConversionFallida(f"Pandoc fallo al convertir {ruta_docx}:\n{resultado.stderr}")
    return resultado.stdout
