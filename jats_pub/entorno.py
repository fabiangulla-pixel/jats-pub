"""Localiza las herramientas externas del pipeline (Quarto, Pandoc) sin asumir
una ruta fija de instalacion: primero busca en PATH, luego junto a Quarto
(Quarto trae su propio Pandoc empaquetado en tools/pandoc.exe).
"""

import shutil
from pathlib import Path


class HerramientaNoEncontrada(RuntimeError):
    """Se lanza cuando no se encuentra una herramienta externa requerida."""


def localizar_quarto() -> Path:
    encontrado = shutil.which("quarto")
    if encontrado is None:
        raise HerramientaNoEncontrada(
            "No se encontro 'quarto' en PATH. Instalalo desde "
            "https://quarto.org/docs/download/ o agrega su carpeta bin/ al PATH."
        )
    return Path(encontrado)


def localizar_pandoc() -> Path:
    encontrado = shutil.which("pandoc")
    if encontrado is not None:
        return Path(encontrado)

    quarto_bin = localizar_quarto().parent
    candidato = quarto_bin / "tools" / "pandoc.exe"
    if candidato.exists():
        return candidato

    raise HerramientaNoEncontrada(
        f"No se encontro 'pandoc' en PATH ni junto a la instalacion de Quarto ({candidato})."
    )


def localizar_xsd_jats_archiving() -> Path:
    """Ruta al XSD principal de JATS Archiving 1.2, vendorizado dentro del
    paquete (a diferencia de Quarto/TinyTeX, el esquema es chico y estable, no
    hace falta instalarlo aparte).
    """
    ruta = (
        Path(__file__).resolve().parent
        / "canonico"
        / "esquemas"
        / "jats_archiving_1_2"
        / "JATS-archivearticle1.xsd"
    )
    if not ruta.exists():
        raise HerramientaNoEncontrada(f"No se encontro el esquema JATS Archiving en: {ruta}")
    return ruta
