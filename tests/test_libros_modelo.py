"""Ficha del libro y de sus piezas, ISBN y carga desde YAML (sin Quarto)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from jats_pub.canonico.bibliografia import claves_bibtex
from jats_pub.identificadores import IdentificadorInvalido, normalizar_isbn
from jats_pub.libros.cargar import (
    LibroInvalido,
    ajustar_encabezados,
    cargar_libro,
    guardar_libro,
    leer_pieza,
)
from jats_pub.libros.crossref_libro import claves_citadas
from jats_pub.libros.modelos import Libro, Pieza, TipoLibro, TipoPieza
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.referencia import Referencia

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "libro_demo" / "libro.yaml"


def _libro(**cambios) -> Libro:
    datos = {
        "titulo": "Libro",
        "autores": [Autor(nombre="Ana", apellido="Ruiz")],
        "editorial": "Editorial",
        "piezas": [Pieza(titulo="Uno", archivo="uno.md")],
    }
    datos.update(cambios)
    return Libro(**datos)


# -- ISBN -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("978-0-306-40615-7", "9780306406157"),
        ("ISBN 978 0 306 40615 7", "9780306406157"),
        ("0-306-40615-2", "9780306406157"),  # ISBN-10 -> ISBN-13
        ("080442957X", "9780804429573"),
        ("isbn-13: 979-10-90636-07-1", "9791090636071"),
    ],
)
def test_normalizar_isbn(entrada: str, esperado: str) -> None:
    assert normalizar_isbn(entrada) == esperado


@pytest.mark.parametrize(
    "entrada", ["978-0-306-40615-8", "0-306-40615-3", "123", "977-0-306-40615-7"]
)
def test_normalizar_isbn_rechaza_invalidos(entrada: str) -> None:
    with pytest.raises(IdentificadorInvalido):
        normalizar_isbn(entrada)


# -- Modelo ---------------------------------------------------------------------


def test_isbn_por_formato_y_pdf_hereda_el_del_impreso() -> None:
    libro = _libro(isbn_impreso="978-958-5123-01-4", isbn_epub="9789585123021")
    assert libro.isbn_impreso == "9789585123014"
    assert libro.isbn_del_pdf == "9789585123014"


def test_isbn_pdf_igual_al_impreso_equivale_a_no_tenerlo() -> None:
    libro = _libro(isbn_impreso="9789585123014", isbn_pdf="9789585123014")
    assert libro.isbn_pdf is None


def test_el_epub_no_puede_compartir_isbn() -> None:
    with pytest.raises(ValidationError, match="EPUB necesita su propio ISBN"):
        _libro(isbn_impreso="9789585123014", isbn_epub="9789585123014")


def test_isbn_con_digito_erroneo_no_valida() -> None:
    with pytest.raises(ValidationError, match="digito de control"):
        _libro(isbn_impreso="978-958-5123-01-5")


def test_thema_y_bisac_se_normalizan_y_validan() -> None:
    libro = _libro(thema=[" rnc ", "1klscc"], bisac=["soc026000"])
    assert libro.thema == ["RNC", "1KLSCC"]
    assert libro.bisac == ["SOC026000"]
    with pytest.raises(ValidationError, match="BISAC"):
        _libro(bisac=["SOC26"])


def test_licencia_desconocida_no_valida() -> None:
    with pytest.raises(ValidationError, match="Licencia desconocida"):
        _libro(licencia="mia")


def test_pieza_con_contenido_necesita_archivo_y_capitulo_titulo() -> None:
    with pytest.raises(ValidationError, match="necesita un archivo"):
        Pieza(tipo="prologo")
    with pytest.raises(ValidationError, match="necesita título"):
        Pieza(tipo="capitulo", archivo="c.md")
    assert Pieza(tipo="siglas").titulo_visible == "Lista de siglas"


def test_pieza_traducida_necesita_idioma_original() -> None:
    with pytest.raises(ValidationError, match="idioma_original"):
        Pieza(titulo="Uno", archivo="u.md", titulo_original="One")


def test_glosario_con_remision_a_entrada_inexistente() -> None:
    with pytest.raises(ValidationError, match="remite"):
        _libro(glosario=[{"termino": "A", "definicion": "a", "vease": ["B"]}])


def test_pieza_de_siglas_sin_siglas_no_valida() -> None:
    with pytest.raises(ValidationError, match="lista de siglas"):
        _libro(piezas=[Pieza(titulo="Uno", archivo="u.md"), Pieza(tipo="siglas")])


def test_libro_solo_con_editores_es_obra_colectiva() -> None:
    libro = _libro(autores=[Autor(nombre="E", apellido="D", rol=RolContribuyente.EDITOR)])
    assert libro.tipo_efectivo == TipoLibro.OBRA_COLECTIVA


def test_partes_agrupa_piezas_consecutivas() -> None:
    piezas = [
        Pieza(tipo="introduccion", archivo="i.md"),
        Pieza(titulo="A", archivo="a.md", parte="I"),
        Pieza(titulo="B", archivo="b.md", parte="I"),
        Pieza(titulo="C", archivo="c.md", parte="II"),
    ]
    grupos = _libro(piezas=piezas).partes()
    assert [(nombre, len(ps)) for nombre, ps in grupos] == [(None, 1), ("I", 2), ("II", 1)]


def test_pieza_traducida_acredita_al_traductor_del_libro() -> None:
    traductora = Autor(nombre="T", apellido="R", rol=RolContribuyente.TRADUCTOR)
    libro = _libro(autores=[Autor(nombre="A", apellido="B"), traductora])
    original = Pieza(titulo="X", archivo="x.md")
    traducida = Pieza(titulo="Y", archivo="y.md", idioma_original="en")
    assert traductora not in libro.autores_de(original)
    assert traductora in libro.autores_de(traducida)


# -- Carga y texto de las piezas -------------------------------------------------


def test_cargar_libro_de_muestra() -> None:
    libro = cargar_libro(MUESTRA)
    assert libro.titulo == "Memorias del agua"
    assert [p.tipo for p in libro.piezas][-5:] == [
        TipoPieza.SIGLAS,
        TipoPieza.GLOSARIO,
        TipoPieza.BIBLIOGRAFIA,
        TipoPieza.INDICE,
        TipoPieza.COLOFON,
    ]


def test_cargar_libro_avisa_archivos_faltantes(tmp_path: Path) -> None:
    (tmp_path / "libro.yaml").write_text(
        "libro:\n  titulo: L\n  editorial: E\n  autores: [{nombre: A, apellido: B}]\n"
        "  piezas: [{titulo: Uno, archivo: falta.md}]\n",
        encoding="utf-8",
    )
    with pytest.raises(LibroInvalido, match="falta.md"):
        cargar_libro(tmp_path / "libro.yaml")


def test_cargar_libro_sin_clave_libro(tmp_path: Path) -> None:
    (tmp_path / "x.yaml").write_text("revista: {}\n", encoding="utf-8")
    with pytest.raises(LibroInvalido, match="'libro'"):
        cargar_libro(tmp_path / "x.yaml")


def test_guardar_y_cargar_libro_no_pierde_datos(tmp_path: Path) -> None:
    libro = cargar_libro(MUESTRA)
    copia = MUESTRA.parent / "_copia_prueba.yaml"
    try:
        guardar_libro(libro, copia)
        assert cargar_libro(copia) == libro
    finally:
        copia.unlink(missing_ok=True)


def test_ajustar_encabezados_lleva_el_mas_alto_a_nivel_2_sin_tocar_codigo() -> None:
    texto = "# A\n\ntexto\n\n## B\n\n```python\n# comentario\n```\n"
    resultado = ajustar_encabezados(texto)
    assert resultado.startswith("## A")
    assert "### B" in resultado
    assert "# comentario" in resultado and "## comentario" not in resultado


def test_leer_pieza_quita_el_titulo_inicial(tmp_path: Path) -> None:
    (tmp_path / "p.md").write_text("# Introducción\n\nHola.\n\n# Sección\n", encoding="utf-8")
    texto = leer_pieza(Pieza(tipo="introduccion", archivo="p.md"), tmp_path)
    assert "Introducción" not in texto
    assert "## Sección" in texto


def test_claves_citadas_ignora_correos_y_claves_desconocidas() -> None:
    texto = "Según [@Ostrom1990; @FalsBorda1979, p. 3]. Escribir a ana@example.org. @Nadie2000"
    assert claves_citadas(texto, ["FalsBorda1979", "Ostrom1990"]) == ["Ostrom1990", "FalsBorda1979"]


def test_clave_bibtex_de_apellido_compuesto_y_con_tilde() -> None:
    referencias = [
        Referencia(autores="Fals Borda, Orlando", titulo="T", anio=1979, fuente="F"),
        Referencia(autores="Peña, Ana", titulo="T", anio=2001, fuente="F"),
        Referencia(autores="Ryff C. D.", titulo="T", anio=1989, fuente="F"),
    ]
    assert claves_bibtex(referencias) == ["FalsBorda1979", "Pena2001", "Ryff1989"]
