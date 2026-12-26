"""Estilos de cita (CSL) y PDF/A del libro."""

import re
from pathlib import Path

import pytest
import yaml
from lxml import etree
from pydantic import ValidationError
from typer.testing import CliRunner

from jats_pub.canonico.generar_qmd import construir_qmd
from jats_pub.cli import app
from jats_pub.estilos import ESTILOS, EstiloDesconocido, ruta_csl, validar_estilo
from jats_pub.libros.cargar import cargar_libro
from jats_pub.libros.docbook import NS_DB, generar_docbook
from jats_pub.libros.quarto_libro import armar_proyecto, xmpdata_libro
from jats_pub.modelos.revista import Revista
from tests.conftest import requiere_quarto
from tests.test_canonico import _articulo_demo

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "libro_demo" / "libro.yaml"
CARPETA = MUESTRA.parent
NS = {"db": NS_DB}


@pytest.fixture(scope="module")
def libro():
    return cargar_libro(MUESTRA)


# -- Catálogo -------------------------------------------------------------------


def test_cada_estilo_tiene_su_csl_empaquetado() -> None:
    for estilo in ESTILOS.values():
        raiz = etree.parse(str(estilo.ruta)).getroot()
        assert raiz.tag == "{http://purl.org/net/xbiblio/csl}style", estilo.clave


@pytest.mark.parametrize(
    ("entrada", "esperado"), [(None, None), ("", None), ("  ", None), (" IEEE ", "ieee")]
)
def test_validar_estilo_normaliza(entrada, esperado) -> None:
    assert validar_estilo(entrada) == esperado


def test_estilo_desconocido_lista_los_disponibles() -> None:
    with pytest.raises(EstiloDesconocido, match="apa"):
        validar_estilo("harvard-inventado")
    assert ruta_csl(None) is None


def test_revista_acepta_y_rechaza_estilos() -> None:
    base = {"nombre": "R", "issn_electronico": "0123-9155", "institucion_editora": "U"}
    assert Revista(**base, estilo_cita="Vancouver").estilo_cita == "vancouver"
    assert Revista(**base).estilo_cita is None
    with pytest.raises(ValidationError):
        Revista(**base, estilo_cita="nada")


def test_construir_qmd_apunta_al_csl_solo_si_hay_bibliografia() -> None:
    csl = ruta_csl("ieee")
    con_bib = yaml.safe_load(
        construir_qmd(_articulo_demo(), "Texto.", ruta_bib="r.bib", csl=csl).split("---")[1]
    )
    assert con_bib["csl"] == csl.as_posix()
    sin_bib = yaml.safe_load(construir_qmd(_articulo_demo(), "Texto.", csl=csl).split("---")[1])
    assert "csl" not in sin_bib


# -- DocBook: un solo citeproc para todo el libro --------------------------------


@requiere_quarto
def test_docbook_ieee_numera_en_orden_de_todo_el_libro(libro) -> None:
    ieee = libro.model_copy(update={"estilo_cita": "ieee"})
    raiz = etree.fromstring(generar_docbook(ieee, CARPETA).encode())
    numeros = [
        int(n)
        for enlace in raiz.iter(f"{{{NS_DB}}}link")
        if (enlace.get("linkend") or "").startswith("ref-")
        for n in re.findall(r"\d+", "".join(enlace.itertext()))
    ]
    # Los capítulos no reinician en [1]: la numeración sigue el orden del libro.
    assert numeros, "no hay citas enlazadas"
    assert sorted(set(numeros)) == list(range(1, max(numeros) + 1))
    primeras = list(dict.fromkeys(numeros))
    assert primeras == sorted(primeras)
    entradas = raiz.findall(".//db:bibliography/db:bibliomixed", NS)
    assert "".join(entradas[0].itertext()).lstrip().startswith("[1]")


@requiere_quarto
def test_docbook_apa_ordena_la_bibliografia_alfabeticamente(libro) -> None:
    raiz = etree.fromstring(generar_docbook(libro, CARPETA).encode())
    ids = [
        e.get("{http://www.w3.org/XML/1998/namespace}id")
        for e in raiz.findall(".//db:bibliography/db:bibliomixed", NS)
    ]
    assert ids == ["ref-Escobar2010", "ref-FalsBorda1979", "ref-Ostrom1990"]


# -- PDF/A del libro ----------------------------------------------------------


def test_xmpdata_libro_escapa_y_separa(libro) -> None:
    xmp = xmpdata_libro(libro)
    assert r"\Title{Memorias del agua}" in xmp
    assert r"\Doi{10.5555/memorias-del-agua}" in xmp
    assert r"\Keywords{ríos\sep comunidades ribereñas" in xmp
    assert "\n\n" not in xmp


def test_armar_proyecto_pdfa_escribe_xmpdata_para_el_jobname_de_quarto(
    libro, tmp_path: Path
) -> None:
    destino = armar_proyecto(libro, CARPETA, tmp_path, para_pdf=True, pdfa=True)
    config = yaml.safe_load((destino / "_quarto.yml").read_text(encoding="utf-8"))
    assert config["format"]["pdf"]["include-in-header"][0] == "pdfa_header.tex"
    assert "pdfx" in (destino / "pdfa_header.tex").read_text(encoding="utf-8")
    # Quarto compila index.tex en un proyecto book: sin index.xmpdata el PDF
    # sale válido pero sin título ni autor.
    assert (destino / "index.xmpdata").read_text(encoding="utf-8") == xmpdata_libro(libro)
    assert (destino / "estilo.csl").exists()


@requiere_quarto
def test_libro_pdfa_lleva_metadatos(tmp_path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    resultado = CliRunner().invoke(app, ["libro", str(MUESTRA), "-s", str(tmp_path), "-f", "pdfa"])
    assert (tmp_path / "libro_pdfa.pdf").exists(), resultado.output
    documento = pymupdf.open(tmp_path / "libro_pdfa.pdf")
    assert documento.metadata["title"] == "Memorias del agua"
    xmp = documento.get_xml_metadata()
    assert "Lucía Arango Pérez" in xmp
    assert "10.5555/memorias-del-agua" in xmp
