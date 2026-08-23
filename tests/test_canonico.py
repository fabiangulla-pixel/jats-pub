import datetime
from pathlib import Path

import pytest
from lxml import etree

from jats_pub.canonico.bibliografia import referencias_a_bibtex
from jats_pub.canonico.enriquecer import enriquecer_jats
from jats_pub.canonico.generar_qmd import construir_qmd
from jats_pub.canonico.render import renderizar_a_archivo, renderizar_jats
from jats_pub.canonico.validar import validar_contra_jats_archiving
from jats_pub.entorno import localizar_xsd_jats_archiving
from jats_pub.modelos.articulo import Articulo, TipoArticulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista
from tests.conftest import requiere_quarto

JATS_BASE = """<?xml version="1.0" encoding="utf-8"?>
<article article-type="other">
<front>
<article-meta>
<contrib-group>
<contrib contrib-type="author">
<name><surname>Delgado</surname><given-names>Maria</given-names></name>
</contrib>
</contrib-group>
<abstract><p>Resumen.</p></abstract>
</article-meta>
</front>
</article>
"""


def _articulo_demo() -> Articulo:
    return Articulo(
        titulo="Bienestar psicologico y uso de redes sociales en estudiantes universitarios",
        tipo_articulo=TipoArticulo.INVESTIGACION,
        autores=[
            Autor(nombre="Maria Fernanda", apellido="Rojas Delgado", orcid="0000-0002-1825-0097"),
            Autor(nombre="Camilo Andres", apellido="Suarez Pena"),
        ],
        resumen_es="Resumen en espaniol de prueba.",
        resumen_en="English abstract for testing.",
        palabras_clave_es=["bienestar psicologico", "redes sociales"],
        doi="10.14718/acp.2026.29.1.5",
        referencias=[
            Referencia(
                autores="Ryff, C. D.", titulo="Happiness is everything", anio=1989, fuente="JPSP"
            ),
        ],
    )


def _revista_demo() -> Revista:
    return Revista(
        nombre="Acta Colombiana de Psicologia",
        issn_electronico="0123-9155",
        institucion_editora="Universidad Catolica de Colombia",
        licencia="CC-BY-4.0",
    )


def test_referencias_a_bibtex_genera_entrada_valida() -> None:
    bib = referencias_a_bibtex(_articulo_demo().referencias)
    assert "@article{Ryff1989" in bib
    assert "title = {Happiness is everything}" in bib


def test_enriquecer_jats_agrega_history_con_fechas_recepcion_y_aceptacion() -> None:
    articulo = _articulo_demo()
    articulo.fecha_recepcion = datetime.date(2026, 3, 10)
    articulo.fecha_aceptacion = datetime.date(2026, 6, 1)

    jats_final = enriquecer_jats(JATS_BASE, articulo, _revista_demo())

    raiz = etree.fromstring(jats_final.encode("utf-8"))
    historia = raiz.find(".//history")
    assert historia is not None

    recibido = historia.find("date[@date-type='received']")
    assert recibido is not None
    assert recibido.findtext("day") == "10"
    assert recibido.findtext("month") == "03"
    assert recibido.findtext("year") == "2026"

    aceptado = historia.find("date[@date-type='accepted']")
    assert aceptado is not None
    assert aceptado.findtext("year") == "2026"
    assert aceptado.findtext("month") == "06"

    # history debe quedar antes que permissions/abstract, segun el modelo JATS.
    article_meta = raiz.find(".//article-meta")
    orden = [child.tag for child in article_meta]
    assert orden.index("history") < orden.index("permissions")
    assert orden.index("history") < orden.index("abstract")


def test_enriquecer_jats_sin_fechas_no_agrega_history() -> None:
    jats_final = enriquecer_jats(JATS_BASE, _articulo_demo(), _revista_demo())
    raiz = etree.fromstring(jats_final.encode("utf-8"))
    assert raiz.find(".//history") is None


def test_construir_qmd_incluye_metadatos_clave() -> None:
    qmd = construir_qmd(_articulo_demo(), "## Introduccion\n\nTexto de prueba.\n")
    assert "Maria Fernanda Rojas Delgado" in qmd
    assert "0000-0002-1825-0097" in qmd
    assert "format: jats_archiving" in qmd
    assert "Texto de prueba." in qmd


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_pipeline_completo_produce_jats_enriquecido(tmp_path: Path) -> None:
    articulo = _articulo_demo()
    ruta_bib = tmp_path / "referencias.bib"
    ruta_bib.write_text(referencias_a_bibtex(articulo.referencias), encoding="utf-8")

    qmd = construir_qmd(articulo, "## Introduccion\n\nTexto de prueba.\n", ruta_bib=ruta_bib.name)
    jats_borrador = renderizar_jats(qmd, ruta_bib=ruta_bib)
    jats_final = enriquecer_jats(jats_borrador, articulo, _revista_demo())

    # Autor con ORCID: nombre/apellido corregidos (Quarto por si solo parte
    # mal los apellidos compuestos en espaniol).
    assert "<surname>Rojas Delgado</surname>" in jats_final
    assert "<given-names>Maria Fernanda</given-names>" in jats_final
    assert "0000-0002-1825-0097" in jats_final

    # article-type fijado desde nuestro modelo, no el "other" generico de Quarto.
    assert 'article-type="research-article"' in jats_final

    # Licencia agregada (Quarto no la genera por si solo).
    assert "<license" in jats_final
    assert "creativecommons.org/licenses/by/4.0" in jats_final

    # Resumen en ingles como trans-abstract.
    assert '<trans-abstract xml:lang="en">' in jats_final
    assert "English abstract for testing." in jats_final

    # journal-meta (ISSN) y article-id DOI: Quarto no los genera solo (no
    # recibe datos de la revista), se inyectan en el enriquecimiento.
    assert '<issn pub-type="epub">0123-9155</issn>' in jats_final
    assert '<article-id pub-id-type="doi">10.14718/acp.2026.29.1.5</article-id>' in jats_final

    # El JATS final debe validar contra el XSD real de NISO JATS Archiving 1.2,
    # no solo estar bien formado.
    resultado = validar_contra_jats_archiving(jats_final, localizar_xsd_jats_archiving())
    assert resultado.valido, resultado.errores


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_renderizar_a_pdf_produce_archivo_valido(tmp_path: Path) -> None:
    articulo = _articulo_demo()
    qmd = construir_qmd(articulo, "## Introduccion\n\nTexto de prueba.\n", formato="pdf")
    destino = tmp_path / "salidas" / "articulo.pdf"

    ruta = renderizar_a_archivo(qmd, "pdf", destino)

    assert ruta == destino
    assert destino.exists()
    assert destino.read_bytes().startswith(b"%PDF-")
    assert destino.stat().st_size > 1000


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_renderizar_a_html_produce_archivo_valido(tmp_path: Path) -> None:
    articulo = _articulo_demo()
    qmd = construir_qmd(articulo, "## Introduccion\n\nTexto de prueba.\n", formato="html")
    destino = tmp_path / "salidas" / "articulo.html"

    ruta = renderizar_a_archivo(qmd, "html", destino)

    assert ruta == destino
    contenido = destino.read_text(encoding="utf-8")
    assert articulo.titulo in contenido
    assert "Texto de prueba." in contenido
