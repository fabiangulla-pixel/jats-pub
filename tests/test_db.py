from pathlib import Path

from jats_pub.db import conectar, guardar_articulo, guardar_revista, obtener_articulo
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista


def _revista_demo() -> Revista:
    return Revista(
        nombre="Acta Colombiana de Psicologia",
        issn_electronico="0123-9155",
        institucion_editora="Universidad Catolica de Colombia",
        editor_jefe="Jane Doe",
        email="acta.psicologia@ucatolica.edu.co",
    )


def _articulo_demo() -> Articulo:
    return Articulo(
        titulo="Bienestar psicologico y uso de redes sociales",
        autores=[
            Autor(nombre="Maria Fernanda", apellido="Rojas Delgado", orcid="0000-0002-1825-0097"),
            Autor(nombre="Camilo Andres", apellido="Suarez Pena"),
        ],
        resumen_es="Resumen en espaniol.",
        resumen_en="Abstract in English.",
        palabras_clave_es=["bienestar psicologico", "redes sociales"],
        palabras_clave_en=["psychological well-being", "social media"],
        referencias=[
            Referencia(
                autores="Ryff, C. D.", titulo="Happiness is everything", anio=1989, fuente="JPSP"
            ),
        ],
    )


def test_guardar_y_recuperar_articulo_completo(tmp_path: Path) -> None:
    conexion = conectar(tmp_path / "revista.sqlite")
    revista_id = guardar_revista(conexion, _revista_demo())
    articulo_id = guardar_articulo(conexion, revista_id, _articulo_demo())

    recuperado = obtener_articulo(conexion, articulo_id)

    assert recuperado.titulo == "Bienestar psicologico y uso de redes sociales"
    assert len(recuperado.autores) == 2
    assert recuperado.autores[0].orcid == "0000-0002-1825-0097"
    assert recuperado.palabras_clave_es == ["bienestar psicologico", "redes sociales"]
    assert recuperado.palabras_clave_en == ["psychological well-being", "social media"]
    assert len(recuperado.referencias) == 1
    assert recuperado.referencias[0].anio == 1989


def test_autor_se_reutiliza_entre_articulos_de_la_misma_revista(tmp_path: Path) -> None:
    conexion = conectar(tmp_path / "revista.sqlite")
    revista_id = guardar_revista(conexion, _revista_demo())

    autor_compartido = Autor(
        nombre="Maria Fernanda", apellido="Rojas Delgado", orcid="0000-0002-1825-0097"
    )
    art1 = Articulo(
        titulo="Articulo uno",
        autores=[autor_compartido],
        resumen_es="Resumen uno.",
    )
    art2 = Articulo(
        titulo="Articulo dos",
        autores=[autor_compartido],
        resumen_es="Resumen dos.",
    )
    guardar_articulo(conexion, revista_id, art1)
    guardar_articulo(conexion, revista_id, art2)

    total_autores = conexion.execute("SELECT COUNT(*) FROM autores").fetchone()[0]
    assert total_autores == 1
