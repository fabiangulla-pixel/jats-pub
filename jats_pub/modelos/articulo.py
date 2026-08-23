"""Modelo de articulo, mapeado a <article-meta> de JATS.

Distingue explicitamente los campos en espaniol e ingles porque JATS requiere
declarar el idioma de cada <abstract>/<kwd-group> por separado (xml:lang), tal
como se vio en la salida real de gbpublisher (resumen en 3 idiomas).
"""

import datetime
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
    url: str | None = None
    fecha_publicacion: datetime.date | None = None
    volumen: str | None = None
    numero: str | None = None
    primera_pagina: str | None = None
    ultima_pagina: str | None = None
    fecha_recepcion: datetime.date | None = None
    fecha_aceptacion: datetime.date | None = None
    referencias: list[Referencia] = []

    @property
    def es_bilingue(self) -> bool:
        return self.resumen_en is not None
