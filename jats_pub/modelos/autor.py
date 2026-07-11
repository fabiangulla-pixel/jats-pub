"""Modelo de autor/contribuyente, mapeado a <contrib> de JATS.

Los roles reflejan los que gbpublisher expone en su formulario de autoria
(autor principal, editor, traductor, prologuista, etc.) y corresponden a los
valores esperados del atributo contrib-type en JATS.
"""

import re
from enum import StrEnum

from pydantic import BaseModel, field_validator

_ORCID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")


class RolContribuyente(StrEnum):
    AUTOR = "author"
    EDITOR = "editor"
    TRADUCTOR = "translator"
    PROLOGUISTA = "foreword"
    EPILOGUISTA = "afterword"
    ANOTADOR = "annotator"
    COMENTARISTA = "commentator"
    AUTOR_INTRODUCCION = "introduction"


class Autor(BaseModel):
    nombre: str
    apellido: str
    orcid: str | None = None
    afiliacion: str | None = None
    email: str | None = None
    rol: RolContribuyente = RolContribuyente.AUTOR

    @field_validator("orcid")
    @classmethod
    def validar_formato_orcid(cls, valor: str | None) -> str | None:
        if valor is not None and not _ORCID_RE.match(valor):
            raise ValueError(f"ORCID invalido: {valor!r} (formato esperado 0000-0000-0000-0000)")
        return valor

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombre} {self.apellido}"
