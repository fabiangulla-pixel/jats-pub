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


def localizar_verapdf() -> Path:
    """Localiza el veraPDF instalado via `quarto install verapdf`."""
    encontrado = shutil.which("verapdf")
    if encontrado is not None:
        return Path(encontrado)

    candidato = Path.home() / "AppData" / "Local" / "quarto" / "verapdf" / "verapdf.bat"
    if candidato.exists():
        return candidato

    raise HerramientaNoEncontrada(
        "No se encontro veraPDF. Instalalo con: quarto install verapdf (requiere Java 8+ en PATH)."
    )


def localizar_java() -> Path:
    """Localiza java.exe: primero en PATH, luego el JRE portatil de C:\\build_rf\\java."""
    encontrado = shutil.which("java")
    if encontrado is not None:
        return Path(encontrado)

    base = Path("C:/build_rf/java")
    if base.exists():
        candidatos = sorted(base.glob("*/bin/java.exe"), reverse=True)
        if candidatos:
            return candidatos[0]

    raise HerramientaNoEncontrada(
        "No se encontro Java (necesario para veraPDF). Descarga un JRE portatil "
        "de https://adoptium.net/ o agrega java al PATH."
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
