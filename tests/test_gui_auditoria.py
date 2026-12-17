import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from jats_pub.auditor import auditar_archivo  # noqa: E402
from jats_pub.gui.auditoria_widget import AuditoriaWidget, rutas_a_auditar  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "quarto_jats_demo.xml"


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_rutas_a_auditar_expande_carpetas_sin_duplicar(tmp_path: Path) -> None:
    (tmp_path / "b.xml").write_text("<a/>", encoding="utf-8")
    (tmp_path / "a.xml").write_text("<a/>", encoding="utf-8")
    (tmp_path / "nota.txt").write_text("x", encoding="utf-8")
    rutas = rutas_a_auditar([tmp_path, tmp_path / "a.xml"])
    assert [r.name for r in rutas] == ["a.xml", "b.xml"]


def test_widget_muestra_informes_y_guarda_html_y_json(qapp: QApplication, tmp_path: Path) -> None:
    widget = AuditoriaWidget()
    widget.fijar_rutas([FIXTURE])
    assert widget.etiqueta_seleccion.text() == str(FIXTURE)
    # Se llama al metodo que conecta el hilo, no se lanza el hilo: mismo
    # resultado, sin esperar senales entre hilos en la prueba.
    widget.mostrar_informes([auditar_archivo(FIXTURE, verificar_imagenes=False)])
    texto = widget.registro.toPlainText()
    assert "JP-ID-01" in texto and "aptos para depósito" in texto
    assert widget.boton_guardar.isEnabled()

    html = tmp_path / "informe.html"
    widget.guardar_informe(html)
    assert "Auditoría JATS" in html.read_text(encoding="utf-8")
    json_ruta = tmp_path / "informe.json"
    widget.guardar_informe(json_ruta)
    assert '"informes"' in json_ruta.read_text(encoding="utf-8")


def test_auditar_sin_archivos_avisa(qapp: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    avisos = []
    monkeypatch.setattr(
        "jats_pub.gui.auditoria_widget.QMessageBox.warning", lambda *a, **k: avisos.append(a)
    )
    widget = AuditoriaWidget()
    widget.auditar()
    assert len(avisos) == 1 and widget._worker is None
