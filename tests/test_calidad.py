import pytest

from jats_pub.calidad import chequear_calidad_texto
from jats_pub.calidad.estilo import chequear_balance_comillas, chequear_repeticiones_cercanas
from jats_pub.calidad.referencias_crossref import cruzar_referencias_con_crossref
from jats_pub.modelos.referencia import Referencia
from tests.conftest import requiere_red


def test_comillas_balanceadas_no_reporta_problemas() -> None:
    texto = 'Segun el autor, "el bienestar psicologico" importa mas que «el exito material».'
    assert chequear_balance_comillas(texto) == []


def test_comilla_recta_sin_cerrar_se_reporta() -> None:
    texto = 'El concepto de "bienestar psicologico no se cerro correctamente.'
    problemas = chequear_balance_comillas(texto)
    assert len(problemas) == 1
    assert problemas[0].tipo == '"'


def test_comillas_angulares_desbalanceadas_se_reportan() -> None:
    texto = "El fenomeno de «bienestar psicologico importa mucho."
    problemas = chequear_balance_comillas(texto)
    assert any(p.tipo == "«»" for p in problemas)


def test_repeticion_cercana_se_detecta_dentro_de_la_ventana() -> None:
    texto = "El bienestar psicologico del estudiante y el bienestar familiar del entorno."
    encontradas = chequear_repeticiones_cercanas(texto, ventana=80)
    palabras = {r.palabra for r in encontradas}
    assert "bienestar" in palabras


def test_repeticion_lejana_no_se_reporta() -> None:
    relleno = (
        "muestra diseno correlacional escala cuestionario habitos estudiantes "
        "universitarios Bogota Colombia resultados dimensiones autoaceptacion "
        "relaciones tiempo diario redes sociales"
    )
    texto = f"bienestar {relleno} bienestar"
    encontradas = chequear_repeticiones_cercanas(texto, ventana=80)
    assert encontradas == []


def test_stopwords_no_se_reportan_aunque_se_repitan_cerca() -> None:
    texto = "para el estudio, para el analisis y para la discusion final."
    encontradas = chequear_repeticiones_cercanas(texto, ventana=80)
    assert encontradas == []


def test_chequear_calidad_texto_combina_ambos_chequeos() -> None:
    texto = 'El "bienestar psicologico" y el bienestar general del estudiante.'
    resultado = chequear_calidad_texto(texto)
    assert not resultado.sin_problemas
    assert resultado.repeticiones_cercanas


def test_texto_limpio_no_tiene_problemas() -> None:
    texto = "El estudio analiza la relacion entre el uso de redes y el animo del grupo evaluado."
    resultado = chequear_calidad_texto(texto)
    assert resultado.sin_problemas


@pytest.mark.integration
@requiere_red
def test_cruce_crossref_detecta_doi_correcto() -> None:
    # DOI real y estable (paper de Diener & Seligman citado por gbpublisher/jats-pub).
    referencia = Referencia(
        autores="Diener, E. and Seligman, M. E. P.",
        titulo="Beyond money: Toward an economy of well-being",
        anio=2004,
        fuente="Psychological Science in the Public Interest",
        doi="10.1111/j.0963-7214.2004.00501001.x",
    )
    cruces = cruzar_referencias_con_crossref([referencia])
    assert len(cruces) == 1
    assert cruces[0].encontrada
    assert cruces[0].anio_coincide
    assert cruces[0].titulo_coincide


@pytest.mark.integration
@requiere_red
def test_cruce_crossref_detecta_anio_mal_tipeado() -> None:
    referencia = Referencia(
        autores="Diener, E. and Seligman, M. E. P.",
        titulo="Beyond money: Toward an economy of well-being",
        anio=1999,  # incorrecto a proposito: el DOI real es de 2004
        fuente="Psychological Science in the Public Interest",
        doi="10.1111/j.0963-7214.2004.00501001.x",
    )
    cruces = cruzar_referencias_con_crossref([referencia])
    assert cruces[0].encontrada
    assert cruces[0].anio_coincide is False
