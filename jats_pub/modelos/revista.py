"""Modelo de revista, mapeado a <journal-meta> de JATS."""

from pydantic import BaseModel, field_validator

from jats_pub.identificadores import IdentificadorInvalido, normalizar_issn


class Revista(BaseModel):
    nombre: str
    # Abreviatura ISO 4 del titulo (p. ej. "Acta Colomb. Psicol."): va a
    # <abbrev-journal-title> y a <abbrev_title> de Crossref.
    abreviatura: str | None = None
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

    @field_validator("issn_impreso", "issn_electronico")
    @classmethod
    def validar_issn(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_issn(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error
