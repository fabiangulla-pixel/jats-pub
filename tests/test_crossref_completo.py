"""Deposito Crossref con todo lo nuevo (resumenes, ROR, fundref, licencia,
aceptacion, citas) validado contra el esquema oficial 5.5.0, y envio con la
red simulada.
"""

import datetime
from pathlib import Path

import pytest
from lxml import etree
from typer.testing import CliRunner

from jats_pub.cli import app
from jats_pub.indexadores import crossref
from jats_pub.indexadores.crossref import generar_deposito, validar_deposito
from jats_pub.metadatos import cargar_metadatos
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.financiador import Financiador

RAIZ = Path(__file__).resolve().parent.parent
YAML_DEMO = RAIZ / "samples" / "articulo_demo_metadatos.yaml"
NS = {
    "c": crossref.NS_CROSSREF,
    "jats": crossref.NS_JATS,
    "fr": crossref.NS_FUNDREF,
    "ai": crossref.NS_AI,
}
MARCA = datetime.datetime(2026, 12, 17, 9, 0, 0, tzinfo=datetime.UTC)


@pytest.fixture(scope="module")
def deposito() -> str:
    revista, articulo = cargar_metadatos(YAML_DEMO)
    return generar_deposito(revista, articulo, marca_tiempo=MARCA)


@pytest.mark.slow
def test_deposito_completo_valida_contra_esquema_oficial(deposito: str) -> None:
    resultado = validar_deposito(deposito)
    assert resultado.valido, resultado.errores


@pytest.mark.slow
def test_deposito_con_editor_primero_y_financiador_solo_ror_valida() -> None:
    revista, articulo = cargar_metadatos(YAML_DEMO)
    articulo = articulo.model_copy(
        update={
            "autores": [
                Autor(nombre="Ed", apellido="Itora", rol=RolContribuyente.EDITOR),
                *articulo.autores,
                Autor(nombre="Pro", apellido="Loguista", rol=RolContribuyente.PROLOGUISTA),
            ],
            "financiamiento": [Financiador(nombre="UCatolica", ror="01scwqh06")],
        }
    )
    xml = generar_deposito(revista, articulo, marca_tiempo=MARCA)
    assert validar_deposito(xml).valido
    raiz = etree.fromstring(xml.encode())
    personas = raiz.findall(".//c:contributors/c:person_name", NS)
    # El prologuista no tiene rol en Crossref; el primer AUTOR es "first",
    # aunque un editor aparezca antes en la lista.
    assert [(p.get("contributor_role"), p.get("sequence")) for p in personas] == [
        ("editor", "additional"),
        ("author", "first"),
        ("author", "additional"),
    ]
    ror = raiz.find(".//fr:assertion[@name='ror']", NS)
    assert ror is not None and ror.text == "https://ror.org/01scwqh06"


def test_deposito_lleva_resumenes_licencia_fundref_y_citas(deposito: str) -> None:
    raiz = etree.fromstring(deposito.encode())
    idiomas = [
        a.get("{http://www.w3.org/XML/1998/namespace}lang")
        for a in raiz.findall(".//jats:abstract", NS)
    ]
    assert idiomas == ["es", "en"]
    assert raiz.findtext(".//c:abbrev_title", namespaces=NS) == "Acta Colomb. Psicol."
    assert raiz.find(".//c:acceptance_date/c:year", NS).text == "2026"
    inst_id = raiz.find(".//c:person_name/c:affiliations/c:institution/c:institution_id", NS)
    assert inst_id.text == "https://ror.org/01scwqh06" and inst_id.get("type") == "ror"

    funder = raiz.find(".//fr:assertion[@name='funder_identifier']", NS)
    assert funder.text == "https://doi.org/10.13039/100022965"
    assert raiz.findtext(".//fr:assertion[@name='award_number']", namespaces=NS) == "CT-000-2025"

    licencia = raiz.find(".//ai:license_ref", NS)
    assert licencia.text == "https://creativecommons.org/licenses/by/4.0/"
    assert licencia.get("start_date") == "2026-07-01"

    citas = raiz.findall(".//c:citation_list/c:citation", NS)
    assert len(citas) == 4
    assert citas[1].get("key") == "ref-Kross2013"
    assert citas[1].findtext("c:issn", namespaces=NS) == "1932-6203"
    assert citas[1].findtext("c:doi", namespaces=NS) == "10.1371/journal.pone.0069841"
    assert "Kross, E." in citas[1].findtext("c:unstructured_citation", namespaces=NS)


class _RespuestaFalsa:
    def __init__(self, status_code: int, text: str = "") -> None:
        self.status_code = status_code
        self.text = text


def test_enviar_deposito_usa_servidor_de_prueba_por_defecto(monkeypatch) -> None:
    llamadas = []

    def falso_post(url, data, files, timeout):
        llamadas.append((url, data, files))
        return _RespuestaFalsa(200)

    monkeypatch.setattr(crossref.requests, "post", falso_post)
    respuesta = crossref.enviar_deposito("<xml/>", "usuario", "clave")
    assert respuesta.exito and "PRUEBA" in respuesta.detalle
    url, data, files = llamadas[0]
    assert url == crossref.URL_DEPOSITO_PRUEBA
    assert data["operation"] == "doMDUpload" and data["login_id"] == "usuario"
    assert files["fname"][1] == b"<xml/>"


def test_enviar_deposito_informa_el_rechazo(monkeypatch) -> None:
    monkeypatch.setattr(
        crossref.requests, "post", lambda *a, **k: _RespuestaFalsa(401, "No autorizado")
    )
    respuesta = crossref.enviar_deposito("<xml/>", "u", "c", prueba=False)
    assert not respuesta.exito and "401" in respuesta.detalle


@pytest.mark.slow
def test_cli_enviar_crossref_exige_credenciales_y_no_envia_invalidos(
    tmp_path: Path, monkeypatch, deposito: str
) -> None:
    monkeypatch.setenv("JATS_PUB_CREDENCIALES", str(tmp_path / "cred.json"))
    enviados = []
    monkeypatch.setattr(
        crossref.requests, "post", lambda *a, **k: enviados.append(1) or _RespuestaFalsa(200)
    )
    runner = CliRunner()

    invalido = tmp_path / "invalido.xml"
    invalido.write_text(deposito.replace("<surname>Rojas Delgado</surname>", ""), "utf-8")
    resultado = runner.invoke(app, ["enviar-crossref", str(invalido)])
    assert resultado.exit_code == 1 and "NO es valido" in resultado.output

    valido = tmp_path / "valido.xml"
    valido.write_text(deposito, encoding="utf-8")
    resultado = runner.invoke(app, ["enviar-crossref", str(valido)])
    assert resultado.exit_code == 2 and "jats-pub credenciales crossref" in resultado.output
    assert not enviados

    resultado = runner.invoke(app, ["credenciales", "crossref"], input="usr\nsecreta\n")
    assert resultado.exit_code == 0
    assert "secreta" not in resultado.output
    resultado = runner.invoke(app, ["enviar-crossref", str(valido)])
    assert resultado.exit_code == 0, resultado.output
    assert enviados == [1]
