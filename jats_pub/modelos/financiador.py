"""Financiamiento estructurado: quien financio la investigacion, con su
identificador, y bajo que proyecto.

Un "Financiado por Minciencias" en texto libre no lo puede leer ninguna
maquina. Con el ROR o el Funder ID (Open Funder Registry de Crossref) el
financiador queda desambiguado y el articulo aparece en los informes de
produccion del propio financiador. Sale a <funding-group> del JATS y al
bloque fundref del deposito Crossref (lo mismo que gbpublisher 0.0.485 agrego
para libros, aqui para articulos).
"""

from pydantic import BaseModel, field_validator

from jats_pub.identificadores import (
    IdentificadorInvalido,
    normalizar_funder_id,
    normalizar_ror,
    url_doi,
    url_ror,
)


class Financiador(BaseModel):
    nombre: str
    ror: str | None = None
    funder_id: str | None = None
    numero_proyecto: str | None = None

    @field_validator("ror")
    @classmethod
    def validar_ror(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_ror(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @field_validator("funder_id")
    @classmethod
    def validar_funder_id(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        try:
            return normalizar_funder_id(valor)
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @property
    def identificador_url(self) -> str | None:
        """URL del identificador preferido: Funder ID (lo que Crossref
        historicamente espera en fundref) y, si no hay, ROR.
        """
        if self.funder_id:
            return url_doi(self.funder_id)
        if self.ror:
            return url_ror(self.ror)
        return None

    @property
    def tipo_identificador(self) -> str | None:
        if self.funder_id:
            return "doi"
        if self.ror:
            return "ror"
        return None
