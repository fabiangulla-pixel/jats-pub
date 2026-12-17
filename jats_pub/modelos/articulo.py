"""Modelo de articulo, mapeado a <article-meta> de JATS.

Distingue explicitamente los campos en espaniol e ingles porque JATS requiere
declarar el idioma de cada <abstract>/<kwd-group> por separado (xml:lang), tal
como se vio en la salida real de gbpublisher (resumen en 3 idiomas).
"""

import datetime
from enum import StrEnum

from pydantic import BaseModel, field_validator

from jats_pub.identificadores import IdentificadorInvalido, normalizar_doi
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia


class TipoArticulo(StrEnum):
    INVESTIGACION = "research-article"
    REVISION = "review-article"
    EDITORIAL = "editorial"
    RESENIA = "book-review"
    REPORTE_CASO = "case-report"
    CARTA = "letter"


class Articulo(BaseModel):
    titulo: str
    subtitulo: str | None = None
    # Titulo en ingles: SciELO y Redalyc lo piden para articulos en otro
    # idioma; va a <trans-title-group xml:lang="en">.
    titulo_en: str | None = None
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
    financiamiento: list[Financiador] = []
    conflicto_intereses: str | None = None
    referencias: list[Referencia] = []

    @field_validator("doi")
    @classmethod
    def validar_doi(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_doi(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @property
    def es_bilingue(self) -> bool:
        return self.resumen_en is not None

    @property
    def autores_principales(self) -> list[Autor]:
        return [a for a in self.autores if a.rol == RolContribuyente.AUTOR]
