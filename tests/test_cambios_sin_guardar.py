"""Aviso de cambios sin guardar (gbpublisher 0.0.488 agrego el mismo aviso:
al salir, los cambios del editor se perdian sin decir nada)."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtGui import QCloseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from jats_pub.gui import formulario_metadatos as modulo  # noqa: E402
from jats_pub.gui.main_window import MainWindow  # noqa: E402
from jats_pub.modelos.autor import Autor  # noqa: E402

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "articulo_demo_metadatos.yaml"
Boton = QMessageBox.StandardButton


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def _responder(monkeypatch: pytest.MonkeyPatch, boton: QMessageBox.StandardButton) -> list:
    preguntas: list = []

    def falso(_padre):
        preguntas.append(True)
        return boton

    monkeypatch.setattr(modulo, "preguntar_cambios_sin_guardar", falso)
    return preguntas


def _cerrar(ventana: MainWindow) -> bool:
    evento = QCloseEvent()
    ventana.closeEvent(evento)
    return evento.isAccepted()


def test_formulario_recien_abierto_no_tiene_cambios(qapp: QApplication) -> None:
    assert not MainWindow().formulario_metadatos.hay_cambios_sin_guardar()


def test_editar_un_campo_o_la_lista_de_autores_marca_cambios(qapp: QApplication) -> None:
    formulario = MainWindow().formulario_metadatos
    formulario.a_titulo.setText("Otro titulo")
    assert formulario.hay_cambios_sin_guardar()

    formulario.a_titulo.setText("")
    assert not formulario.hay_cambios_sin_guardar()
    formulario._autores.append(Autor(nombre="A", apellido="B"))
    assert formulario.hay_cambios_sin_guardar()


def test_cargar_y_guardar_dejan_el_formulario_limpio(qapp: QApplication, tmp_path: Path) -> None:
    formulario = MainWindow().formulario_metadatos
    formulario.cargar_metadatos(MUESTRA)
    assert not formulario.hay_cambios_sin_guardar()

    formulario.a_subtitulo.setText("Nuevo subtitulo")
    assert formulario.hay_cambios_sin_guardar()
    formulario.guardar_metadatos(tmp_path / "m.yaml")
    assert not formulario.hay_cambios_sin_guardar()


def test_cerrar_sin_cambios_no_pregunta(qapp: QApplication, monkeypatch) -> None:
    preguntas = _responder(monkeypatch, Boton.Cancel)
    assert _cerrar(MainWindow())
    assert preguntas == []


def test_cerrar_con_cambios_y_cancelar_no_cierra(qapp: QApplication, monkeypatch) -> None:
    preguntas = _responder(monkeypatch, Boton.Cancel)
    ventana = MainWindow()
    ventana.formulario_metadatos.a_titulo.setText("Sin guardar")
    assert not _cerrar(ventana)
    assert preguntas == [True]


def test_cerrar_con_cambios_y_descartar_cierra(qapp: QApplication, monkeypatch) -> None:
    _responder(monkeypatch, Boton.Discard)
    ventana = MainWindow()
    ventana.formulario_metadatos.a_titulo.setText("Sin guardar")
    assert _cerrar(ventana)


def test_cerrar_con_cambios_y_guardar_escribe_el_yaml_y_cierra(
    qapp: QApplication, monkeypatch, tmp_path: Path
) -> None:
    _responder(monkeypatch, Boton.Save)
    ventana = MainWindow()
    formulario = ventana.formulario_metadatos
    copia = tmp_path / "metadatos.yaml"
    copia.write_text(MUESTRA.read_text(encoding="utf-8"), encoding="utf-8")
    formulario.cargar_metadatos(copia)
    formulario.a_subtitulo.setText("Subtitulo guardado al cerrar")

    assert _cerrar(ventana)
    assert "Subtitulo guardado al cerrar" in copia.read_text(encoding="utf-8")


def test_guardar_al_cerrar_con_datos_invalidos_no_cierra(qapp: QApplication, monkeypatch) -> None:
    _responder(monkeypatch, Boton.Save)
    avisos: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avisos.append(a[2]))
    ventana = MainWindow()
    formulario = ventana.formulario_metadatos
    formulario._ultima_ruta = Path("no_importa.yaml")
    formulario.a_titulo.setText("Falta la revista: no valida")

    assert not _cerrar(ventana)
    assert avisos
