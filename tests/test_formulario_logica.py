import datetime

import pytest

from jats_pub.gui.formulario_logica import (
    CampoRequerido,
    FechaInvalida,
    construir_articulo,
    construir_revista,
    parsear_fecha,
    parsear_lista_csv,
)
from jats_pub.modelos.articulo import TipoArticulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.referencia import Referencia


def test_parsear_fecha_vacia_es_none() -> None:
    assert parsear_fecha("") is None
    assert parsear_fecha("   ") is None


def test_parsear_fecha_valida() -> None:
    assert parsear_fecha("2026-03-10") == datetime.date(2026, 3, 10)


def test_parsear_fecha_invalida_lanza_error_claro() -> None:
    with pytest.raises(FechaInvalida, match="10/03/2026"):
        parsear_fecha("10/03/2026")


def test_parsear_lista_csv() -> None:
    assert parsear_lista_csv("a, b,  c ,") == ["a", "b", "c"]
    assert parsear_lista_csv("") == []
    assert parsear_lista_csv("   ") == []


def test_construir_revista_campos_minimos() -> None:
    revista = construir_revista({"nombre": "Revista X", "institucion_editora": "Universidad X"})
    assert revista.nombre == "Revista X"
    assert revista.licencia == "CC-BY-4.0"  # valor por defecto
    assert revista.idioma == "es"
    assert revista.issn_electronico is None


def test_construir_revista_campos_vacios_quedan_none_no_cadena_vacia() -> None:
    revista = construir_revista(
        {"nombre": "X", "institucion_editora": "Y", "issn_electronico": "   "}
    )
    assert revista.issn_electronico is None


def test_construir_revista_sin_nombre_falla_validacion() -> None:
    with pytest.raises(CampoRequerido):
        construir_revista({"nombre": "", "institucion_editora": "Y"})


def test_construir_articulo_campos_minimos() -> None:
    articulo = construir_articulo(
        {"titulo": "Un articulo", "resumen_es": "Resumen."},
        tipo_articulo=TipoArticulo.INVESTIGACION,
        autores=[Autor(nombre="Ana", apellido="Perez")],
        referencias=[],
    )
    assert articulo.titulo == "Un articulo"
    assert articulo.autores[0].apellido == "Perez"
    assert articulo.palabras_clave_es == []
    assert articulo.fecha_publicacion is None


def test_construir_articulo_con_fechas_y_palabras_clave() -> None:
    articulo = construir_articulo(
        {
            "titulo": "T",
            "resumen_es": "R",
            "palabras_clave_es": "uno, dos",
            "fecha_publicacion": "2026-07-01",
            "fecha_recepcion": "2026-03-10",
            "fecha_aceptacion": "2026-06-01",
        },
        tipo_articulo=TipoArticulo.REVISION,
        autores=[],
        referencias=[Referencia(autores="A", titulo="T", anio=2020, fuente="F")],
    )
    assert articulo.palabras_clave_es == ["uno", "dos"]
    assert articulo.fecha_publicacion == datetime.date(2026, 7, 1)
    assert articulo.fecha_recepcion == datetime.date(2026, 3, 10)
    assert articulo.fecha_aceptacion == datetime.date(2026, 6, 1)
    assert len(articulo.referencias) == 1


def test_construir_articulo_sin_titulo_falla_validacion() -> None:
    with pytest.raises(CampoRequerido):
        construir_articulo(
            {"titulo": "", "resumen_es": "R"},
            tipo_articulo=TipoArticulo.INVESTIGACION,
            autores=[],
            referencias=[],
        )


def test_construir_articulo_fecha_invalida_propaga_fecha_invalida() -> None:
    with pytest.raises(FechaInvalida):
        construir_articulo(
            {"titulo": "T", "resumen_es": "R", "fecha_publicacion": "no-es-fecha"},
            tipo_articulo=TipoArticulo.INVESTIGACION,
            autores=[],
            referencias=[],
        )
