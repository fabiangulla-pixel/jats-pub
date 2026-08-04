from pathlib import Path

import pytest

from jats_pub.normalizador_word.convertir import ConversionFallida, docx_a_markdown
from tests.conftest import requiere_quarto

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "articulo_demo_acta_psicologia.docx"


@pytest.mark.integration
@requiere_quarto
def test_docx_a_markdown_convierte_articulo_de_muestra() -> None:
    markdown = docx_a_markdown(MUESTRA)

    assert "Bienestar psicologico" in markdown
    assert "Resumen" in markdown
    assert "Abstract" in markdown
    assert "Ryff" in markdown
    assert "Referencias" in markdown


def test_docx_a_markdown_falla_si_no_existe_el_archivo(tmp_path: Path) -> None:
    inexistente = tmp_path / "no_existe.docx"
    with pytest.raises(ConversionFallida, match="No existe"):
        docx_a_markdown(inexistente)


def test_docx_a_markdown_falla_si_no_es_docx(tmp_path: Path) -> None:
    no_docx = tmp_path / "archivo.txt"
    no_docx.write_text("hola", encoding="utf-8")
    with pytest.raises(ConversionFallida, match="Se esperaba"):
        docx_a_markdown(no_docx)
