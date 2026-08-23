from pathlib import Path

from jats_pub.canonico.validar import ResultadoValidacion
from jats_pub.indexadores.redalyc import ChequeoRedalyc, ResultadoRedalyc
from jats_pub.indexadores.scielo import ChequeoEstilo, ResultadoScielo
from jats_pub.pipeline import ResultadoPipeline
from jats_pub.reporte import hubo_fallo, lineas_reporte


def test_reporte_vacio_sin_lineas() -> None:
    assert lineas_reporte(ResultadoPipeline()) == []
    assert not hubo_fallo(ResultadoPipeline())


def test_reporte_lista_salidas_generadas() -> None:
    ruta = Path("salidas") / "articulo.xml"
    resultado = ResultadoPipeline(salidas={"jats": ruta})
    lineas = lineas_reporte(resultado)
    assert f"[salida] jats: {ruta}" in lineas


def test_jats_invalido_marca_fallo_y_lista_errores() -> None:
    resultado = ResultadoPipeline(
        validacion_jats=ResultadoValidacion(valido=False, errores=["falta journal-meta"])
    )
    lineas = lineas_reporte(resultado)
    assert "[jats] INVALIDO:" in lineas
    assert "  - falta journal-meta" in lineas
    assert hubo_fallo(resultado)


def test_jats_valido_no_marca_fallo() -> None:
    resultado = ResultadoPipeline(validacion_jats=ResultadoValidacion(valido=True, errores=[]))
    assert not hubo_fallo(resultado)


def test_scielo_critico_fallido_marca_fallo_pero_recomendacion_no() -> None:
    critico_fallido = ResultadoPipeline(
        chequeo_scielo=ResultadoScielo(
            chequeos=[ChequeoEstilo("issn_presente", True, False, "sin issn")]
        )
    )
    assert hubo_fallo(critico_fallido)

    solo_recomendacion = ResultadoPipeline(
        chequeo_scielo=ResultadoScielo(
            chequeos=[ChequeoEstilo("resumen_bilingue", False, False, "sin trans-abstract")]
        )
    )
    assert not hubo_fallo(solo_recomendacion)


def test_redalyc_incompleto_no_marca_fallo() -> None:
    resultado = ResultadoPipeline(
        chequeo_redalyc=ResultadoRedalyc(
            chequeos=[ChequeoRedalyc("doi", False, "falta el DOI")],
        )
    )
    assert not hubo_fallo(resultado)
    assert any("redalyc" in linea for linea in lineas_reporte(resultado))
