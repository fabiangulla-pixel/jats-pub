"""Salidas del libro: DocBook, Crossref, Thoth, proyecto Quarto y CLI."""

import json
from pathlib import Path

import pytest
import yaml
from lxml import etree
from typer.testing import CliRunner

from jats_pub.cli import app
from jats_pub.indexadores.crossref import DepositoIncompleto, validar_deposito
from jats_pub.libros.cargar import cargar_libro
from jats_pub.libros.crossref_libro import generar_deposito_libro
from jats_pub.libros.docbook import NS_DB, generar_docbook, validar_docbook
from jats_pub.libros.quarto_libro import armar_proyecto, creditos_latex, pagina_legal
from jats_pub.libros.thoth import generar_thoth, revisar_thoth
from tests.conftest import requiere_quarto

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "libro_demo" / "libro.yaml"
CARPETA = MUESTRA.parent
NS = {"db": NS_DB}
NS_CR = {"cr": "http://www.crossref.org/schema/5.5.0"}


@pytest.fixture(scope="module")
def libro():
    return cargar_libro(MUESTRA)


@pytest.fixture(scope="module")
def docbook(libro) -> str:
    if not _hay_pandoc():
        pytest.skip("Pandoc (viene con Quarto) no está disponible")
    return generar_docbook(libro, CARPETA)


def _hay_pandoc() -> bool:
    from tests.conftest import HAY_QUARTO

    return HAY_QUARTO


# -- DocBook --------------------------------------------------------------------


@requiere_quarto
def test_docbook_valida_contra_el_rng_oficial(docbook: str) -> None:
    resultado = validar_docbook(docbook)
    assert resultado.valido, resultado.errores


@requiere_quarto
def test_docbook_lleva_la_ficha_completa(docbook: str) -> None:
    raiz = etree.fromstring(docbook.encode())
    info = raiz.find("db:info", NS)
    isbn = {e.get("role"): e.text for e in info.findall("db:biblioid[@class='isbn']", NS)}
    assert isbn == {"impreso": "9789585123014", "epub": "9789585123021"}
    assert [e.text for e in info.findall("db:subjectset[@scheme='thema']//db:subjectterm", NS)] == [
        "RNC",
        "JBFZ",
        "1KLSCC",
    ]
    assert info.find("db:authorgroup/db:othercredit[@class='translator']", NS) is not None


@requiere_quarto
def test_docbook_estructura_partes_glosario_y_citas(docbook: str) -> None:
    raiz = etree.fromstring(docbook.encode())
    partes = raiz.findall("db:part", NS)
    assert [p.find("db:info/db:title", NS).text for p in partes] == ["El río grande", "Voces"]
    assert len(partes[0].findall("db:chapter", NS)) == 2
    assert raiz.find(".//db:glossseealso[@otherterm='glos-subienda']", NS) is not None
    extranjera = raiz.find(".//db:glossary[@role='siglas']//db:foreignphrase", NS)
    assert extranjera.text == "Integrated Water Resources Management"
    enlaces = {e.get("linkend") for e in raiz.iter(f"{{{NS_DB}}}link") if e.get("linkend")}
    assert {"ref-FalsBorda1979", "ref-Ostrom1990", "ref-Escobar2010"} <= enlaces
    traducido = raiz.xpath(".//db:chapter[@xml:id='capitulo-el-rio-que-habla']", namespaces=NS)[0]
    original = traducido.find("db:info/db:bibliomisc[@role='titulo-original']", NS)
    assert original.text == "The talking river"


@requiere_quarto
def test_validar_docbook_detecta_enlace_roto_y_falta_de_titulo(docbook: str) -> None:
    roto = docbook.replace('linkend="ref-Ostrom1990"', 'linkend="ref-Nadie"')
    errores = validar_docbook(roto).errores
    assert any("ref-Nadie" in e for e in errores)
    sin_titulo = docbook.replace("<title>La pesca en la ciénaga</title>", "", 1)
    assert not validar_docbook(sin_titulo).valido


