"""Modelo de referencia bibliografica, mapeado a <ref>/<element-citation> de JATS."""

from enum import StrEnum

from pydantic import BaseModel, field_validator

from jats_pub.identificadores import IdentificadorInvalido, normalizar_doi, normalizar_issn


class TipoReferencia(StrEnum):
    """Valores de publication-type recomendados por JATS4R. Declararlo deja
    que el indexador sepa si `fuente` es una revista, una editorial o un
    sitio web, en vez de adivinarlo.
    """

    REVISTA = "journal"
    LIBRO = "book"
    TESIS = "thesis"
    INFORME = "report"
    CONGRESO = "confproc"
    DATOS = "data"
    SOFTWARE = "software"
    WEB = "webpage"
    PREPRINT = "preprint"
    OTRO = "other"


class Referencia(BaseModel):
    autores: str
    titulo: str
    anio: int
    fuente: str
    tipo: TipoReferencia = TipoReferencia.REVISTA
    doi: str | None = None
    url: str | None = None
    volumen: str | None = None
    numero: str | None = None
    paginas: str | None = None
    # ISSN de la revista citada: Crossref lo usa para emparejar la cita con
    # el registro aunque el titulo de la revista venga abreviado.
    issn: str | None = None
    editorial: str | None = None

    @field_validator("doi")
    @classmethod
    def validar_doi(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_doi(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @field_validator("issn")
    @classmethod
    def validar_issn(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_issn(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    def _partes_paginas(self) -> list[str]:
        if not self.paginas:
            return []
        return [p.strip() for p in self.paginas.replace("–", "-").split("-")]

    @property
    def pagina_inicial(self) -> str | None:
        partes = self._partes_paginas()
        return partes[0] or None if partes else None

    @property
    def pagina_final(self) -> str | None:
        partes = self._partes_paginas()
        return partes[1] or None if len(partes) > 1 else None
