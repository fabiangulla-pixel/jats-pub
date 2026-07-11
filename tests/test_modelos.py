import pytest
from pydantic import ValidationError

from jats_pub.modelos.articulo import Articulo, TipoArticulo
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.referencia import Referencia


def test_autor_con_orcid_valido() -> None:
    autor = Autor(nombre="Maria Fernanda", apellido="Rojas Delgado", orcid="0000-0002-1825-0097")
    assert autor.nombre_completo == "Maria Fernanda Rojas Delgado"
    assert autor.rol == RolContribuyente.AUTOR


def test_autor_con_orcid_invalido_falla() -> None:
    with pytest.raises(ValidationError, match="ORCID invalido"):
        Autor(nombre="Maria", apellido="Rojas", orcid="no-es-un-orcid")


def test_articulo_bilingue() -> None:
    articulo = Articulo(
        titulo="Bienestar psicologico y redes sociales",
        autores=[Autor(nombre="Maria", apellido="Rojas")],
        resumen_es="Resumen en espaniol.",
        resumen_en="Abstract in English.",
        referencias=[
            Referencia(
                autores="Ryff, C. D.", titulo="Happiness is everything", anio=1989, fuente="JPSP"
            )
        ],
    )
    assert articulo.es_bilingue
    assert articulo.tipo_articulo == TipoArticulo.INVESTIGACION
    assert len(articulo.referencias) == 1


def test_articulo_sin_resumen_en_no_es_bilingue() -> None:
    articulo = Articulo(
        titulo="Titulo",
        autores=[Autor(nombre="A", apellido="B")],
        resumen_es="Resumen.",
    )
    assert not articulo.es_bilingue