def test_validar_docbook_xml_mal_formado() -> None:
    resultado = validar_docbook("<book>")
    assert not resultado.valido
    assert "mal formado" in resultado.errores[0]


# -- Crossref -------------------------------------------------------------------


def test_deposito_crossref_del_libro_valida(libro) -> None:
    deposito = generar_deposito_libro(libro, CARPETA)
    assert validar_deposito(deposito).valido
    raiz = etree.fromstring(deposito.encode())
    assert raiz.find(".//cr:book", NS_CR).get("book_type") == "monograph"
    isbns = [
        (e.get("media_type"), e.text) for e in raiz.iterfind(".//cr:book_metadata/cr:isbn", NS_CR)
    ]
    assert isbns == [("print", "9789585123014"), ("electronic", "9789585123021")]
    items = raiz.findall(".//cr:content_item", NS_CR)
    assert len(items) == 4  # introduccion + 3 capitulos con DOI (el prologo no tiene)
    numeros = [i.findtext("cr:component_number", namespaces=NS_CR) for i in items]
    assert numeros == [None, "1", "2", "3"]


def test_cada_capitulo_cita_solo_lo_que_cita_su_texto(libro) -> None:
    raiz = etree.fromstring(generar_deposito_libro(libro, CARPETA).encode())
    items = raiz.findall(".//cr:content_item", NS_CR)
    claves = [[c.get("key") for c in i.iterfind(".//cr:citation", NS_CR)] for i in items]
    assert claves == [[], ["ref-Ostrom1990"], ["ref-Escobar2010"], []]


def test_capitulo_traducido_lleva_titulo_original(libro) -> None:
    raiz = etree.fromstring(generar_deposito_libro(libro, CARPETA).encode())
    original = raiz.find(".//cr:content_item//cr:original_language_title", NS_CR)
    assert original.text == "The talking river"
    assert original.get("language") == "en"


def test_deposito_del_libro_sin_doi_avisa_lo_que_falta(libro) -> None:
    sin_doi = libro.model_copy(update={"doi": None, "depositante_email": None})
    with pytest.raises(DepositoIncompleto, match="libro.doi.*depositante_email"):
        generar_deposito_libro(sin_doi, CARPETA)


# -- Thoth ----------------------------------------------------------------------


def test_thoth_obra_publicaciones_y_materias(libro) -> None:
    datos = generar_thoth(libro, CARPETA)
    assert datos["work"]["workType"] == "MONOGRAPH"
    assert datos["work"]["workStatus"] == "FORTHCOMING"
    assert datos["work"]["tableCount"] == 1
    assert [(p["publicationType"], p["isbn"]) for p in datos["publications"]] == [
        ("PAPERBACK", "9789585123014"),
        ("PDF", "9789585123014"),
        ("EPUB", "9789585123021"),
    ]
    tipos = [s["subjectType"] for s in datos["subjects"]]
    assert tipos.count("THEMA") == 3 and tipos.count("BISAC") == 2
    assert datos["fundings"][0]["fundrefDoi"] == "https://doi.org/10.13039/100022965"
    json.dumps(datos)  # serializable


def test_thoth_capitulo_traducido(libro) -> None:
    capitulos = generar_thoth(libro, CARPETA)["relations"]
    traducido = capitulos[-1]["relatedWork"]
    assert traducido["workType"] == "BOOK_CHAPTER"
    assert {i["languageRelation"] for i in traducido["languages"]} == {
        "TRANSLATED_INTO",
        "TRANSLATED_FROM",
    }
    assert ("TRANSLATOR", "Restrepo Ortiz") in [
        (c["contributionType"], c["lastName"]) for c in traducido["contributions"]
    ]


def test_revisar_thoth_frena_sin_isbn_y_avisa_resumen_largo(libro) -> None:
    sin_isbn = libro.model_copy(
        update={"isbn_impreso": None, "isbn_epub": None, "resumen": "x" * 400}
    )
    revision = revisar_thoth(sin_isbn)
    assert not revision.apto
    assert any("ISBN" in e for e in revision.errores)
    assert any("400 caracteres" in a for a in revision.avisos)


