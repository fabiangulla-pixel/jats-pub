from jats_pub.normalizador_word.secciones import extraer_cuerpo

MARKDOWN_DEMO = """# Titulo del articulo

Autores y afiliaciones aqui.

## Resumen

Texto del resumen.

## Abstract

Abstract text.

## Introduccion

Parrafo introductorio.

## Metodo

Descripcion del metodo.

## Referencias

Ryff, C. D. (1989). Happiness is everything.
"""


def test_extraer_cuerpo_empieza_en_introduccion() -> None:
    cuerpo = extraer_cuerpo(MARKDOWN_DEMO)
    assert cuerpo.startswith("## Introduccion")
    assert "Parrafo introductorio." in cuerpo
    assert "## Metodo" in cuerpo


def test_extraer_cuerpo_quita_resumen_abstract_y_referencias() -> None:
    cuerpo = extraer_cuerpo(MARKDOWN_DEMO)
    assert "Texto del resumen." not in cuerpo
    assert "Abstract text." not in cuerpo
    assert "Happiness is everything." not in cuerpo


def test_extraer_cuerpo_reconoce_encabezados_con_acentos() -> None:
    markdown = "## Introducción\n\nTexto con acento.\n\n## Método\n\nMas texto.\n"
    cuerpo = extraer_cuerpo(markdown)
    assert cuerpo.startswith("## Introducción")
    assert "Texto con acento." in cuerpo


def test_extraer_cuerpo_sin_introduccion_conserva_todo_menos_excluidas() -> None:
    markdown = "## Desarrollo\n\nContenido.\n\n## Referencias\n\nUna ref.\n"
    cuerpo = extraer_cuerpo(markdown)
    assert "Contenido." in cuerpo
    assert "Una ref." not in cuerpo


def test_extraer_cuerpo_sin_encabezados_devuelve_todo() -> None:
    markdown = "Solo un parrafo sin encabezados."
    assert extraer_cuerpo(markdown) == markdown
