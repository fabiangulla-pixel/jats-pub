import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from jats_pub.gui.formulario_logica import CampoRequerido  # noqa: E402
from jats_pub.gui.formulario_metadatos import MetadatosFormWidget  # noqa: E402
from jats_pub.metadatos import cargar_metadatos  # noqa: E402
from jats_pub.modelos.autor import Autor  # noqa: E402
from jats_pub.modelos.referencia import Referencia  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def _formulario_lleno() -> MetadatosFormWidget:
    formulario = MetadatosFormWidget()
    formulario.r_nombre.setText("Acta Colombiana de Psicologia")
    formulario.r_institucion_editora.setText("Universidad Catolica de Colombia")
    formulario.r_issn_electronico.setText("0123-9155")

    formulario.a_titulo.setText("Bienestar psicologico y redes sociales")
    formulario.a_resumen_es.setPlainText("Resumen de prueba.")
    formulario.a_palabras_es.setText("bienestar, redes sociales")
    formulario.a_fecha_publicacion.setText("2026-07-01")

    formulario._autores.append(
        Autor(nombre="Maria", apellido="Rojas Delgado", orcid="0000-0002-1825-0097")
    )
    formulario._refrescar_autores()
    formulario._referencias.append(
        Referencia(
            autores="Ryff, C. D.", titulo="Happiness is everything", anio=1989, fuente="JPSP"
        )
    )
    formulario._refrescar_referencias()
    return formulario


def test_construir_modelos_desde_formulario_lleno(qapp: QApplication) -> None:
    formulario = _formulario_lleno()
    revista, articulo = formulario.construir_modelos()

    assert revista.nombre == "Acta Colombiana de Psicologia"
    assert revista.issn_electronico == "0123-9155"
    assert articulo.titulo == "Bienestar psicologico y redes sociales"
    assert articulo.palabras_clave_es == ["bienestar", "redes sociales"]
    assert len(articulo.autores) == 1
    assert articulo.autores[0].apellido == "Rojas Delgado"
    assert len(articulo.referencias) == 1


def test_construir_modelos_sin_titulo_lanza_campo_requerido(qapp: QApplication) -> None:
    formulario = MetadatosFormWidget()
    formulario.r_nombre.setText("X")
    formulario.r_institucion_editora.setText("Y")
    formulario.a_resumen_es.setPlainText("Resumen.")
    # a_titulo queda vacio a proposito

    with pytest.raises(CampoRequerido):
        formulario.construir_modelos()


def test_guardar_y_cargar_metadatos_hace_roundtrip(qapp: QApplication, tmp_path: Path) -> None:
    formulario = _formulario_lleno()
    ruta = tmp_path / "metadatos.yaml"

    formulario.guardar_metadatos(ruta)
    revista_guardada, articulo_guardado = cargar_metadatos(ruta)
    assert revista_guardada.nombre == "Acta Colombiana de Psicologia"
    assert articulo_guardado.autores[0].orcid == "0000-0002-1825-0097"

    formulario_vacio = MetadatosFormWidget()
    formulario_vacio.cargar_metadatos(ruta)
    assert formulario_vacio.r_nombre.text() == "Acta Colombiana de Psicologia"
    assert formulario_vacio.a_titulo.text() == "Bienestar psicologico y redes sociales"
    assert formulario_vacio.lista_autores.count() == 1
    assert formulario_vacio.lista_referencias.count() == 1


def test_cargar_metadatos_de_muestra_real(qapp: QApplication) -> None:
    raiz = Path(__file__).resolve().parent.parent
    ruta = raiz / "samples" / "articulo_demo_metadatos.yaml"

    formulario = MetadatosFormWidget()
    formulario.cargar_metadatos(ruta)

    assert formulario.lista_autores.count() == 2
    assert formulario.lista_referencias.count() == 4
    revista, articulo = formulario.construir_modelos()
    assert revista.nombre == "Acta Colombiana de Psicologia"
    assert len(articulo.autores) == 2
    assert len(articulo.referencias) == 4


def test_agregar_y_eliminar_autor_desde_la_lista(qapp: QApplication) -> None:
    formulario = MetadatosFormWidget()
    formulario._autores.append(Autor(nombre="A", apellido="B"))
    formulario._refrescar_autores()
    assert formulario.lista_autores.count() == 1

    formulario.lista_autores.setCurrentRow(0)
    formulario._eliminar_autor()
    assert formulario.lista_autores.count() == 0
    assert formulario._autores == []


def test_metadatos_guardados_signal_emite_ruta(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formulario = _formulario_lleno()
    ruta = tmp_path / "salida.yaml"
    monkeypatch.setattr(
        "jats_pub.gui.formulario_metadatos.QFileDialog.getSaveFileName",
        lambda *a, **k: (str(ruta), ""),
    )

    rutas_emitidas = []
    formulario.metadatos_guardados.connect(rutas_emitidas.append)
    formulario._guardar_y_emitir()

    assert rutas_emitidas == [ruta]
    assert ruta.exists()


def test_muestra_completa_sobrevive_cargar_y_guardar_sin_perder_campos(
    qapp: QApplication, tmp_path: Path
) -> None:
    # Regresion de integracion: si el formulario no conoce un campo, abrir y
    # guardar el YAML lo borra en silencio (ROR, CRediT, financiamiento...).
    raiz = Path(__file__).resolve().parent.parent
    ruta_muestra = raiz / "samples" / "articulo_demo_metadatos.yaml"
    revista_original, articulo_original = cargar_metadatos(ruta_muestra)

    formulario = MetadatosFormWidget()
    formulario.cargar_metadatos(ruta_muestra)
    assert formulario.lista_financiamiento.count() == 1
    destino = tmp_path / "copia.yaml"
    formulario.guardar_metadatos(destino)

    revista, articulo = cargar_metadatos(destino)
    assert revista == revista_original
    assert articulo == articulo_original
