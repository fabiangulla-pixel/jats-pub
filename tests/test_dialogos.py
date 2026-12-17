"""Prueba los dialogos de Autor/Referencia invocando `_intentar_aceptar()`
directo, sin abrir el dialogo modal (`.exec()` bloquearia el hilo de test) ni
simular clicks -- mismo criterio que el resto de la suite de GUI (ver
feedback_probar_gui_offscreen_no_clicks_reales).
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from jats_pub.gui.dialogos import AutorDialog, ReferenciaDialog  # noqa: E402
from jats_pub.modelos.autor import Autor, RolContribuyente  # noqa: E402
from jats_pub.modelos.referencia import Referencia  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_autor_dialog_construye_autor_valido(qapp: QApplication) -> None:
    dialogo = AutorDialog()
    dialogo.campo_nombre.setText("Maria")
    dialogo.campo_apellido.setText("Rojas Delgado")
    dialogo.campo_orcid.setText("0000-0002-1825-0097")
    dialogo.campo_afiliacion.setText("UCatolica")

    dialogo._intentar_aceptar()

    autor = dialogo.autor()
    assert autor.nombre == "Maria"
    assert autor.apellido == "Rojas Delgado"
    assert autor.orcid == "0000-0002-1825-0097"
    assert dialogo.etiqueta_error.isHidden()


def test_autor_dialog_orcid_invalido_muestra_error_y_no_acepta(qapp: QApplication) -> None:
    dialogo = AutorDialog()
    dialogo.campo_nombre.setText("Maria")
    dialogo.campo_apellido.setText("Rojas")
    dialogo.campo_orcid.setText("orcid-invalido")

    dialogo._intentar_aceptar()

    assert dialogo.etiqueta_error.text() != ""
    assert not dialogo.etiqueta_error.isHidden()
    assert dialogo._autor is None


def test_autor_dialog_precargado_con_autor_existente(qapp: QApplication) -> None:
    autor = Autor(nombre="Ana", apellido="Diaz", rol=RolContribuyente.EDITOR)
    dialogo = AutorDialog(autor=autor)
    assert dialogo.campo_nombre.text() == "Ana"
    assert dialogo.campo_apellido.text() == "Diaz"
    assert dialogo.combo_rol.currentData() == RolContribuyente.EDITOR


def test_referencia_dialog_construye_referencia_valida(qapp: QApplication) -> None:
    dialogo = ReferenciaDialog()
    dialogo.campo_autores.setText("Ryff, C. D.")
    dialogo.campo_titulo.setText("Happiness is everything")
    dialogo.campo_anio.setValue(1989)
    dialogo.campo_fuente.setText("JPSP")

    dialogo._intentar_aceptar()

    referencia = dialogo.referencia()
    assert referencia.autores == "Ryff, C. D."
    assert referencia.anio == 1989


def test_referencia_dialog_precargada(qapp: QApplication) -> None:
    referencia = Referencia(autores="A", titulo="T", anio=2020, fuente="F", doi="10.1000/x")
    dialogo = ReferenciaDialog(referencia=referencia)
    assert dialogo.campo_autores.text() == "A"
    assert dialogo.campo_anio.value() == 2020
    assert dialogo.campo_doi.text() == "10.1000/x"


def test_autor_dialog_conserva_todos_los_campos_al_editar(qapp: QApplication) -> None:
    from jats_pub.modelos.credit import RolCredit

    original = Autor(
        nombre="Ana",
        apellido="Diaz",
        orcid="0000-0002-1825-0097",
        afiliacion="UCatolica",
        afiliacion_ror="01scwqh06",
        email="a@x.org",
        correspondencia=True,
        roles_credit=[RolCredit.SOFTWARE, RolCredit.VALIDACION],
    )
    dialogo = AutorDialog(autor=original)
    dialogo._intentar_aceptar()
    # Regresion: un campo sin control en el dialogo se borraba al aceptar.
    assert dialogo.autor() == original


def test_autor_dialog_ror_invalido_muestra_mensaje_legible(qapp: QApplication) -> None:
    dialogo = AutorDialog()
    dialogo.campo_nombre.setText("A")
    dialogo.campo_apellido.setText("B")
    dialogo.campo_afiliacion_ror.setText("01scwqh07")
    dialogo._intentar_aceptar()
    assert dialogo._autor is None
    assert dialogo.etiqueta_error.text().startswith("ROR invalido")


def test_referencia_dialog_conserva_tipo_issn_y_editorial(qapp: QApplication) -> None:
    from jats_pub.modelos.referencia import TipoReferencia

    original = Referencia(
        autores="Eco, U.",
        titulo="Tesis",
        anio=1977,
        fuente="Gedisa",
        tipo=TipoReferencia.LIBRO,
        editorial="Gedisa",
        issn="1932-6203",
    )
    dialogo = ReferenciaDialog(referencia=original)
    dialogo._intentar_aceptar()
    assert dialogo.referencia() == original


def test_financiador_dialog(qapp: QApplication) -> None:
    from jats_pub.gui.dialogos import FinanciadorDialog

    dialogo = FinanciadorDialog()
    dialogo._intentar_aceptar()
    assert dialogo._financiador is None and "obligatorio" in dialogo.etiqueta_error.text()

    dialogo.campo_nombre.setText("Minciencias")
    dialogo.campo_funder_id.setText("100022965")
    dialogo.campo_numero_proyecto.setText("CT-1")
    dialogo._intentar_aceptar()
    financiador = dialogo.financiador()
    assert financiador.funder_id == "10.13039/100022965"
    assert FinanciadorDialog(financiador=financiador).campo_funder_id.text() == (
        "10.13039/100022965"
    )
