from pathlib import Path

import pytest

from jats_pub.indexadores.scielo import chequear_estilo_scielo
from tests.conftest import requiere_quarto

JATS_COMPLETO = """<?xml version="1.0" encoding="utf-8"?>
<article>
<front>
<journal-meta><issn>0123-9155</issn></journal-meta>
<article-meta>
<article-id pub-id-type="doi">10.14718/acp.2026.29.1.5</article-id>
<title-group><article-title>T</article-title>
<trans-title-group xml:lang="en"><trans-title>T</trans-title></trans-title-group></title-group>
<contrib-group>
<contrib contrib-type="author" corresp="yes">
<string-name>Maria Rojas</string-name>
<xref ref-type="aff" rid="aff-1">a</xref>
</contrib>
</contrib-group>
<aff id="aff-1"><institution>UCatolica</institution></aff>
<pub-date date-type="pub"><year>2026</year></pub-date>
<history><date date-type="received"><year>2026</year></date></history>
<permissions><license><license-p>CC-BY-4.0</license-p></license></permissions>
<abstract><p>Resumen.</p></abstract>
<trans-abstract xml:lang="en"><p>Abstract.</p></trans-abstract>
<kwd-group><kwd>bienestar</kwd></kwd-group>
</article-meta>
</front>
<back><ref-list><ref id="r1"><mixed-citation>Ref.</mixed-citation></ref></ref-list></back>
</article>
"""

JATS_INCOMPLETO = """<?xml version="1.0" encoding="utf-8"?>
<article>
<front>
<journal-meta></journal-meta>
<article-meta>
<contrib-group>
<contrib contrib-type="author"><string-name>Autor Sin Afiliacion</string-name></contrib>
</contrib-group>
<abstract><p>Resumen.</p></abstract>
</article-meta>
</front>
</article>
"""


def test_jats_completo_pasa_todos_los_criticos() -> None:
    resultado = chequear_estilo_scielo(JATS_COMPLETO)
    assert resultado.valido
    assert resultado.recomendaciones_pendientes == []


def test_jats_incompleto_falla_criticos_y_lista_recomendaciones() -> None:
    resultado = chequear_estilo_scielo(JATS_INCOMPLETO)
    assert not resultado.valido

    por_regla = {c.regla: c for c in resultado.chequeos}
    assert not por_regla["issn_presente"].cumple
    assert not por_regla["doi_presente"].cumple
    assert not por_regla["todo_autor_enlaza_afiliacion"].cumple
    assert "Autor Sin Afiliacion" in por_regla["todo_autor_enlaza_afiliacion"].detalle
    assert not por_regla["licencia_declarada"].cumple

    assert len(resultado.recomendaciones_pendientes) >= 2


@pytest.mark.integration
@pytest.mark.slow
@requiere_quarto
def test_chequeo_scielo_sobre_jats_real_del_pipeline(tmp_path: Path) -> None:
    from jats_pub.pipeline import procesar_articulo

    raiz = Path(__file__).resolve().parent.parent
    resultado_pipeline = procesar_articulo(
        raiz / "samples" / "articulo_demo_acta_psicologia.docx",
        raiz / "samples" / "articulo_demo_metadatos.yaml",
        tmp_path / "salidas",
        formatos=("jats",),
    )
    jats = resultado_pipeline.salidas["jats"].read_text(encoding="utf-8")

    resultado = chequear_estilo_scielo(jats)
    assert resultado.valido, [c for c in resultado.chequeos if c.critico and not c.cumple]
