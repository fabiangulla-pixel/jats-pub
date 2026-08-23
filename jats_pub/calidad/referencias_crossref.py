"""Cruza cada referencia bibliografica que declara DOI contra el registro real
en CrossRef (api.crossref.org/works/{doi}), para detectar el error clasico de
correccion: un autor/anio/titulo mal tipeado en la bibliografia que el DOI
correcto desmiente. gbpublisher no tenia este cruce; aqui se agrega porque el
dato de verificacion (la API publica de CrossRef) existe y es gratuita.

Requiere red. Si la consulta falla por conectividad (no por DOI invalido), se
levanta ErrorConsultaCrossref en vez de reportar un falso "no coincide".
"""

import re
from dataclasses import dataclass

import requests

from jats_pub.modelos.referencia import Referencia

URL_CROSSREF_WORKS = "https://api.crossref.org/works/{doi}"


class ErrorConsultaCrossref(RuntimeError):
    """Se lanza cuando la consulta a la API de CrossRef falla por red/timeout,
    a diferencia de un DOI que simplemente no existe (404, respuesta valida).
    """


@dataclass(frozen=True)
class CruceReferencia:
    doi: str
    encontrada: bool
    anio_coincide: bool | None
    titulo_coincide: bool | None
    detalle: str


def _normalizar_titulo(titulo: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", titulo.lower())


def cruzar_referencia_con_crossref(
    referencia: Referencia, timeout: float = 10.0
) -> CruceReferencia:
    """Consulta CrossRef para el DOI de una `Referencia` y compara anio/titulo
    declarados contra el registro oficial. `referencia` es un
    `jats_pub.modelos.referencia.Referencia`.
    """
    if not referencia.doi:
        return CruceReferencia(
            doi="",
            encontrada=False,
            anio_coincide=None,
            titulo_coincide=None,
            detalle="sin DOI declarado: no se puede cruzar contra CrossRef",
        )

    try:
        respuesta = requests.get(URL_CROSSREF_WORKS.format(doi=referencia.doi), timeout=timeout)
    except requests.RequestException as error:
        raise ErrorConsultaCrossref(
            f"No se pudo consultar CrossRef para el DOI {referencia.doi}: {error}"
        ) from error

    if respuesta.status_code == 404:
        return CruceReferencia(
            doi=referencia.doi,
            encontrada=False,
            anio_coincide=None,
            titulo_coincide=None,
            detalle="el DOI no existe en CrossRef (posible error de tipeo)",
        )
    respuesta.raise_for_status()

    mensaje = respuesta.json()["message"]
    anio_crossref = None
    for campo_fecha in ("published-print", "published-online", "published"):
        fecha = mensaje.get(campo_fecha)
        if fecha and fecha.get("date-parts") and fecha["date-parts"][0]:
            anio_crossref = fecha["date-parts"][0][0]
            break

    # CrossRef separa el subtitulo ("Beyond money" / "Toward an economy of
    # well-being" como title/subtitle), mientras que la referencia declarada
    # suele traer el titulo completo con los dos puntos incluidos.
    titulo_crossref = (mensaje.get("title") or [""])[0]
    subtitulo_crossref = (mensaje.get("subtitle") or [""])[0]
    if subtitulo_crossref:
        titulo_crossref = f"{titulo_crossref}: {subtitulo_crossref}"
    anio_coincide = anio_crossref == referencia.anio if anio_crossref is not None else None
    titulo_coincide = _normalizar_titulo(titulo_crossref) == _normalizar_titulo(referencia.titulo)

    detalles = []
    if anio_coincide is False:
        detalles.append(f"anio declarado {referencia.anio} != CrossRef {anio_crossref}")
    if not titulo_coincide:
        detalles.append(f"titulo declarado difiere del de CrossRef: {titulo_crossref!r}")
    detalle = "; ".join(detalles) if detalles else "coincide con el registro de CrossRef"

    return CruceReferencia(
        doi=referencia.doi,
        encontrada=True,
        anio_coincide=anio_coincide,
        titulo_coincide=titulo_coincide,
        detalle=detalle,
    )


def cruzar_referencias_con_crossref(
    referencias: list[Referencia], timeout: float = 10.0
) -> list[CruceReferencia]:
    """Cruza solo las referencias que declaran DOI (las que no, no se pueden
    verificar por este medio y no se reportan como error).
    """
    return [
        cruzar_referencia_con_crossref(referencia, timeout=timeout)
        for referencia in referencias
        if referencia.doi
    ]
