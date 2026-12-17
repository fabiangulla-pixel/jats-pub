import pytest
from pydantic import ValidationError

from jats_pub.identificadores import (
    IdentificadorInvalido,
    normalizar_doi,
    normalizar_funder_id,
    normalizar_issn,
    normalizar_orcid,
    normalizar_ror,
)
from jats_pub.licencias import buscar_licencia, spdx_desde_url, url_licencia
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista

# -- ORCID ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "entrada",
    [
        "0000-0002-1825-0097",
        "https://orcid.org/0000-0002-1825-0097",
        "  0000000218250097 ",
        "orcid.org/0000-0002-1825-0097",
    ],
)
def test_orcid_valido_en_cualquier_forma_se_normaliza(entrada: str) -> None:
    assert normalizar_orcid(entrada) == "0000-0002-1825-0097"


def test_orcid_con_x_final() -> None:
    assert normalizar_orcid("0000-0002-1694-233x") == "0000-0002-1694-233X"


def test_orcid_con_digito_verificador_equivocado_se_rechaza() -> None:
    # Mismo ORCID con el ultimo digito cambiado: forma perfecta, persona equivocada.
    with pytest.raises(IdentificadorInvalido, match="verificador"):
        normalizar_orcid("0000-0002-1825-0098")


def test_orcid_mal_formado_se_rechaza() -> None:
    with pytest.raises(IdentificadorInvalido, match="formato"):
        normalizar_orcid("orcid-invalido")


# -- ISSN -----------------------------------------------------------------------------


def test_issn_valido_se_normaliza_con_guion() -> None:
    assert normalizar_issn("01239155") == "0123-9155"
    assert normalizar_issn("1932-6203") == "1932-6203"


def test_issn_con_x() -> None:
    assert normalizar_issn("1050-124x") == "1050-124X"


def test_issn_con_digito_equivocado_se_rechaza() -> None:
    with pytest.raises(IdentificadorInvalido, match="verificador"):
        normalizar_issn("0123-9156")


# -- ROR ------------------------------------------------------------------------------------


@pytest.mark.parametrize("ror", ["052gg0110", "03vek6s52", "042nb2s44", "01scwqh06"])
def test_ror_reales_pasan_el_checksum(ror: str) -> None:
    assert normalizar_ror(f"https://ror.org/{ror.upper()}") == ror


def test_ror_con_checksum_equivocado_se_rechaza() -> None:
    with pytest.raises(IdentificadorInvalido, match="control"):
        normalizar_ror("052gg0111")


def test_ror_con_caracteres_fuera_del_alfabeto_se_rechaza() -> None:
    # Crockford excluye i, l, o, u
    with pytest.raises(IdentificadorInvalido):
        normalizar_ror("05ilou010")


# -- DOI y Funder ID ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "entrada",
    [
        "10.14718/acp.2026.29.1.5",
        "https://doi.org/10.14718/acp.2026.29.1.5",
        "http://dx.doi.org/10.14718/acp.2026.29.1.5",
        "doi:10.14718/acp.2026.29.1.5",
    ],
)
def test_doi_se_normaliza_sin_prefijos(entrada: str) -> None:
    assert normalizar_doi(entrada) == "10.14718/acp.2026.29.1.5"


@pytest.mark.parametrize("malo", ["10.1/x", "11.1234/x", "10.1234/con espacio", "acp.2026"])
def test_doi_mal_formado_se_rechaza(malo: str) -> None:
    with pytest.raises(IdentificadorInvalido):
        normalizar_doi(malo)


def test_funder_id_acepta_numero_suelto_y_url() -> None:
    assert normalizar_funder_id("100022965") == "10.13039/100022965"
    assert normalizar_funder_id("https://doi.org/10.13039/100022965") == "10.13039/100022965"


def test_funder_id_con_otro_prefijo_se_rechaza() -> None:
    with pytest.raises(IdentificadorInvalido, match="10.13039"):
        normalizar_funder_id("10.1234/100022965")


# -- Integracion con los modelos -------------------------------------------------------------------


def test_modelos_normalizan_y_rechazan_identificadores() -> None:
    autor = Autor(
        nombre="A",
        apellido="B",
        orcid="https://orcid.org/0000-0002-1825-0097",
        afiliacion_ror="https://ror.org/01scwqh06",
    )
    assert autor.orcid == "0000-0002-1825-0097"
    assert autor.afiliacion_ror == "01scwqh06"

    with pytest.raises(ValidationError, match="ROR"):
        Autor(nombre="A", apellido="B", afiliacion_ror="012345678")
    with pytest.raises(ValidationError, match="ISSN"):
        Revista(nombre="R", institucion_editora="I", issn_impreso="1234-5678")
    with pytest.raises(ValidationError, match="DOI"):
        Referencia(autores="A", titulo="T", anio=2020, fuente="F", doi="no es doi")


def test_campos_opcionales_vacios_quedan_en_none() -> None:
    autor = Autor(nombre="A", apellido="B", orcid="  ", afiliacion_ror="")
    assert autor.orcid is None and autor.afiliacion_ror is None


def test_financiador_prefiere_funder_id_y_si_no_ror() -> None:
    con_ambos = Financiador(nombre="X", funder_id="100022965", ror="01scwqh06")
    assert con_ambos.identificador_url == "https://doi.org/10.13039/100022965"
    assert con_ambos.tipo_identificador == "doi"
    solo_ror = Financiador(nombre="X", ror="01scwqh06")
    assert solo_ror.identificador_url == "https://ror.org/01scwqh06"
    assert solo_ror.tipo_identificador == "ror"
    assert Financiador(nombre="X").identificador_url is None


def test_paginas_de_referencia_se_parten_con_guion_o_raya() -> None:
    ref = Referencia(autores="A", titulo="T", anio=2020, fuente="F", paginas="1069–1081")
    assert (ref.pagina_inicial, ref.pagina_final) == ("1069", "1081")
    sola = Referencia(autores="A", titulo="T", anio=2020, fuente="F", paginas="45")
    assert (sola.pagina_inicial, sola.pagina_final) == ("45", None)


# -- Licencias ------------------------------------------------------------------------------------


def test_catalogo_de_licencias() -> None:
    assert url_licencia("cc-by-nc-sa-4.0") == "https://creativecommons.org/licenses/by-nc-sa/4.0/"
    assert url_licencia("licencia-inventada") is None
    assert buscar_licencia("CC0-1.0") is not None
    assert spdx_desde_url("http://creativecommons.org/licenses/by-nd/4.0") == "CC-BY-ND-4.0"
