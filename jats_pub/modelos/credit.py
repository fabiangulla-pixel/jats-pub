"""Taxonomia CRediT (Contributor Roles Taxonomy, ANSI/NISO Z39.104-2022).

Declara QUE hizo cada autor (conceptualizacion, analisis formal, redaccion...)
en vez de solo su orden en la firma. SciELO la pide para la declaracion de
contribuciones y JATS4R recomienda marcarla con <role vocab="credit">. El
valor de cada miembro es el identificador del termino en credit.niso.org.
"""

from enum import StrEnum

URL_VOCABULARIO_CREDIT = "https://credit.niso.org/"


class RolCredit(StrEnum):
    CONCEPTUALIZACION = "conceptualization"
    CURADURIA_DATOS = "data-curation"
    ANALISIS_FORMAL = "formal-analysis"
    ADQUISICION_FONDOS = "funding-acquisition"
    INVESTIGACION = "investigation"
    METODOLOGIA = "methodology"
    ADMINISTRACION_PROYECTO = "project-administration"
    RECURSOS = "resources"
    SOFTWARE = "software"
    SUPERVISION = "supervision"
    VALIDACION = "validation"
    VISUALIZACION = "visualization"
    REDACCION_BORRADOR = "writing-original-draft"
    REDACCION_REVISION = "writing-review-editing"

    @property
    def nombre_en(self) -> str:
        return _NOMBRES[self][0]

    @property
    def nombre_es(self) -> str:
        return _NOMBRES[self][1]

    @property
    def url(self) -> str:
        return f"{URL_VOCABULARIO_CREDIT}contributor-roles/{self.value}/"


_NOMBRES: dict[RolCredit, tuple[str, str]] = {
    RolCredit.CONCEPTUALIZACION: ("Conceptualization", "Conceptualizacion"),
    RolCredit.CURADURIA_DATOS: ("Data curation", "Curaduria de datos"),
    RolCredit.ANALISIS_FORMAL: ("Formal analysis", "Analisis formal"),
    RolCredit.ADQUISICION_FONDOS: ("Funding acquisition", "Adquisicion de fondos"),
    RolCredit.INVESTIGACION: ("Investigation", "Investigacion"),
    RolCredit.METODOLOGIA: ("Methodology", "Metodologia"),
    RolCredit.ADMINISTRACION_PROYECTO: ("Project administration", "Administracion del proyecto"),
    RolCredit.RECURSOS: ("Resources", "Recursos"),
    RolCredit.SOFTWARE: ("Software", "Software"),
    RolCredit.SUPERVISION: ("Supervision", "Supervision"),
    RolCredit.VALIDACION: ("Validation", "Validacion"),
    RolCredit.VISUALIZACION: ("Visualization", "Visualizacion"),
    RolCredit.REDACCION_BORRADOR: ("Writing - original draft", "Redaccion - borrador original"),
    RolCredit.REDACCION_REVISION: (
        "Writing - review & editing",
        "Redaccion - revision y edicion",
    ),
}
