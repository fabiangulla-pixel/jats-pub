"""Índice analítico del libro: modelo, filtro Lua, proyecto Quarto y DocBook."""

import subprocess
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from jats_pub.libros.cargar import cargar_libro
from jats_pub.libros.docbook import ids_de_piezas
from jats_pub.libros.indice import (
    apariciones,
    clave_orden,
    cuerpo_indice,
    entrada_docbook,
    entrada_latex,
    filtro_lua,
    terminos_sin_aparicion,
)
from jats_pub.libros.modelos import EntradaIndice, Libro
from jats_pub.libros.quarto_libro import armar_proyecto
from tests.conftest import requiere_quarto

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "libro_demo" / "libro.yaml"
CARPETA = MUESTRA.parent


@pytest.fixture(scope="module")
def libro() -> Libro:
    return cargar_libro(MUESTRA)


def _ficha(**cambios) -> dict:
    ficha = yaml.safe_load(MUESTRA.read_text(encoding="utf-8"))["libro"]
    ficha.update(cambios)
    return ficha


# -- Modelo y claves ----------------------------------------------------------------


def test_orden_en_espanol_sin_tildes_y_ene_despues_de_n() -> None:
    assert clave_orden("Ciénaga") == "cienaga"
    assert clave_orden("Ñandú") == "n~andu"
    assert sorted(["Ñandú", "Nube", "Oro"], key=clave_orden) == ["Nube", "Ñandú", "Oro"]


def test_entrada_latex_cita_los_especiales_de_makeindex() -> None:
    assert entrada_latex("Río Magdalena") == "rio magdalena@Río Magdalena"
    assert entrada_latex("A|B") == 'ab@A"|B'
    assert entrada_latex("50 %") == r"50@50 \%"


def test_entrada_docbook_escapa_xml() -> None:
    assert entrada_docbook("A & B") == "<indexterm><primary>A &amp; B</primary></indexterm>"


def test_sin_formas_se_busca_el_termino() -> None:
    assert EntradaIndice(termino="Subienda").formas_buscadas == ["Subienda"]
    assert EntradaIndice(termino="X", formas=[" a ", ""]).formas == ["a"]


def test_termino_repetido_no_valida() -> None:
    indice = [{"termino": "Río"}, {"termino": "río"}]
    with pytest.raises(ValidationError, match="repetido"):
        Libro(**_ficha(indice=indice))


def test_remision_a_un_termino_que_no_existe_no_valida() -> None:
    with pytest.raises(ValidationError, match="no es un término del índice"):
        Libro(**_ficha(indice=[{"termino": "A", "vease": ["B"]}]))


def test_pieza_indice_sin_terminos_no_valida() -> None:
    with pytest.raises(ValidationError, match="índice analítico está vacío"):
        Libro(**_ficha(indice=[]))


# -- Apariciones ----------------------------------------------------------------------


def test_apariciones_por_pieza(libro: Libro) -> None:
    halladas = apariciones(libro, CARPETA, ids_de_piezas(libro))
    assert [t for _, t in halladas["Río Magdalena"]] == ["Introducción", "El río que habla"]
    assert halladas["Gestión integrada del agua"]  # por la forma «IWRM» o «gestión integrada»
    assert halladas["Bienes comunes"] == []  # solo remite


def test_termino_que_no_aparece_se_avisa(libro: Libro) -> None:
    ficha = _ficha(indice=[*_ficha()["indice"], {"termino": "Páramo"}])
    con_extra = Libro(**ficha)
    assert terminos_sin_aparicion(con_extra, CARPETA, ids_de_piezas(con_extra)) == ["Páramo"]
    assert terminos_sin_aparicion(libro, CARPETA, ids_de_piezas(libro)) == []


def test_cuerpo_del_indice(libro: Libro) -> None:
    cuerpo = cuerpo_indice(libro, CARPETA, ids_de_piezas(libro))
    assert "\\printindex" in cuerpo
    assert "\\index{bienes comunes@Bienes comunes|see{Gestión integrada del agua}}" in cuerpo
    assert "[Introducción](introduccion.qmd)" in cuerpo
    assert 'unless-format="pdf"' in cuerpo


