"""Valida el JATS canonico contra el esquema XSD real de NISO JATS Archiving 1.2
(no solo que este bien formado). El paquete de esquemas se distribuye aparte
del codigo (ver README de instalacion): se descarga una vez desde
https://public.nlm.nih.gov/projects/jats/archiving/1.2/xsd/ y se referencia por
ruta de configuracion, igual que Quarto/TinyTeX.
"""

from dataclasses import dataclass
from pathlib import Path

from lxml import etree


class EsquemaNoEncontrado(RuntimeError):
    """Se lanza cuando no se encuentra el XSD de JATS Archiving en la ruta dada."""


@dataclass(frozen=True)
class ResultadoValidacion:
    valido: bool
    errores: list[str]


def validar_contra_jats_archiving(jats_xml: str, ruta_xsd: Path) -> ResultadoValidacion:
    """Valida `jats_xml` contra el XSD principal de JATS Archiving 1.2.

    `ruta_xsd` debe apuntar a JATS-archivearticle1.xsd dentro del paquete de
    esquemas descargado (ver jats_pub.entorno para la resolucion de rutas).
    """
    if not ruta_xsd.exists():
        raise EsquemaNoEncontrado(f"No existe el esquema XSD en: {ruta_xsd}")

    esquema_doc = etree.parse(str(ruta_xsd))
    esquema = etree.XMLSchema(esquema_doc)

    documento = etree.fromstring(jats_xml.encode("utf-8"))
    valido = esquema.validate(documento)
    errores = [str(error) for error in esquema.error_log] if not valido else []
    return ResultadoValidacion(valido=valido, errores=errores)
