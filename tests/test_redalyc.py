import datetime

from jats_pub.indexadores.redalyc import chequear_completitud_redalyc
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.revista import Revista


def _revista(**extra) -> Revista:
    datos = {
        "nombre": "Acta Colombiana de Psicologia",
        "issn_electronico": "0123-9155",
        "institucion_editora": "Universidad Catolica de Colombia",
    }
    datos.update(extra)
    return Revista(**datos)


def _articulo(**extra) -> Articulo:
    datos = {
        "titulo": "Bienestar psicologico y uso de redes sociales",
        "titulo_en": "Psychological well-being and social media use",
        "autores": [
            Autor(
                nombre="Maria Fernanda",
                apellido="Rojas Delgado",
                orcid="0000-0002-1825-0097",
                afiliacion="Universidad Catolica de Colombia",
            ),
        ],
        "resumen_es": "Resumen.",
        "resumen_en": "Abstract.",
        "palabras_clave_es": ["bienestar"],
        "palabras_clave_en": ["well-being"],
        "doi": "10.14718/acp.2026.29.1.5",
        "fecha_publicacion": datetime.date(2026, 7, 1),
    }
    datos.update(extra)
    return Articulo(**datos)


def test_articulo_completo_pasa_todos_los_chequeos() -> None:
    resultado = chequear_completitud_redalyc(_revista(), _articulo())
    assert resultado.completo
    assert resultado.faltantes == []


def test_detecta_autor_sin_afiliacion() -> None:
    autor_sin_afiliacion = Autor(nombre="Camilo", apellido="Suarez")
    resultado = chequear_completitud_redalyc(_revista(), _articulo(autores=[autor_sin_afiliacion]))
    assert not resultado.completo
    por_campo = {c.campo: c for c in resultado.chequeos}
    assert not por_campo["autores_con_afiliacion"].presente
    assert "Camilo Suarez" in por_campo["autores_con_afiliacion"].detalle


def test_detecta_falta_de_bilinguismo_y_doi() -> None:
    resultado = chequear_completitud_redalyc(
        _revista(), _articulo(resumen_en=None, palabras_clave_en=[], doi=None)
    )
    assert not resultado.completo
    campos_faltantes = {c.campo for c in resultado.faltantes}
    assert "resumen_en" in campos_faltantes
    assert "palabras_clave_en" in campos_faltantes
    assert "doi" in campos_faltantes
