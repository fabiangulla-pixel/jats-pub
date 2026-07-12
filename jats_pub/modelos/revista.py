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
    idioma: str = "es"
    # Datos del depositante para registros CrossRef; si faltan se usan los de
    # la propia revista/institucion.
    depositante_nombre: str | None = None
    depositante_email: str | None = None
    registrante: str | None = None
