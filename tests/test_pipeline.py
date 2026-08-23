from pathlib import Path

import pytest

from jats_pub.metadatos import MetadatosInvalidos, cargar_metadatos
from jats_pub.pipeline import FormatoDesconocido, procesar_articulo
from tests.conftest import requiere_quarto

RAIZ = Path(__file__).resolve().parent.parent
MUESTRA_DOCX = RAIZ / "samples" / "articulo_demo_acta_psicologia.docx"
MUESTRA_YAML = RAIZ / "samples" / "articulo_demo_metadatos.yaml"


def test_cargar_metadatos_de_muestra() -> None:
    revista, articulo = cargar_metadatos(MUESTRA_YAML)
    assert revista.nombre == "Acta Colombiana de Psicologia"
    assert revista.licencia == "CC-BY-4.0"
    assert len(articulo.autores) == 2
    assert articulo.autores[0].orcid == "0000-0002-1825-0097"
    assert len(articulo.referencias) == 4


def test_cargar_metadatos_falla_si_no_existe(tmp_path: Path) -> None:
    with pytest.raises(MetadatosInvalidos, match="No existe"):
        cargar_metadatos(tmp_path / "no_existe.yaml")


def test_cargar_metadatos_falla_si_falta_clave(tmp_path: Path) -> None:
    incompleto = tmp_path / "incompleto.yaml"
    incompleto.write_text("revista:\n  nombre: X\n  institucion_editora: Y\n", encoding="utf-8")
    with pytest.raises(MetadatosInvalidos, match="articulo"):
        cargar_metadatos(incompleto)


def test_procesar_articulo_rechaza_formato_desconocido(tmp_path: Path) -> None:
    with pytest.raises(FormatoDesconocido, match="epub3"):
        procesar_articulo(MUESTRA_DOCX, MUESTRA_YAML, tmp_path, formatos=("epub3",))


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_pipeline_genera_deposito_crossref_valido(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("crossref",)
    )

    assert "crossref" in resultado.salidas
    deposito = resultado.salidas["crossref"].read_text(encoding="utf-8")
    assert "<doi>10.14718/acp.2026.29.1.5</doi>" in deposito
    assert resultado.validacion_crossref is not None
    assert resultado.validacion_crossref.valido, resultado.validacion_crossref.errores


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_pipeline_genera_pdfa_valido(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("pdfa",)
    )

    assert "pdfa" in resultado.salidas
    assert resultado.salidas["pdfa"].read_bytes().startswith(b"%PDF-")
    assert resultado.validacion_pdfa is not None
    assert resultado.validacion_pdfa.valido, resultado.validacion_pdfa.detalle


@pytest.mark.integration
@requiere_quarto
def test_pipeline_genera_articulo_doaj_valido(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("doaj",)
    )

    assert "doaj" in resultado.salidas
    contenido = resultado.salidas["doaj"].read_text(encoding="utf-8")
    assert '"bibjson"' in contenido
    assert resultado.validacion_doaj is not None
    assert resultado.validacion_doaj.valido, resultado.validacion_doaj.errores
    assert resultado.validacion_doaj.advertencias == []


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_pipeline_chequeo_scielo_no_escribe_jats_si_no_se_pidio(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("scielo",)
    )

    assert "jats" not in resultado.salidas  # no se pidio como salida explicita
    assert resultado.chequeo_scielo is not None
    assert resultado.chequeo_scielo.valido, [
        c for c in resultado.chequeo_scielo.chequeos if c.critico and not c.cumple
    ]


@pytest.mark.integration
@requiere_quarto
def test_pipeline_chequeo_calidad(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("calidad",)
    )

    assert "jats" not in resultado.salidas  # no se pidio como salida explicita
    assert resultado.chequeo_calidad is not None


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_pipeline_genera_epub(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("epub",)
    )

    assert "epub" in resultado.salidas
    contenido = resultado.salidas["epub"].read_bytes()
    assert contenido[:2] == b"PK"  # EPUB es un ZIP


@pytest.mark.integration
@requiere_quarto
def test_pipeline_chequeo_redalyc(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("redalyc",)
    )

    assert resultado.chequeo_redalyc is not None
    assert resultado.chequeo_redalyc.completo, resultado.chequeo_redalyc.faltantes


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_pipeline_punta_a_punta_con_docx_de_muestra(tmp_path: Path) -> None:
    resultado = procesar_articulo(
        MUESTRA_DOCX, MUESTRA_YAML, tmp_path / "salidas", formatos=("jats", "pdf", "html")
    )

    # Las tres salidas + el .bib existen.
    assert set(resultado.salidas) == {"bib", "jats", "pdf", "html"}
    for ruta in resultado.salidas.values():
        assert ruta.exists(), f"No se genero {ruta}"

    # El JATS valida contra el XSD real.
    assert resultado.validacion_jats is not None
    assert resultado.validacion_jats.valido, resultado.validacion_jats.errores

    # El JATS lleva los metadatos corregidos y el cuerpo real del docx.
    jats = resultado.salidas["jats"].read_text(encoding="utf-8")
    assert "<surname>Rojas Delgado</surname>" in jats
    assert 'article-type="research-article"' in jats
    assert "Segunda Guerra" not in jats  # no arrastra basura de otros fixtures
    assert "correlacional" in jats or "bienestar" in jats.lower()

    # El PDF es un PDF real.
    assert resultado.salidas["pdf"].read_bytes().startswith(b"%PDF-")

    # El HTML lleva titulo y cuerpo.
    html = resultado.salidas["html"].read_text(encoding="utf-8")
    assert "Bienestar psicologico" in html

    # Metadatos scholarly (Highwire/Dublin Core/JSON-LD) inyectados para
    # indexacion en Google Scholar y agregadores academicos.
    assert 'name="citation_title"' in html
    assert 'name="DC.title"' in html
    assert '"@type": "ScholarlyArticle"' in html

    # Hubo limpieza reportada (auditable).
    assert resultado.reporte_limpieza is not None
