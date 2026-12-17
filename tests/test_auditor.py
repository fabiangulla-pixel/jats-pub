"""Auditor JATS: cada regla con un caso que la dispara y el JATS enriquecido
de muestra como caso limpio.
"""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from jats_pub.auditor import (
    CATALOGO,
    Impacto,
    auditar_archivo,
    auditar_bytes,
    informe_html,
    informe_json,
    lineas_informe,
)
from jats_pub.canonico.enriquecer import enriquecer_jats
from jats_pub.cli import app
from jats_pub.metadatos import cargar_metadatos

RAIZ = Path(__file__).resolve().parent.parent
FIXTURE = RAIZ / "tests" / "fixtures" / "quarto_jats_demo.xml"
YAML_DEMO = RAIZ / "samples" / "articulo_demo_metadatos.yaml"


@pytest.fixture(scope="module")
def jats_limpio() -> str:
    revista, articulo = cargar_metadatos(YAML_DEMO)
    return enriquecer_jats(FIXTURE.read_text(encoding="utf-8"), articulo, revista)


def _codigos(xml: str | bytes) -> set[str]:
    datos = xml.encode("utf-8") if isinstance(xml, str) else xml
    return {h.codigo for h in auditar_bytes(datos).hallazgos}


def test_todo_codigo_emitido_tiene_mensaje_en_el_catalogo() -> None:
    for codigo, mensaje in CATALOGO.items():
        assert codigo.startswith("JP-")
        assert mensaje.corto and mensaje.consecuencia and mensaje.remedio
        assert mensaje.capa in "ABCDEFGH"


def test_jats_enriquecido_es_apto_y_sin_hallazgos_de_metadatos(jats_limpio: str) -> None:
    informe = auditar_bytes(jats_limpio.encode("utf-8"))
    assert informe.apto, lineas_informe(informe)
    codigos = {h.codigo for h in informe.hallazgos}
    # Lo unico pendiente en la muestra es del cuerpo (tabla sin titulo, texto
    # breve), que viene del .docx y no de los metadatos.
    assert codigos <= {"JP-J4R-07", "JP-BODY-02"}
    assert informe.norma_declarada == "1.2"
    assert informe.norma_verificada and "1.2" in informe.norma_verificada


def test_salida_cruda_de_quarto_muestra_lo_que_faltaba() -> None:
    codigos = _codigos(FIXTURE.read_bytes())
    # ORCID mal copiado en la muestra vieja, ORCID sin URL, sin pub-date, sin ROR
    # y sin referencias: todo lo que enriquecer_jats ahora corrige.
    assert {"JP-ID-01", "JP-ID-06", "JP-META-01", "JP-J4R-06", "JP-META-02"} <= codigos


def test_xml_mal_formado_corta_el_analisis() -> None:
    informe = auditar_bytes(b'<?xml version="1.0" encoding="utf-8"?><article><front>')
    assert [h.codigo for h in informe.hallazgos] == ["JP-WF-01"]
    assert not informe.apto
    assert "línea" in informe.hallazgos[0].detalles[0]


def test_codificacion_declarada_distinta_de_la_real() -> None:
    xml = '<?xml version="1.0" encoding="ISO-8859-1"?><article><body><p>Año</p></body></article>'
    assert "JP-ENC-01" in _codigos(xml.encode("utf-8"))
    assert "JP-ENC-02" in _codigos(b"<article/>")


def test_versiones_de_jats(jats_limpio: str) -> None:
    borrador = jats_limpio.replace('dtd-version="1.2"', 'dtd-version="1.1d3"')
    codigos = _codigos(borrador)
    assert "JP-DTD-01" in codigos and "JP-DTD-02" in codigos
    sin_norma = jats_limpio.split("\n", 3)[3].replace(' dtd-version="1.2"', "")
    assert "JP-DTD-03" in _codigos(sin_norma)


def test_esquema_invalido_es_bloqueante(jats_limpio: str) -> None:
    roto = jats_limpio.replace("<volume>29</volume>", "<volumen>29</volumen>")
    informe = auditar_bytes(roto.encode())
    val = next(h for h in informe.hallazgos if h.codigo == "JP-VAL-01")
    assert val.impacto == Impacto.BLOQUEANTE
    assert any("volumen" in d for d in val.detalles)
    assert not informe.apto


def test_identificadores_invalidos(jats_limpio: str) -> None:
    xml = (
        jats_limpio.replace("0000-0002-1825-0097", "0000-0002-1825-0098")
        .replace(">0123-9155<", ">0123-9156<")
        .replace("https://ror.org/01scwqh06", "https://ror.org/01scwqh07")
        .replace(
            '<pub-id pub-id-type="doi">10.1371/journal.pone.0069841',
            '<pub-id pub-id-type="doi">https://doi.org/10.1371/journal.pone.0069841',
        )
        .replace(
            '<article-id pub-id-type="doi">10.14718',
            '<article-id pub-id-type="doi">doi: 10.14718',
        )
    )
    codigos = _codigos(xml)
    assert {"JP-ID-01", "JP-ID-02", "JP-ID-03", "JP-ID-04", "JP-ID-05"} <= codigos


def test_coherencia(jats_limpio: str) -> None:
    xml = (
        jats_limpio.replace("<license-p>CC-BY-4.0<", "<license-p>CC BY-NC-ND<")
        .replace('iso-8601-date="2026-06-01"', 'iso-8601-date="2026-01-01"')
        .replace('xml:lang="en"', 'xml:lang="English"', 1)
        .replace('rid="aff-1"', 'rid="aff-9"', 1)
        .replace("<p>Este estudio", "<p>Error! Reference source not found. [@Ryff1989] Este")
    )
    codigos = _codigos(xml)
    assert {"JP-COH-01", "JP-COH-04", "JP-COH-05", "JP-COH-06", "JP-COH-07"} <= codigos


