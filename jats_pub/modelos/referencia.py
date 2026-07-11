"""Modelo de referencia bibliografica, mapeado a <ref>/<element-citation> de JATS."""

from pydantic import BaseModel


class Referencia(BaseModel):
    autores: str
    titulo: str
    anio: int
    fuente: str
    doi: str | None = None
    url: str | None = None
    volumen: str | None = None
    numero: str | None = None
    paginas: str | None = None
