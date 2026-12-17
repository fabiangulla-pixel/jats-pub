"""Modelo de autor/contribuyente, mapeado a <contrib> de JATS.

Los roles reflejan los que gbpublisher expone en su formulario de autoria
(autor principal, editor, traductor, prologuista, etc.) y corresponden a los
valores esperados del atributo contrib-type en JATS.
"""

from enum import StrEnum

from pydantic import BaseModel, field_validator

from jats_pub.identificadores import IdentificadorInvalido, normalizar_orcid, normalizar_ror
from jats_pub.modelos.credit import RolCredit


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
    # ROR de la institucion de afiliacion (https://ror.org): sin el, la
    # afiliacion es texto libre que ningun indexador puede desambiguar.
    afiliacion_ror: str | None = None
    email: str | None = None
    rol: RolContribuyente = RolContribuyente.AUTOR
    correspondencia: bool = False
    roles_credit: list[RolCredit] = []

    @field_validator("orcid")
    @classmethod
    def validar_orcid(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_orcid(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @field_validator("afiliacion_ror")
    @classmethod
    def validar_ror(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_ror(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombre} {self.apellido}"