def test_licencia_coherente_en_espaniol_no_se_marca(jats_limpio: str) -> None:
    xml = jats_limpio.replace(
        "<license-p>CC-BY-4.0</license-p>",
        "<license-p>Creative Commons Atribución 4.0 Internacional</license-p>",
    )
    assert "JP-COH-01" not in _codigos(xml)


def test_inversion_de_nombre_y_misma_fecha(jats_limpio: str) -> None:
    xml = jats_limpio.replace("<surname>Rojas Delgado</surname>", "<surname>M. F.</surname>")
    xml = xml.replace('iso-8601-date="2026-06-01"', 'iso-8601-date="2026-03-10"')
    codigos = _codigos(xml)
    assert "JP-COH-02" in codigos and "JP-COH-03" in codigos


def test_jats4r_y_accesibilidad() -> None:
    xml = """<?xml version="1.0" encoding="utf-8"?>
<article dtd-version="1.2" article-type="research-article"><front><article-meta>
<contrib-group><contrib contrib-type="author"><name><surname>A</surname></name></contrib>
</contrib-group>
<aff id="a1"><institution>Sin ROR</institution></aff>
<funding-group><award-group><funding-source>Fondo X</funding-source></award-group></funding-group>
</article-meta></front>
<body><fig id="f1"><caption><p>Mapa</p></caption><alt-text>Mapa</alt-text><graphic/></fig>
<fig id="f2"><graphic/></fig>
<table-wrap id="t1"><graphic/></table-wrap></body>
<back><ref-list><ref id="r1"><element-citation><person-group><string-name>X</string-name>
</person-group></element-citation></ref></ref-list></back></article>"""
    codigos = _codigos(xml)
    esperados = {
        "JP-J4R-01",
        "JP-J4R-02",
        "JP-J4R-03",
        "JP-J4R-04",
        "JP-J4R-05",
        "JP-J4R-06",
        "JP-J4R-07",
        "JP-J4R-08",
        "JP-COH-08",
        "JP-BODY-02",
    }
    assert esperados <= codigos


def test_imagenes_faltantes_solo_con_carpeta(tmp_path: Path) -> None:
    xml = (
        '<?xml version="1.0" encoding="utf-8"?><article xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<body><fig><alt-text>x</alt-text><graphic xlink:href="fig1"/></fig>'
        '<fig><alt-text>y</alt-text><graphic xlink:href="fig2.png"/></fig></body></article>'
    )
    (tmp_path / "articulo.xml").write_text(xml, encoding="utf-8")
    (tmp_path / "fig1.jpg").write_bytes(b"x")
    informe = auditar_archivo(tmp_path / "articulo.xml")
    faltantes = next(h for h in informe.hallazgos if h.codigo == "JP-RES-01")
    assert faltantes.detalles == ["fig2.png (línea 1)"]
    sin_verificar = auditar_archivo(tmp_path / "articulo.xml", verificar_imagenes=False)
    assert "JP-RES-01" not in {h.codigo for h in sin_verificar.hallazgos}


def test_archivo_inexistente() -> None:
    informe = auditar_archivo(Path("no-existe-123.xml"))
    assert [h.codigo for h in informe.hallazgos] == ["JP-IO-01"]


def test_informe_es_reproducible_y_ordenado(jats_limpio: str) -> None:
    datos = FIXTURE.read_bytes()
    a, b = auditar_bytes(datos), auditar_bytes(datos)
    assert a.sha256 == b.sha256
    assert [h.codigo for h in a.hallazgos] == [h.codigo for h in b.hallazgos]
    orden = [list(Impacto).index(h.impacto) for h in a.hallazgos]
    assert orden == sorted(orden)


def test_salidas_html_y_json_escapan_el_contenido() -> None:
    xml = b'<?xml version="1.0" encoding="utf-8"?><article><body><p>{.x}</p></body></article>'
    informe = auditar_bytes(xml, nombre="<script>.xml")
    html = informe_html([informe])
    assert "<script>.xml" not in html and "&lt;script&gt;.xml" in html
    assert "Qué hacer" in html and informe.sha256 in html
    datos = json.loads(informe_json([informe]))
    primero = datos["informes"][0]
    assert primero["archivo"] == "<script>.xml"
    assert {"codigo", "impacto", "capa", "detalles"} <= set(primero["hallazgos"][0])


def test_cli_auditar_archivo_y_carpeta(tmp_path: Path, jats_limpio: str) -> None:
    runner = CliRunner()
    (tmp_path / "bueno.xml").write_text(jats_limpio, encoding="utf-8")
    resultado = runner.invoke(app, ["auditar", str(tmp_path / "bueno.xml"), "--sin-imagenes"])
    assert resultado.exit_code == 0, resultado.output
    assert "APTO para depósito" in resultado.output

    (tmp_path / "malo.xml").write_text("<article>", encoding="utf-8")
    html = tmp_path / "informe.html"
    resultado = runner.invoke(app, ["auditar", str(tmp_path), "--html", str(html)])
    assert resultado.exit_code == 1
    assert "1/2 archivos aptos" in resultado.output
    assert html.exists() and "malo.xml" in html.read_text(encoding="utf-8")
