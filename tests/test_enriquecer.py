"""Enriquecimiento del JATS sobre una salida REAL de Quarto (tests/fixtures/
quarto_jats_demo.xml, generada en julio de 2026 con el pipeline). Se valida
contra el XSD oficial de JATS 1.2, asi que estas pruebas corren sin Quarto.
"""

from pathlib import Path

import pytest
from lxml import etree

from jats_pub.canonico.bibliografia import claves_bibtex, referencias_a_bibtex
from jats_pub.canonico.enriquecer import enriquecer_jats
from jats_pub.canonico.validar import validar_contra_jats_archiving
from jats_pub.entorno import localizar_xsd_jats_archiving
from jats_pub.metadatos import cargar_metadatos
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.referencia import Referencia, TipoReferencia

RAIZ = Path(__file__).resolve().parent.parent
FIXTURE = RAIZ / "tests" / "fixtures" / "quarto_jats_demo.xml"
YAML_DEMO = RAIZ / "samples" / "articulo_demo_metadatos.yaml"
XML = "{http://www.w3.org/XML/1998/namespace}lang"


@pytest.fixture(scope="module")
def metadatos():
    return cargar_metadatos(YAML_DEMO)


@pytest.fixture(scope="module")
def jats(metadatos) -> str:
    revista, articulo = metadatos
    return enriquecer_jats(FIXTURE.read_text(encoding="utf-8"), articulo, revista)


@pytest.fixture(scope="module")
def raiz(jats: str) -> etree._Element:
    return etree.fromstring(jats.encode("utf-8"))


def test_jats_enriquecido_valida_contra_xsd_oficial(jats: str) -> None:
    resultado = validar_contra_jats_archiving(jats, localizar_xsd_jats_archiving())
    assert resultado.valido, resultado.errores


def test_enriquecer_es_idempotente(jats: str, metadatos) -> None:
    revista, articulo = metadatos
    assert enriquecer_jats(jats, articulo, revista) == jats


def test_history_vacio_de_quarto_se_completa(raiz: etree._Element) -> None:
    # Regresion: Quarto deja <history/> vacio y la version anterior, al verlo,
    # no agregaba las fechas aunque estuvieran en el YAML.
    assert "<history/>" in FIXTURE.read_text(encoding="utf-8")
    recibido = raiz.find(".//history/date[@date-type='received']")
    aceptado = raiz.find(".//history/date[@date-type='accepted']")
    assert recibido is not None and recibido.get("iso-8601-date") == "2026-03-10"
    assert aceptado is not None and aceptado.findtext("month") == "06"


def test_history_vacio_sin_fechas_se_elimina(metadatos) -> None:
    revista, articulo = metadatos
    sin_fechas = articulo.model_copy(update={"fecha_recepcion": None, "fecha_aceptacion": None})
    jats = enriquecer_jats(FIXTURE.read_text(encoding="utf-8"), sin_fechas, revista)
    assert etree.fromstring(jats.encode()).find(".//history") is None


def test_publicacion_y_numeracion(raiz: etree._Element) -> None:
    meta = raiz.find(".//article-meta")
    pub = meta.find("pub-date[@date-type='pub']")
    assert pub is not None and pub.get("iso-8601-date") == "2026-07-01"
    assert meta.find("pub-date[@date-type='collection']") is not None
    assert [meta.findtext(t) for t in ("volume", "issue", "fpage", "lpage")] == [
        "29",
        "1",
        "45",
        "62",
    ]


def test_titulos_idiomas_y_palabras_clave(raiz: etree._Element) -> None:
    assert raiz.get(XML) == "es"
    trans = raiz.find(".//title-group/trans-title-group")
    assert trans is not None and trans.get(XML) == "en"
    assert "Psychological well-being" in trans.findtext("trans-title")
    grupos = {g.get(XML): g for g in raiz.findall(".//article-meta/kwd-group")}
    assert set(grupos) == {"es", "en"}
    assert grupos["en"].findtext("kwd") == "psychological well-being"


def test_journal_meta_con_abreviatura(raiz: etree._Element) -> None:
    abreviatura = raiz.find(".//journal-meta/journal-title-group/abbrev-journal-title")
    assert abreviatura is not None and abreviatura.text == "Acta Colomb. Psicol."


def test_contribuyentes_orcid_url_credit_correspondencia_ror(raiz: etree._Element) -> None:
    primero, segundo = raiz.findall(".//contrib-group/contrib")
    assert primero.findtext("contrib-id") == "https://orcid.org/0000-0002-1825-0097"
    assert primero.findtext("name/surname") == "Rojas Delgado"
    assert primero.get("corresp") == "yes"
    roles = primero.findall("role[@vocab='credit']")
    assert [r.text for r in roles] == [
        "Conceptualization",
        "Methodology",
        "Writing - original draft",
    ]
    assert roles[0].get("vocab-term-identifier").endswith("/conceptualization/")
    assert segundo.get("corresp") is None

    ror = raiz.find(".//aff[@id='aff-1']/institution-wrap/institution-id")
    assert ror is not None and ror.text == "https://ror.org/01scwqh06"
    assert ror.get("institution-id-type") == "ror"


def test_author_notes_correspondencia_y_conflictos(raiz: etree._Element) -> None:
    notas = raiz.find(".//author-notes")
    assert notas is not None
    assert notas.find("corresp[@id='cor1']/email").text == "mf.rojas@example.org"
    assert "conflictos" in notas.findtext("fn[@fn-type='coi-statement']/p")
    xref = raiz.find(".//contrib/xref[@ref-type='corresp']")
    assert xref is not None and xref.get("rid") == "cor1"


