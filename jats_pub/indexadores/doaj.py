"""Generacion, validacion local y envio del articulo para DOAJ (API JSON).

DOAJ no ofrece sandbox de pruebas (a diferencia de CrossRef), asi que
gbpublisher envia y espera la respuesta para saber si algo estaba mal. La
mejora aqui es un validador local que imita las reglas documentadas de la API
de DOAJ y separa error critico (rechazo seguro) de advertencia (deseable),
para que el editor corrija ANTES de gastar el envio.

El envio real usa la comunicacion maquina-maquina de DOAJ (POST /api/articles
con api_key), que ademas soporta actualizacion parcial via PUT si se conserva
el id que devuelve DOAJ — la ventaja que el propio autor de gbpublisher
destaca sobre CrossRef.
"""

from dataclasses import dataclass

import requests

from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.revista import Revista

URL_API_DOAJ = "https://doaj.org/api/articles"


@dataclass(frozen=True)
class ResultadoValidacionDoaj:
    valido: bool
    errores: list[str]
    advertencias: list[str]


@dataclass(frozen=True)
class RespuestaDoaj:
    exito: bool
    id_articulo: str | None
    detalle: str


def generar_articulo_doaj(revista: Revista, articulo: Articulo) -> dict:
    """Construye el JSON (bibjson) que la API de DOAJ espera para un articulo."""
    autores = [
        {
            "name": autor.nombre_completo,
            **({"affiliation": autor.afiliacion} if autor.afiliacion else {}),
            **({"orcid_id": f"https://orcid.org/{autor.orcid}"} if autor.orcid else {}),
        }
        for autor in articulo.autores
    ]

    identificadores = []
    if revista.issn_impreso:
        identificadores.append({"type": "pissn", "id": revista.issn_impreso})
    if revista.issn_electronico:
        identificadores.append({"type": "eissn", "id": revista.issn_electronico})
    if articulo.doi:
        identificadores.append({"type": "doi", "id": articulo.doi})

    journal: dict = {"title": revista.nombre, "language": [revista.idioma]}
    if articulo.volumen:
        journal["volume"] = articulo.volumen
    if articulo.numero:
        journal["number"] = articulo.numero
    if revista.institucion_editora:
        journal["publisher"] = revista.institucion_editora

    bibjson: dict = {
        "title": articulo.titulo,
        "author": autores,
        "abstract": articulo.resumen_es,
        "identifier": identificadores,
        "journal": journal,
        "keywords": articulo.palabras_clave_es,
    }
    if articulo.fecha_publicacion:
        bibjson["year"] = str(articulo.fecha_publicacion.year)
        bibjson["month"] = str(articulo.fecha_publicacion.month)
    if articulo.url:
        bibjson["link"] = [{"type": "fulltext", "url": articulo.url, "content_type": "text/html"}]
    if articulo.primera_pagina:
        bibjson["start_page"] = articulo.primera_pagina
    if articulo.ultima_pagina:
        bibjson["end_page"] = articulo.ultima_pagina

    return {"bibjson": bibjson}


def validar_articulo_doaj(payload: dict) -> ResultadoValidacionDoaj:
    """Valida en local el JSON contra las reglas documentadas de la API de DOAJ.

    Errores = rechazo seguro del lado de DOAJ. Advertencias = el deposito
    entra pero con metadatos pobres (afecta el descubrimiento del articulo).
    """
    errores: list[str] = []
    advertencias: list[str] = []
    bibjson = payload.get("bibjson", {})

    if not bibjson.get("title"):
        errores.append("bibjson.title es obligatorio")

    autores = bibjson.get("author", [])
    if not autores:
        errores.append("bibjson.author debe tener al menos un autor")
    elif any(not a.get("name") for a in autores):
        errores.append("todo autor debe tener 'name'")

    identificadores = bibjson.get("identifier", [])
    tipos = {i.get("type") for i in identificadores}
    if not tipos & {"pissn", "eissn"}:
        errores.append(
            "se requiere al menos un ISSN (pissn o eissn) que coincida con la revista en DOAJ"
        )

    if not bibjson.get("abstract"):
        advertencias.append("sin abstract: DOAJ lo acepta pero el articulo pierde visibilidad")
    if "doi" not in tipos:
        advertencias.append("sin DOI: recomendado para vincular citas")
    if not bibjson.get("link"):
        advertencias.append("sin link de texto completo: los lectores no podran llegar al articulo")
    if not bibjson.get("keywords"):
        advertencias.append("sin keywords: afecta la busqueda dentro de DOAJ")
    if not bibjson.get("year"):
        advertencias.append("sin anio de publicacion")

    return ResultadoValidacionDoaj(valido=not errores, errores=errores, advertencias=advertencias)


def enviar_articulo(
    payload: dict, api_key: str, url_base: str = URL_API_DOAJ, timeout: int = 30
) -> RespuestaDoaj:
    """Envia el articulo a DOAJ via API (maquina a maquina).

    Devuelve el id del articulo creado (el "ticket" que permite updates
    posteriores via PUT) o el detalle del rechazo.
    """
    respuesta = requests.post(url_base, params={"api_key": api_key}, json=payload, timeout=timeout)
    if respuesta.status_code == 201:
        cuerpo = respuesta.json()
        return RespuestaDoaj(exito=True, id_articulo=cuerpo.get("id"), detalle="creado")
    return RespuestaDoaj(
        exito=False,
        id_articulo=None,
        detalle=f"HTTP {respuesta.status_code}: {respuesta.text[:500]}",
    )
