"""Catalogo de licencias abiertas con identificador SPDX.

Antes las URL de tres licencias vivian en `enriquecer.py`: cualquier otra
licencia salia en el JATS sin enlace, y Crossref/SciELO/DOAJ reconocen la
licencia por su URL, no por el texto. gbpublisher paso a un catalogo de
licencias en su base (esquema 1.2.0); este es el equivalente sin base.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Licencia:
    spdx: str
    nombre: str
    url: str


_CATALOGO: tuple[Licencia, ...] = (
    Licencia(
        "CC-BY-4.0",
        "Creative Commons Atribucion 4.0",
        "https://creativecommons.org/licenses/by/4.0/",
    ),
    Licencia(
        "CC-BY-SA-4.0",
        "Creative Commons Atribucion-CompartirIgual 4.0",
        "https://creativecommons.org/licenses/by-sa/4.0/",
    ),
    Licencia(
        "CC-BY-NC-4.0",
        "Creative Commons Atribucion-NoComercial 4.0",
        "https://creativecommons.org/licenses/by-nc/4.0/",
    ),
    Licencia(
        "CC-BY-NC-SA-4.0",
        "Creative Commons Atribucion-NoComercial-CompartirIgual 4.0",
        "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    ),
    Licencia(
        "CC-BY-ND-4.0",
        "Creative Commons Atribucion-SinDerivadas 4.0",
        "https://creativecommons.org/licenses/by-nd/4.0/",
    ),
    Licencia(
        "CC-BY-NC-ND-4.0",
        "Creative Commons Atribucion-NoComercial-SinDerivadas 4.0",
        "https://creativecommons.org/licenses/by-nc-nd/4.0/",
    ),
    Licencia(
        "CC0-1.0",
        "Creative Commons Dedicacion al dominio publico 1.0",
        "https://creativecommons.org/publicdomain/zero/1.0/",
    ),
    Licencia(
        "CC-BY-3.0",
        "Creative Commons Atribucion 3.0 (no adaptada)",
        "https://creativecommons.org/licenses/by/3.0/",
    ),
    Licencia(
        "CC-BY-NC-SA-3.0",
        "Creative Commons Atribucion-NoComercial-CompartirIgual 3.0 (no adaptada)",
        "https://creativecommons.org/licenses/by-nc-sa/3.0/",
    ),
    Licencia(
        "CC-BY-NC-ND-3.0",
        "Creative Commons Atribucion-NoComercial-SinDerivadas 3.0 (no adaptada)",
        "https://creativecommons.org/licenses/by-nc-nd/3.0/",
    ),
)

_POR_SPDX = {lic.spdx.upper(): lic for lic in _CATALOGO}


def licencias_disponibles() -> list[str]:
    """Identificadores SPDX en el orden en que se ofrecen en la GUI."""
    return [lic.spdx for lic in _CATALOGO]


def buscar_licencia(spdx: str) -> Licencia | None:
    """Busca por identificador SPDX sin distinguir mayusculas. None si no esta."""
    return _POR_SPDX.get(spdx.strip().upper())


def url_licencia(spdx: str) -> str | None:
    licencia = buscar_licencia(spdx)
    return licencia.url if licencia else None


def spdx_desde_url(url: str) -> str | None:
    """Inverso de `url_licencia`, tolerante a http/https y a la barra final."""
    clave = url.strip().lower().replace("http://", "https://").rstrip("/") + "/"
    for lic in _CATALOGO:
        if lic.url == clave:
            return lic.spdx
    return None
