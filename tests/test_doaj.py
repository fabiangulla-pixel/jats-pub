import datetime

from jats_pub.indexadores.doaj import generar_articulo_doaj, validar_articulo_doaj
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.revista import Revista


def _revista() -> Revista:
    return Revista(
        nombre="Acta Colombiana de Psicologia",
        issn_electronico="0123-9155",
        institucion_editora="Universidad Catolica de Colombia",
    )


def _articulo() -> Articulo:
    return Articulo(
        titulo="Bienestar psicologico y uso de redes sociales",
        autores=[
            Autor(
                nombre="Maria Fernanda",
                apellido="Rojas Delgado",
                orcid="0000-0002-1825-0097",
                afiliacion="Universidad Catolica de Colombia",
            ),
        ],
        resumen_es="Resumen.",
        palabras_clave_es=["bienestar", "redes sociales"],
        doi="10.14718/acp.2026.29.1.5",
        url="https://actacolombianapsicologia.ucatolica.edu.co/article/view/demo",
        fecha_publicacion=datetime.date(2026, 7, 1),
        volumen="29",
        numero="1",
    )


def test_generar_articulo_doaj_estructura() -> None:
    payload = generar_articulo_doaj(_revista(), _articulo())
    bibjson = payload["bibjson"]

    assert bibjson["title"].startswith("Bienestar")
    assert bibjson["author"][0]["name"] == "Maria Fernanda Rojas Delgado"
    assert bibjson["author"][0]["orcid_id"] == "https://orcid.org/0000-0002-1825-0097"
    assert {"type": "eissn", "id": "0123-9155"} in bibjson["identifier"]
    assert {"type": "doi", "id": "10.14718/acp.2026.29.1.5"} in bibjson["identifier"]
    assert bibjson["journal"]["volume"] == "29"
    assert bibjson["year"] == "2026"
    assert bibjson["link"][0]["type"] == "fulltext"


def test_articulo_completo_valida_sin_errores_ni_advertencias() -> None:
    payload = generar_articulo_doaj(_revista(), _articulo())
    resultado = validar_articulo_doaj(payload)
    assert resultado.valido, resultado.errores
    assert resultado.advertencias == []


def test_validador_detecta_errores_criticos() -> None:
    resultado = validar_articulo_doaj({"bibjson": {"author": [{"affiliation": "X"}]}})
    assert not resultado.valido
    assert any("title" in e for e in resultado.errores)
    assert any("name" in e for e in resultado.errores)
    assert any("ISSN" in e for e in resultado.errores)


def test_validador_separa_advertencias_de_errores() -> None:
    revista = _revista()
    articulo = _articulo()
    articulo_pobre = articulo.model_copy(
        update={"doi": None, "url": None, "palabras_clave_es": [], "fecha_publicacion": None}
    )
    payload = generar_articulo_doaj(revista, articulo_pobre)
    resultado = validar_articulo_doaj(payload)

    # Sigue siendo valido (entra a DOAJ) pero con advertencias de calidad.
    assert resultado.valido
    assert any("DOI" in a for a in resultado.advertencias)
    assert any("texto completo" in a for a in resultado.advertencias)
    assert any("keywords" in a for a in resultado.advertencias)
