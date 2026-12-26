"""Smoke test de la ventana real de Qt. Se invocan metodos directo (no clicks
simulados ni coordenadas de pantalla): ver feedback_probar_gui_offscreen_no_clicks_reales
en la memoria del proyecto. Corre con QT_QPA_PLATFORM=offscreen para no
necesitar un display real; se salta entero si PySide6 no esta instalado (es
un extra opcional, no una dependencia base de jats-pub).
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from jats_pub.gui.main_window import MainWindow  # noqa: E402
from jats_pub.pipeline import FORMATOS_VALIDOS  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_ventana_se_construye_con_formatos_por_defecto_marcados(qapp: QApplication) -> None:
    ventana = MainWindow()
    assert ventana._checks["jats"].isChecked()
    assert ventana._checks["pdf"].isChecked()
    assert ventana._checks["html"].isChecked()
    assert not ventana._checks["epub"].isChecked()
    assert set(ventana._checks) == set(FORMATOS_VALIDOS)


def test_procesar_sin_docx_muestra_advertencia_y_no_lanza_worker(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    ventana = MainWindow()
    avisos = []
    monkeypatch.setattr(
        "jats_pub.gui.main_window.QMessageBox.warning",
        lambda *args, **kwargs: avisos.append(args),
    )

    ventana._procesar()

    assert len(avisos) == 1
    assert ventana._worker is None


def test_guardar_desde_formulario_llena_campo_metadatos_y_cambia_de_pestania(
    qapp: QApplication, tmp_path
) -> None:
    from pathlib import Path

    ventana = MainWindow()
    ruta = tmp_path / "metadatos.yaml"

    ventana.formulario_metadatos.r_nombre.setText("Revista X")
    ventana.formulario_metadatos.r_institucion_editora.setText("Universidad X")
    ventana.formulario_metadatos.a_titulo.setText("Articulo X")
    ventana.formulario_metadatos.a_resumen_es.setPlainText("Resumen.")

    ventana._usar_metadatos_del_formulario(ruta)
    assert ventana.campo_metadatos.text() == str(ruta)
    assert ventana._pestanias.currentIndex() == 1

    ventana.formulario_metadatos.guardar_metadatos(ruta)
    assert Path(ruta).exists()


def test_procesar_sin_formatos_marcados_muestra_advertencia(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    docx = tmp_path / "articulo.docx"
    docx.write_text("x", encoding="utf-8")
    yaml = tmp_path / "metadatos.yaml"
    yaml.write_text("x", encoding="utf-8")

    ventana = MainWindow()
    ventana.campo_docx.setText(str(docx))
    ventana.campo_metadatos.setText(str(yaml))
    for check in ventana._checks.values():
        check.setChecked(False)

    avisos = []
    monkeypatch.setattr(
        "jats_pub.gui.main_window.QMessageBox.warning",
        lambda *args, **kwargs: avisos.append(args),
    )

    ventana._procesar()

    assert len(avisos) == 1
    assert ventana._worker is None


def test_ventana_tiene_pestania_de_auditoria(qapp: QApplication) -> None:
    ventana = MainWindow()
    titulos = [ventana._pestanias.tabText(i) for i in range(ventana._pestanias.count())]
    assert titulos == ["Metadatos", "Procesar", "Auditar JATS", "Libro"]
    assert "auditoria" in ventana._checks
