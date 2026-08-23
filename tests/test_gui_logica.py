from pathlib import Path

from jats_pub.gui.logica import formatos_seleccionados, validar_entradas
from jats_pub.pipeline import FORMATOS_VALIDOS


def test_formatos_seleccionados_respeta_orden_de_formatos_validos() -> None:
    marcados = {"pdf": True, "jats": True, "epub": False, "calidad": True}
    resultado = formatos_seleccionados(marcados)
    assert resultado == tuple(f for f in FORMATOS_VALIDOS if f in {"pdf", "jats", "calidad"})


def test_formatos_seleccionados_sin_marcar_nada_es_vacio() -> None:
    assert formatos_seleccionados({}) == ()
    assert formatos_seleccionados({"jats": False}) == ()


def test_validar_entradas_docx_vacio() -> None:
    assert validar_entradas("", "algo.yaml") is not None


def test_validar_entradas_docx_inexistente(tmp_path: Path) -> None:
    error = validar_entradas(str(tmp_path / "no_existe.docx"), "algo.yaml")
    assert error is not None
    assert "No existe" in error


def test_validar_entradas_docx_con_extension_incorrecta(tmp_path: Path) -> None:
    ruta = tmp_path / "articulo.txt"
    ruta.write_text("x", encoding="utf-8")
    error = validar_entradas(str(ruta), "algo.yaml")
    assert error is not None
    assert ".docx" in error


def test_validar_entradas_metadatos_vacio(tmp_path: Path) -> None:
    docx = tmp_path / "articulo.docx"
    docx.write_text("x", encoding="utf-8")
    assert validar_entradas(str(docx), "") is not None


def test_validar_entradas_metadatos_inexistente(tmp_path: Path) -> None:
    docx = tmp_path / "articulo.docx"
    docx.write_text("x", encoding="utf-8")
    error = validar_entradas(str(docx), str(tmp_path / "no_existe.yaml"))
    assert error is not None
    assert "metadatos" in error


def test_validar_entradas_todo_correcto(tmp_path: Path) -> None:
    docx = tmp_path / "articulo.docx"
    docx.write_text("x", encoding="utf-8")
    yaml = tmp_path / "metadatos.yaml"
    yaml.write_text("x", encoding="utf-8")
    assert validar_entradas(str(docx), str(yaml)) is None