# -- Proyecto Quarto -------------------------------------------------------------------


def test_proyecto_quarto_con_indice(libro: Libro, tmp_path: Path) -> None:
    destino = armar_proyecto(libro, CARPETA, tmp_path / "p", para_pdf=True, pdfa=True)
    configuracion = yaml.safe_load((destino / "_quarto.yml").read_text(encoding="utf-8"))
    # El índice va antes que frances.lua, que deshace los div del glosario.
    assert configuracion["filters"] == ["indice.lua", "frances.lua"]
    assert configuracion["format"]["pdf"]["include-in-header"] == [
        "pdfa_header.tex",
        "indice_header.tex",
    ]
    assert "\\makeindex" in (destino / "indice_header.tex").read_text(encoding="utf-8")
    assert (destino / "indice.lua").exists()


def test_proyecto_sin_indice_no_cambia(libro: Libro, tmp_path: Path) -> None:
    piezas = [p for p in _ficha()["piezas"] if p["tipo"] != "indice"]
    sin = Libro(**_ficha(indice=[], piezas=piezas))
    destino = armar_proyecto(sin, CARPETA, tmp_path / "p", para_pdf=True)
    configuracion = yaml.safe_load((destino / "_quarto.yml").read_text(encoding="utf-8"))
    assert configuracion["filters"] == ["frances.lua"]
    assert "include-in-header" not in configuracion["format"]["pdf"]
    assert not (destino / "indice.lua").exists()


# -- Filtro Lua (con el Pandoc de Quarto) ----------------------------------------------

_TEXTO = """# La ciénaga

El «río Magdalena» baja a las Ciénagas. Véase [Magdalena](http://x) y @Cita.
Habla de [ella]{.indice termino="Pesca"} y del Magdalena.

::: {.frances}
**Ciénaga** – definición de glosario.
:::
"""


def _pandoc(libro: Libro, tmp_path: Path, formato: str) -> str:
    (tmp_path / "f.lua").write_text(filtro_lua(libro), encoding="utf-8")
    (tmp_path / "t.md").write_text(_TEXTO, encoding="utf-8")
    proceso = subprocess.run(
        ["quarto", "pandoc", "t.md", "-t", formato, "--lua-filter", "f.lua"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proceso.stdout


@requiere_quarto
def test_filtro_marca_en_latex(libro: Libro, tmp_path: Path) -> None:
    salida = _pandoc(libro, tmp_path, "latex")
    assert "Magdalena»\\index{rio magdalena@Río Magdalena}" in salida
    assert "Ciénagas.\\index{cienaga@Ciénaga}" in salida
    assert "ella\\index{pesca@Pesca}" in salida  # marca manual
    assert salida.count("\\index{rio magdalena@Río Magdalena}") == 2  # no el del enlace
    titulo = next(linea for linea in salida.splitlines() if "\\section" in linea)
    assert "\\index" not in titulo
    glosario = salida[salida.index("\\textbf{Ciénaga}") :]
    assert "\\index" not in glosario


@requiere_quarto
def test_filtro_marca_en_docbook_y_no_en_html(libro: Libro, tmp_path: Path) -> None:
    assert "<indexterm><primary>Ciénaga</primary></indexterm>" in _pandoc(
        libro, tmp_path, "docbook5"
    )
    html = _pandoc(libro, tmp_path, "html")
    assert "indexterm" not in html and "\\index" not in html


@requiere_quarto
def test_docbook_del_libro_lleva_indice(libro: Libro) -> None:
    from jats_pub.libros.docbook import generar_docbook, validar_docbook

    docbook = generar_docbook(libro, CARPETA)
    assert "<index " in docbook or "<index>" in docbook
    assert "<primary>Río Magdalena</primary>" in docbook
    assert validar_docbook(docbook).valido
