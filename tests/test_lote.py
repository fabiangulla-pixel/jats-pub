from pathlib import Path

import pytest

from jats_pub.lote import NumeroSinArticulos, ResultadoArticuloLote, procesar_numero
from jats_pub.pipeline import ResultadoPipeline


def _tocar(ruta: Path) -> None:
    ruta.write_text("contenido", encoding="utf-8")


def test_procesar_numero_sin_docx_lanza_error(tmp_path: Path) -> None:
    with pytest.raises(NumeroSinArticulos):
        procesar_numero(tmp_path, tmp_path / "salidas")


def test_procesar_numero_reporta_articulo_sin_metadatos(tmp_path: Path) -> None:
    _tocar(tmp_path / "articulo1.docx")

    resultado = procesar_numero(tmp_path, tmp_path / "salidas")

    assert len(resultado.articulos) == 1
    assert not resultado.todo_exitoso
    assert "Sin metadatos" in resultado.fallidos[0].error


def test_procesar_numero_llama_pipeline_por_cada_par_docx_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tocar(tmp_path / "articulo1.docx")
    _tocar(tmp_path / "articulo1.yaml")
    _tocar(tmp_path / "articulo2.docx")
    _tocar(tmp_path / "articulo2_metadatos.yaml")

    llamadas = []

    def _fake_procesar_articulo(docx, metadatos, carpeta_salidas, formatos):
        llamadas.append((docx.name, metadatos.name, carpeta_salidas.name))
        return ResultadoPipeline()

    monkeypatch.setattr("jats_pub.lote.procesar_articulo", _fake_procesar_articulo)

    resultado = procesar_numero(tmp_path, tmp_path / "salidas", formatos=("jats",))

    assert len(resultado.articulos) == 2
    assert resultado.todo_exitoso
    assert ("articulo1.docx", "articulo1.yaml", "articulo1") in llamadas
    assert ("articulo2.docx", "articulo2_metadatos.yaml", "articulo2") in llamadas


def test_procesar_numero_sigue_tras_un_fallo_por_defecto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tocar(tmp_path / "articulo1.docx")
    _tocar(tmp_path / "articulo1.yaml")
    _tocar(tmp_path / "articulo2.docx")
    _tocar(tmp_path / "articulo2.yaml")

    def _fake_procesar_articulo(docx, metadatos, carpeta_salidas, formatos):
        if docx.stem == "articulo1":
            raise ValueError("metadatos invalidos")
        return ResultadoPipeline()

    monkeypatch.setattr("jats_pub.lote.procesar_articulo", _fake_procesar_articulo)

    resultado = procesar_numero(tmp_path, tmp_path / "salidas")

    assert len(resultado.articulos) == 2
    assert len(resultado.fallidos) == 1
    assert len(resultado.exitosos) == 1
    assert "metadatos invalidos" in resultado.fallidos[0].error


def test_procesar_numero_detiene_en_primer_error_si_se_pide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tocar(tmp_path / "articulo1.docx")
    _tocar(tmp_path / "articulo1.yaml")
    _tocar(tmp_path / "articulo2.docx")
    _tocar(tmp_path / "articulo2.yaml")

    def _fake_procesar_articulo(docx, metadatos, carpeta_salidas, formatos):
        raise ValueError("fallo")

    monkeypatch.setattr("jats_pub.lote.procesar_articulo", _fake_procesar_articulo)

    resultado = procesar_numero(tmp_path, tmp_path / "salidas", continuar_si_falla=False)

    assert len(resultado.articulos) == 1  # se detuvo tras el primero


def test_resultado_articulo_lote_ok_property() -> None:
    exitoso = ResultadoArticuloLote(docx=Path("a.docx"), resultado=ResultadoPipeline())
    fallido = ResultadoArticuloLote(docx=Path("b.docx"), resultado=None, error="x")
    assert exitoso.ok
    assert not fallido.ok
