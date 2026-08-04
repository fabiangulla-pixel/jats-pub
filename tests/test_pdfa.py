from pathlib import Path

import pytest

from jats_pub.canonico.pdfa import _generar_xmpdata, generar_pdfa, validar_pdfa
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from tests.conftest import requiere_quarto


def _articulo() -> Articulo:
    return Articulo(
        titulo="Bienestar psicologico y uso de redes sociales",
        autores=[
            Autor(nombre="Maria Fernanda", apellido="Rojas Delgado"),
            Autor(nombre="Camilo Andres", apellido="Suarez Pena"),
        ],
        resumen_es="Resumen.",
        palabras_clave_es=["bienestar psicologico", "redes sociales"],
        doi="10.14718/acp.2026.29.1.5",
    )


def test_generar_xmpdata_escapa_caracteres_especiales_latex() -> None:
    articulo = Articulo(
        titulo="Titulo con & y % y $ raros",
        autores=[Autor(nombre="A", apellido="B")],
        resumen_es="R.",
    )
    xmpdata = _generar_xmpdata(articulo, "es-CO")
    assert r"\&" in xmpdata
    assert r"\%" in xmpdata
    assert r"\$" in xmpdata
    assert r"\Language{es-CO}" in xmpdata


def test_generar_xmpdata_junta_varios_autores_con_sep() -> None:
    xmpdata = _generar_xmpdata(_articulo(), "es-CO")
    assert r"Maria Fernanda Rojas Delgado\sep Camilo Andres Suarez Pena" in xmpdata
    assert r"\Doi{10.14718/acp.2026.29.1.5}" in xmpdata


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_generar_pdfa_produce_pdf_conforme(tmp_path: Path) -> None:
    destino = tmp_path / "articulo_pdfa.pdf"
    ruta = generar_pdfa(_articulo(), "## Introduccion\n\nTexto de prueba.\n", destino)

    assert ruta == destino
    assert destino.exists()
    assert destino.read_bytes().startswith(b"%PDF-")

    resultado = validar_pdfa(destino)
    assert resultado.valido, resultado.detalle
