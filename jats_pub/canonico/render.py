"""Invoca `quarto render` sobre un .qmd para producir cada salida (JATS, PDF,
HTML, EPUB). Todo se ejecuta en un directorio temporal aislado para no dejar
residuos (.quarto/, _files/) en el proyecto del usuario.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from jats_pub.entorno import localizar_quarto

_EXTENSION_POR_FORMATO = {
    "jats_archiving": "xml",
    "pdf": "pdf",
    "html": "html",
    "epub": "epub",
}


class RenderFallido(RuntimeError):
    """Se lanza cuando Quarto termina con error al renderizar."""


def _renderizar_en_temporal(
    qmd_texto: str,
    formato: str,
    ruta_bib: Path | None,
    directorio: Path,
    archivos_extra: dict[str, str] | None = None,
) -> Path:
    quarto = localizar_quarto()
    ruta_qmd = directorio / "articulo.qmd"
    ruta_qmd.write_text(qmd_texto, encoding="utf-8")

    if ruta_bib is not None:
        destino_bib = directorio / ruta_bib.name
        destino_bib.write_text(ruta_bib.read_text(encoding="utf-8"), encoding="utf-8")

    for nombre, contenido in (archivos_extra or {}).items():
        (directorio / nombre).write_text(contenido, encoding="utf-8")

    resultado = subprocess.run(
        [str(quarto), "render", str(ruta_qmd), "--to", formato],
        capture_output=True,
        text=True,
        cwd=directorio,
        check=False,
    )
    if resultado.returncode != 0:
        raise RenderFallido(f"Quarto fallo al renderizar a {formato}:\n{resultado.stderr}")

    extension = _EXTENSION_POR_FORMATO[formato]
    ruta_salida = directorio / f"articulo.{extension}"
    if not ruta_salida.exists():
        raise RenderFallido(
            f"Quarto no genero el archivo esperado en {ruta_salida}.\nSalida: {resultado.stdout}"
        )
    return ruta_salida


def renderizar_jats(qmd_texto: str, ruta_bib: Path | None = None) -> str:
    """Renderiza un documento .qmd a JATS Archiving y devuelve el XML como texto."""
    with tempfile.TemporaryDirectory(prefix="jats_pub_render_") as directorio_temp:
        ruta_salida = _renderizar_en_temporal(
            qmd_texto, "jats_archiving", ruta_bib, Path(directorio_temp)
        )
        return ruta_salida.read_text(encoding="utf-8")


def renderizar_a_archivo(
    qmd_texto: str,
    formato: str,
    destino: Path,
    ruta_bib: Path | None = None,
    archivos_extra: dict[str, str] | None = None,
) -> Path:
    """Renderiza un documento .qmd (pdf, html o epub) y copia el resultado a `destino`."""
    with tempfile.TemporaryDirectory(prefix="jats_pub_render_") as directorio_temp:
        ruta_salida = _renderizar_en_temporal(
            qmd_texto, formato, ruta_bib, Path(directorio_temp), archivos_extra
        )
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ruta_salida, destino)
        return destino
