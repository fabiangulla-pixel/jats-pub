"""Carga de metadatos de revista + articulo desde un archivo YAML.

Mientras no exista la GUI con formularios (equivalente a los de gbpublisher),
el YAML es la via de captura de metadatos: un archivo legible que el editor
escribe una vez junto al .docx. La GUI de fases posteriores escribira/leera
este mismo formato, asi que no es un desvio sino la base.
"""

from pathlib import Path

import yaml
from pydantic import ValidationError

from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.revista import Revista


class MetadatosInvalidos(ValueError):
    """Se lanza cuando el YAML de metadatos no existe o no valida contra los modelos."""


def cargar_metadatos(ruta_yaml: Path) -> tuple[Revista, Articulo]:
    """Lee un YAML con claves 'revista' y 'articulo' y devuelve ambos modelos validados."""
    if not ruta_yaml.exists():
        raise MetadatosInvalidos(f"No existe el archivo de metadatos: {ruta_yaml}")

    contenido = yaml.safe_load(ruta_yaml.read_text(encoding="utf-8"))
    if not isinstance(contenido, dict):
        raise MetadatosInvalidos(f"El YAML no tiene la estructura esperada: {ruta_yaml}")

    for clave in ("revista", "articulo"):
        if clave not in contenido:
            raise MetadatosInvalidos(f"Falta la clave '{clave}' en {ruta_yaml}")

    try:
        revista = Revista(**contenido["revista"])
        articulo = Articulo(**contenido["articulo"])
    except ValidationError as error:
        raise MetadatosInvalidos(f"Metadatos invalidos en {ruta_yaml}:\n{error}") from error

    return revista, articulo
