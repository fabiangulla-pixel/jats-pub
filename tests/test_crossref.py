import datetime

import pytest

from jats_pub.indexadores.crossref import (
    DepositoIncompleto,
    generar_deposito,
    validar_deposito,
)
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.revista import Revista


def _revista() -> Revista:
    return Revista(
        nombre="Acta Colombiana de Psicologia",
        issn_electronico="0123-9155",
        institucion_editora="Universidad Catolica de Colombia",
        email="acta.psicologia@ucatolica.edu.co",
    )


def _articulo(**extra) -> Articulo:
    datos = {
        "titulo": "Bienestar psicologico y uso de redes sociales",
        "autores": [
            Autor(
                nombre="Maria Fernanda",
                apellido="Rojas Delgado",
                orcid="0000-0002-1825-0097",
                afiliacion="Universidad Catolica de Colombia",
            ),
            Autor(nombre="Camilo Andres", apellido="Suarez Pena"),
        ],
        "resumen_es": "Resumen.",
        "doi": "10.14718/acp.2026.29.1.5",
        "url": "https://actacolombianapsicologia.ucatolica.edu.co/article/view/demo",
        "fecha_publicacion": datetime.date(2026, 7, 1),
        "volumen": "29",
        "numero": "1",
        "primera_pagina": "45",
        "ultima_pagina": "62",
    }
    datos.update(extra)
    return Articulo(**datos)


def test_deposito_incompleto_lista_los_campos_faltantes() -> None:
    articulo_sin_doi = _articulo(doi=None, url=None, fecha_publicacion=None)
    with pytest.raises(DepositoIncompleto) as excinfo:
        generar_deposito(_revista(), articulo_sin_doi)
    mensaje = str(excinfo.value)
    assert "articulo.doi" in mensaje
    assert "articulo.url" in mensaje
    assert "articulo.fecha_publicacion" in mensaje


def test_generar_deposito_estructura_basica() -> None:
    xml = generar_deposito(
        _revista(),
        _articulo(),
        marca_tiempo=datetime.datetime(2026, 7, 11, 12, 0, 0, tzinfo=datetime.UTC),
    )
    assert 'version="5.5.0"' in xml
    assert "<doi_batch_id>jatspub_20260711120000</doi_batch_id>" in xml
    assert "<full_title>Acta Colombiana de Psicologia</full_title>" in xml
    assert '<issn media_type="electronic">0123-9155</issn>' in xml
    assert "<given_name>Maria Fernanda</given_name>" in xml
    assert "<surname>Rojas Delgado</surname>" in xml
    assert '<ORCID authenticated="false">https://orcid.org/0000-0002-1825-0097</ORCID>' in xml
    assert "<doi>10.14718/acp.2026.29.1.5</doi>" in xml
    assert "<volume>29</volume>" in xml
    assert "<first_page>45</first_page>" in xml


@pytest.mark.slow
def test_deposito_valida_contra_esquema_oficial() -> None:
    xml = generar_deposito(_revista(), _articulo())
    resultado = validar_deposito(xml)
    assert resultado.valido, resultado.errores


@pytest.mark.slow
def test_validador_rechaza_deposito_roto() -> None:
    xml = generar_deposito(_revista(), _articulo())
    xml_roto = xml.replace("<surname>Rojas Delgado</surname>", "")
    resultado = validar_deposito(xml_roto)
    assert not resultado.valido
    assert resultado.errores
