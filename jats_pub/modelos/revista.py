"""Modelo de revista, mapeado a <journal-meta> de JATS."""

from pydantic import BaseModel


class Revista(BaseModel):
    nombre: str
    issn_impreso: str | None = None
    issn_electronico: str | None = None
    editor_jefe: str | None = None
    email: str | None = None
    institucion_editora: str
    licencia: str = "CC-BY-4.0"
    url: str | None = None