# -- Proyecto Quarto ------------------------------------------------------------


def test_pagina_legal_rotula_isbn_por_formato(libro) -> None:
    texto = pagina_legal(libro)
    assert "ISBN impreso y PDF: 9789585123014" in texto
    assert "ISBN EPUB: 9789585123021" in texto
    propio = libro.model_copy(update={"isbn_pdf": "9789585123038"})
    texto = pagina_legal(propio)
    assert "ISBN impreso: 9789585123014" in texto and "ISBN PDF: 9789585123038" in texto


def test_creditos_latex_escapa_y_enlaza(libro) -> None:
    raro = libro.model_copy(update={"titulo": "50% & más_uno"})
    latex = creditos_latex(raro)
    assert r"\textbf{50\% \& más\_uno}" in latex
    assert r"\url{https://doi.org/10.5555/memorias-del-agua}" in latex


def test_armar_proyecto_partes_y_primera_pieza_en_pdf(libro, tmp_path: Path) -> None:
    html = armar_proyecto(libro, CARPETA, tmp_path / "html")
    config = yaml.safe_load((html / "_quarto.yml").read_text(encoding="utf-8"))
    capitulos = config["book"]["chapters"]
    assert capitulos[0] == "index.qmd"
    assert {
        "part": "El río grande",
        "chapters": [
            "capitulo-la-pesca-en-la-cienaga.qmd",
            "capitulo-conflictos-por-el-agua-en-la-sabana.qmd",
        ],
    } in capitulos
    assert config["book"]["date-format"] == "YYYY"

    pdf = armar_proyecto(libro, CARPETA, tmp_path / "pdf", para_pdf=True)
    config_pdf = yaml.safe_load((pdf / "_quarto.yml").read_text(encoding="utf-8"))
    assert config_pdf["book"]["chapters"][0] == "index.qmd"
    assert "Dedicatoria" in (pdf / "index.qmd").read_text(encoding="utf-8")
    assert config_pdf["format"]["pdf"]["include-before-body"] == "creditos.tex"


# -- Integración ----------------------------------------------------------------

runner = CliRunner()


@requiere_quarto
def test_cli_libro_genera_y_valida_metadatos(tmp_path: Path) -> None:
    resultado = runner.invoke(
        app, ["libro", str(MUESTRA), "-s", str(tmp_path), "-f", "docbook,crossref,thoth"]
    )
    assert resultado.exit_code == 0, resultado.output
    assert "[docbook] VÁLIDO" in resultado.output
    assert "[crossref] VÁLIDO" in resultado.output
    assert (tmp_path / "libro_thoth.json").exists()


def test_cli_libro_con_formato_desconocido(tmp_path: Path) -> None:
    resultado = runner.invoke(app, ["libro", str(MUESTRA), "-s", str(tmp_path), "-f", "jats"])
    assert resultado.exit_code == 2
    assert "no válidos" in resultado.output


@requiere_quarto
def test_libro_se_compone_en_pdf_html_y_epub(tmp_path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    resultado = runner.invoke(
        app, ["libro", str(MUESTRA), "-s", str(tmp_path), "-f", "pdf,html,epub"]
    )
    assert resultado.exit_code == 0, resultado.output
    documento = pymupdf.open(tmp_path / "libro.pdf")
    assert "2026" in documento[0].get_text()  # portada: el anio, no 2025-12-31
    assert "ISBN impreso y PDF" in documento[1].get_text()  # creditos al reverso
    textos = [p.get_text() for p in documento]
    assert not any(t.strip().startswith("Créditos") for t in textos)
    assert (tmp_path / "libro.epub").stat().st_size > 0
    assert "Créditos" in (tmp_path / "libro_html" / "index.html").read_text(encoding="utf-8")
