"""Estilos de cita: APA 7, ISO 690, IEEE, Vancouver y Chicago, con los CSL
oficiales del proyecto Citation Style Language (jats_pub/estilos_cita/).

gbpublisher compone las citas con paquetes de LaTeX (APA, ISO 690, IEEE,
Vancouver). Aquí las compone citeproc con CSL, de modo que el mismo estilo
sale igual en el PDF, el HTML, el EPUB y el JATS.
"""

from dataclasses import dataclass
from pathlib import Path

_CARPETA = Path(__file__).resolve().parent / "estilos_cita"


@dataclass(frozen=True)
class EstiloCita:
    clave: str
    nombre: str
    archivo: str

    @property
    def ruta(self) -> Path:
        return _CARPETA / self.archivo


_CATALOGO = (
    EstiloCita("apa", "APA 7.ª edición (autor-fecha)", "apa.csl"),
    EstiloCita("iso690", "ISO 690 autor-fecha (español)", "iso690-author-date-es.csl"),
    EstiloCita("iso690-numerico", "ISO 690 numérico", "iso690-numeric-en.csl"),
    EstiloCita("ieee", "IEEE (numérico)", "ieee.csl"),
    EstiloCita("vancouver", "Vancouver / NLM (numérico)", "nlm-citation-sequence.csl"),
    EstiloCita("chicago", "Chicago 18.ª edición (autor-fecha)", "chicago-author-date.csl"),
)
ESTILOS = {e.clave: e for e in _CATALOGO}


class EstiloDesconocido(ValueError):
    pass


def validar_estilo(clave: str | None) -> str | None:
    """Normaliza la clave del estilo; None o vacio = estilo por defecto de pandoc."""
    if clave is None or not str(clave).strip():
        return None
    clave = str(clave).strip().lower()
    if clave not in ESTILOS:
        raise EstiloDesconocido(
            f"Estilo de cita desconocido: {clave!r}. Disponibles: {', '.join(ESTILOS)}"
        )
    return clave


def ruta_csl(clave: str | None) -> Path | None:
    clave = validar_estilo(clave)
    return ESTILOS[clave].ruta if clave else None
