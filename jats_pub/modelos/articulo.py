"""Modelo de articulo, mapeado a <article-meta> de JATS.

Distingue explicitamente los campos en espaniol e ingles porque JATS requiere
declarar el idioma de cada <abstract>/<kwd-group> por separado (xml:lang), tal
como se vio en la salida real de gbpublisher (resumen en 3 idiomas).
"""

from enum import StrEnum

from pydantic import BaseModel

from jats_pub.modelos.autor import Autor
from jats_pub.modelos.referencia import Referencia


class TipoArticulo(StrEnum):
    INVESTIGACION = "research-article"
    REVISION = "review-article"
    EDITORIAL = "editorial"


class Articulo(BaseModel):
    titulo: str
    subtitulo: str | None = None
    tipo_articulo: TipoArticulo = TipoArticulo.INVESTIGACION
    autores: list[Autor]
    resumen_es: str
    resumen_en: str | None = None
    palabras_clave_es: list[str] = []
    palabras_clave_en: list[str] = []
    doi: str | None = None
    referencias: list[Referencia] = []

    @property
    def es_bilingue(self) -> bool:
        return self.resumen_en is not None