def test_financiamiento_con_funder_id(raiz: etree._Element) -> None:
    award = raiz.find(".//funding-group/award-group")
    assert award is not None
    inst_id = award.find("funding-source/institution-wrap/institution-id")
    assert inst_id.text == "https://doi.org/10.13039/100022965"
    assert inst_id.get("institution-id-type") == "doi"
    assert award.findtext("award-id") == "CT-000-2025"


def test_ref_list_completa_aunque_quarto_no_la_genere(raiz: etree._Element, metadatos) -> None:
    # Quarto solo incluye las referencias citadas en el cuerpo; el fixture no
    # cita ninguna, asi que su <back> venia vacio.
    _, articulo = metadatos
    refs = raiz.findall(".//back/ref-list/ref")
    assert len(refs) == len(articulo.referencias)
    assert [r.get("id") for r in refs] == [f"ref-{c}" for c in claves_bibtex(articulo.referencias)]
    kross = refs[1].find("element-citation")
    assert kross.get("publication-type") == "journal"
    nombres = [n.text for n in kross.findall("person-group[@person-group-type='author']/*")]
    assert nombres == ["Kross, E.", "Verduyn, P.", "Demiralp, E."]
    assert kross.findtext("issn") == "1932-6203"
    assert kross.findtext("pub-id[@pub-id-type='doi']") == "10.1371/journal.pone.0069841"
    ryff = refs[2].find("element-citation")
    assert (ryff.findtext("fpage"), ryff.findtext("lpage")) == ("1069", "1081")


def test_libro_usa_source_y_editorial(metadatos) -> None:
    revista, articulo = metadatos
    libro = Referencia(
        autores="Eco, U.",
        titulo="Como se hace una tesis",
        anio=1977,
        fuente="Gedisa",
        tipo=TipoReferencia.LIBRO,
    )
    jats = enriquecer_jats(
        FIXTURE.read_text(encoding="utf-8"),
        articulo.model_copy(update={"referencias": [libro]}),
        revista,
    )
    cita = etree.fromstring(jats.encode()).find(".//ref/element-citation")
    assert cita.get("publication-type") == "book"
    assert cita.findtext("source") == "Como se hace una tesis"
    assert cita.findtext("publisher-name") == "Gedisa"
    assert cita.find("article-title") is None


def test_rol_de_contribuyente_se_refleja_en_contrib_type(metadatos) -> None:
    revista, articulo = metadatos
    autores = list(articulo.autores)
    autores[1] = autores[1].model_copy(update={"rol": RolContribuyente.TRADUCTOR})
    con_traductor = articulo.model_copy(update={"autores": autores})
    jats = enriquecer_jats(FIXTURE.read_text(encoding="utf-8"), con_traductor, revista)
    tipos = [c.get("contrib-type") for c in etree.fromstring(jats.encode()).iter("contrib")]
    assert tipos == ["author", "translator"]


def test_espacios_del_contenido_mixto_se_conservan(metadatos) -> None:
    revista, articulo = metadatos
    original = FIXTURE.read_text(encoding="utf-8").replace(
        "<p>Este estudio", "<p><italic>a</italic> <bold>b</bold> Este estudio"
    )
    jats = enriquecer_jats(original, articulo, revista)
    assert "<italic>a</italic> <bold>b</bold> Este estudio" in jats
    # El cuerpo no se toca: la tabla de resultados sigue identica.
    assert "<td>4.8 (0.9)</td>" in jats


def test_jats_minimo_sin_front_completo_no_revienta() -> None:
    minimo = "<article><front><article-meta/></front><body/></article>"
    articulo_minimo = cargar_metadatos(YAML_DEMO)[1].model_copy(update={"referencias": []})
    revista = cargar_metadatos(YAML_DEMO)[0]
    jats = enriquecer_jats(minimo, articulo_minimo, revista)
    raiz = etree.fromstring(jats.encode())
    assert raiz.find(".//article-meta/title-group/article-title") is not None
    assert raiz.find(".//article-meta/pub-date") is not None


# -- Bibliografia ------------------------------------------------------------


def test_claves_bibtex_repetidas_se_desambiguan() -> None:
    refs = [
        Referencia(autores="Ryff, C.", titulo="A", anio=1989, fuente="J"),
        Referencia(autores="Ryff, C.", titulo="B", anio=1989, fuente="J"),
        Referencia(autores="Diener, E.", titulo="C", anio=2004, fuente="J"),
    ]
    assert claves_bibtex(refs) == ["Ryff1989a", "Ryff1989b", "Diener2004"]


def test_bibtex_usa_el_tipo_de_referencia() -> None:
    bib = referencias_a_bibtex(
        [
            Referencia(
                autores="Eco, U.",
                titulo="Tesis",
                anio=1977,
                fuente="Gedisa",
                tipo=TipoReferencia.LIBRO,
            ),
            Referencia(autores="A, B.", titulo="T", anio=2020, fuente="Revista", issn="1932-6203"),
        ]
    )
    assert "@book{Eco1977" in bib and "publisher = {Gedisa}" in bib
    assert "@article{A2020" in bib and "issn = {1932-6203}" in bib


def test_autor_por_defecto_sigue_siendo_autor() -> None:
    assert Autor(nombre="A", apellido="B").rol == RolContribuyente.AUTOR
