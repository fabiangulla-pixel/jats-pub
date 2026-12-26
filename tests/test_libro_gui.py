"""Pestaña «Libro»: la lógica sin Qt y el widget en modo offscreen."""

import os
import shutil
from pathlib import Path

import pytest
import yaml

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from jats_pub.gui import libro_logica as logica  # noqa: E402
from jats_pub.libros.cargar import cargar_libro  # noqa: E402

DEMO = Path(__file__).resolve().parent.parent / "samples" / "libro_demo"


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    """Copia del libro de demostración, para poder guardar sin tocar la muestra."""
    shutil.copy(DEMO / "libro.yaml", tmp_path / "libro.yaml")
    shutil.copytree(DEMO / "piezas", tmp_path / "piezas")
    return tmp_path / "libro.yaml"


def _formulario(ficha: dict) -> tuple[dict, list, list]:
    filas = logica.filas_de_piezas(ficha)
    return logica.valores_de_ficha(ficha), filas, list(range(len(filas)))


# -- Lógica ---------------------------------------------------------------------


def test_editar_el_titulo_conserva_lo_que_el_formulario_no_muestra(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    valores, filas, origen = _formulario(ficha)
    valores["titulo"] = "Memorias del río"
    nueva = logica.aplicar_formulario(ficha, valores, filas, origen)
    assert nueva["titulo"] == "Memorias del río"
    for clave in ("autores", "siglas", "glosario", "referencias", "coleccion"):
        assert nueva[clave] == ficha[clave], clave
    assert ficha["titulo"] == "Memorias del agua"  # no muta la original


def test_mover_una_pieza_conserva_sus_datos_ocultos(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    valores, filas, origen = _formulario(ficha)
    traducida = next(
        i for i, p in enumerate(ficha["piezas"]) if p.get("titulo_original") == "The talking river"
    )
    filas.insert(0, filas.pop(traducida))
    origen.insert(0, origen.pop(traducida))
    nueva = logica.aplicar_formulario(ficha, valores, filas, origen)
    assert nueva["piezas"][0]["titulo_original"] == "The talking river"
    assert len(nueva["piezas"]) == len(ficha["piezas"])


def test_listas_numeros_y_campos_vacios(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    valores, filas, origen = _formulario(ficha)
    assert valores["thema"] == "RNC, JBFZ, 1KLSCC"
    valores.update(thema="RNC, , JBFZ", edicion="2", subtitulo="  ")
    nueva = logica.aplicar_formulario(ficha, valores, filas, origen)
    assert nueva["thema"] == ["RNC", "JBFZ"]
    assert nueva["edicion"] == 2
    assert "subtitulo" not in nueva
    valores["edicion"] = "segunda"
    with pytest.raises(logica.FichaInvalida, match="no es un número"):
        logica.aplicar_formulario(ficha, valores, filas, origen)


def test_pieza_nueva_desde_la_tabla(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    valores, filas, origen = _formulario(ficha)
    filas.append({"tipo": "epilogo", "titulo": "", "archivo": "piezas/prologo.md"})
    origen.append(None)
    nueva = logica.aplicar_formulario(ficha, valores, filas, origen)
    assert nueva["piezas"][-1] == {"tipo": "epilogo", "archivo": "piezas/prologo.md"}


def test_revisar_explica_los_errores_en_llano(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    ficha["isbn_impreso"] = "978-958-5123-01-9"  # dígito de control malo
    ficha["piezas"][1]["archivo"] = "piezas/no-existe.md"
    libro, problemas = logica.revisar_ficha(ficha, proyecto.parent)
    assert libro is None
    assert any(p.startswith("isbn_impreso:") for p in problemas)

    ficha["isbn_impreso"] = "978-958-5123-01-4"
    libro, problemas = logica.revisar_ficha(ficha, proyecto.parent)
    assert libro is not None
    assert problemas == [
        f"No existe el archivo de la pieza «{libro.piezas[1].titulo_visible}»: piezas/no-existe.md"
    ]


def test_informe_de_revision_incluye_thoth(proyecto: Path) -> None:
    lineas = logica.informe_revision(logica.leer_ficha(proyecto), proyecto.parent)
    assert lineas[0].startswith("Ficha válida: «Memorias del agua»")
    assert "Thoth: apto para enviar" in lineas


def test_guardar_produce_un_yaml_que_la_cli_carga(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    valores, filas, origen = _formulario(ficha)
    valores["estilo_cita"] = "ieee"
    logica.guardar_ficha(logica.aplicar_formulario(ficha, valores, filas, origen), proyecto)
    libro = cargar_libro(proyecto)
    assert libro.estilo_cita == "ieee"
    assert len(libro.glosario) == len(ficha["glosario"])


def test_no_guarda_una_ficha_invalida(proyecto: Path) -> None:
    antes = proyecto.read_text(encoding="utf-8")
    ficha = logica.leer_ficha(proyecto)
    ficha["bisac"] = ["NOVALE"]
    with pytest.raises(logica.FichaInvalida, match="no valida"):
        logica.guardar_ficha(ficha, proyecto)
    assert proyecto.read_text(encoding="utf-8") == antes


def test_leer_ficha_sin_clave_libro(tmp_path: Path) -> None:
    ruta = tmp_path / "x.yaml"
    ruta.write_text(yaml.dump({"revista": {}}), encoding="utf-8")
    with pytest.raises(logica.FichaInvalida, match="'libro'"):
        logica.leer_ficha(ruta)


# -- Widget ---------------------------------------------------------------------

pytest.importorskip("PySide6")

from PySide6.QtGui import QCloseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from jats_pub.gui import libro_widget  # noqa: E402
from jats_pub.gui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_widget_carga_edita_y_guarda(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    assert not widget.hay_cambios_sin_guardar()
    assert widget.cargar(proyecto)
    assert widget._campos["titulo"].text() == "Memorias del agua"
    assert widget.tabla.rowCount() == len(logica.leer_ficha(proyecto)["piezas"])
    assert not widget.hay_cambios_sin_guardar()

    widget._campos["subtitulo"].setText("otro subtítulo")
    widget.tabla.selectRow(0)
    widget._mover_pieza(1)
    assert widget.hay_cambios_sin_guardar()
    assert widget.guardar_cambios()
    assert not widget.hay_cambios_sin_guardar()
    libro = cargar_libro(proyecto)
    assert libro.subtitulo == "otro subtítulo"
    assert libro.piezas[1].tipo.value == "dedicatoria"


def test_widget_agregar_y_quitar_piezas(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    widget.cargar(proyecto)
    total = widget.tabla.rowCount()
    widget.tabla.selectRow(0)
    widget._agregar_pieza()
    assert widget.tabla.rowCount() == total + 1
    assert widget.tabla.cellWidget(1, 0).currentText() == "capitulo"
    widget._quitar_pieza()
    assert widget.tabla.rowCount() == total


def test_widget_revisar_muestra_el_informe(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    widget.cargar(proyecto)
    widget._campos["isbn_impreso"].setText("123")
    widget._revisar()
    assert "La ficha no valida" in widget.registro.toPlainText()


def test_cerrar_la_ventana_con_el_libro_sin_guardar_pregunta(qapp, proyecto, monkeypatch) -> None:
    preguntas = []

    def falso(_padre):
        preguntas.append(True)
        return QMessageBox.StandardButton.Cancel

    monkeypatch.setattr(libro_widget, "preguntar_cambios_sin_guardar", falso)
    ventana = MainWindow()
    ventana.libro.cargar(proyecto)
    ventana.libro._campos["titulo"].setText("Cambiado")
    evento = QCloseEvent()
    ventana.closeEvent(evento)
    assert not evento.isAccepted()
    assert preguntas == [True]


# -- Listas: autores, siglas, glosario, referencias, financiamiento -------------


def test_renombrar_un_termino_arrastra_las_remisiones() -> None:
    glosario = [
        {"termino": "subienda", "definicion": "a"},
        {"termino": "bocachico", "definicion": "b", "vease": ["subienda"]},
    ]
    nuevo = logica.renombrar_termino(glosario, "subienda", "subienda del río")
    assert nuevo[1]["vease"] == ["subienda del río"]
    assert glosario[1]["vease"] == ["subienda"]  # no muta


def test_quitar_un_termino_borra_las_remisiones_que_quedarian_rotas() -> None:
    glosario = [
        {"termino": "a", "definicion": "x"},
        {"termino": "b", "definicion": "y", "vease": ["a"]},
        {"termino": "c", "definicion": "z", "vease": ["a", "b"]},
    ]
    nuevo = logica.quitar_termino(glosario, 0)
    assert nuevo == [
        {"termino": "b", "definicion": "y"},
        {"termino": "c", "definicion": "z", "vease": ["b"]},
    ]


def test_lista_vacia_desaparece_de_la_ficha(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    valores, filas, origen = _formulario(ficha)
    nueva = logica.aplicar_formulario(
        ficha,
        valores,
        filas,
        origen,
        {"financiamiento": [], "siglas": [{"sigla": "X", "desarrollo": "Y"}]},
    )
    assert "financiamiento" not in nueva
    assert nueva["siglas"] == [{"sigla": "X", "desarrollo": "Y"}]
    assert nueva["glosario"] == ficha["glosario"]  # lo no pasado queda igual


def test_las_referencias_muestran_su_clave_de_cita(proyecto: Path) -> None:
    ficha = logica.leer_ficha(proyecto)
    textos = logica.descripciones_referencias(ficha["referencias"])
    assert textos[0].startswith("@FalsBorda1979 — Fals Borda")


def test_revisar_detecta_citas_sin_referencia(proyecto: Path) -> None:
    capitulo = proyecto.parent / "piezas" / "03_cienaga.md"
    capitulo.write_text(
        capitulo.read_text(encoding="utf-8")
        + "\n\nComo dice @Nadie2001 [ver @fig-mapa; escribir a lucia@example.org].\n",
        encoding="utf-8",
    )
    lineas = logica.informe_revision(logica.leer_ficha(proyecto), proyecto.parent)
    huerfanas = [linea for linea in lineas if "cita sin referencia" in linea]
    assert huerfanas == ["  - «La pesca en la ciénaga» cita sin referencia: @Nadie2001"]


def test_el_ejemplo_no_tiene_citas_huerfanas(proyecto: Path) -> None:
    libro = cargar_libro(proyecto)
    assert logica.citas_sin_referencia(libro, proyecto.parent) == []


# -- Diálogos y listas en el widget ---------------------------------------------


def test_dialogo_de_sigla_valida_el_idioma(qapp) -> None:
    from jats_pub.gui.dialogos import SiglaDialog

    dialogo = SiglaDialog()
    dialogo.campo_sigla.setText("ONU")
    dialogo.campo_desarrollo.setText("United Nations")
    dialogo.campo_idioma.setText("inglés")
    dialogo._intentar_aceptar()
    assert dialogo._sigla is None and not dialogo.etiqueta_error.isHidden()
    dialogo.campo_idioma.setText("en")
    dialogo._intentar_aceptar()
    assert logica.entrada_a_dict(dialogo.sigla()) == {
        "sigla": "ONU",
        "desarrollo": "United Nations",
        "idioma": "en",
    }


def test_dialogo_de_glosario_solo_ofrece_terminos_existentes(qapp) -> None:
    from jats_pub.gui.dialogos import GlosarioDialog
    from jats_pub.libros.modelos import EntradaGlosario

    entrada = EntradaGlosario(termino="b", definicion="y", vease=["a"])
    dialogo = GlosarioDialog(entrada, otros_terminos=["a", "c"])
    assert dialogo.vease_marcados() == ["a"]
    dialogo._intentar_aceptar()
    assert dialogo.entrada() == entrada


def _con_dialogo(widget, respuestas: list) -> list:
    llamadas = []

    def falso(clave, entrada, otros):
        llamadas.append((clave, entrada, otros))
        return respuestas.pop(0)

    widget.abrir_dialogo = falso
    return llamadas


def test_widget_agrega_sigla_y_guarda(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    widget.cargar(proyecto)
    siglas = widget.listas["siglas"]
    antes = len(siglas.entradas)
    _con_dialogo(widget, [{"sigla": "CAR", "desarrollo": "Corporación Autónoma Regional"}])
    siglas.agregar()
    assert len(siglas.entradas) == antes + 1
    assert siglas.lista.count() == antes + 1
    assert widget.hay_cambios_sin_guardar()
    assert widget.guardar_cambios()
    assert cargar_libro(proyecto).siglas[-1].sigla == "CAR"


def test_widget_renombra_termino_y_cancelar_no_cambia_nada(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    widget.cargar(proyecto)
    glosario = widget.listas["glosario"]
    remitido = next(e["vease"][0] for e in glosario.entradas if e.get("vease"))
    fila = next(i for i, e in enumerate(glosario.entradas) if e["termino"] == remitido)
    glosario.lista.setCurrentRow(fila)

    llamadas = _con_dialogo(widget, [None])
    glosario.editar()
    assert not widget.hay_cambios_sin_guardar()
    assert remitido not in llamadas[0][2]  # no se ofrece remitir a sí mismo

    original = dict(glosario.entradas[fila])
    _con_dialogo(widget, [{**original, "termino": "nuevo nombre"}])
    glosario.editar()
    assert any(e.get("vease") == ["nuevo nombre"] for e in glosario.entradas)
    assert widget.guardar_cambios()  # la ficha sigue validando: no hay remisiones rotas


def test_widget_reordena_y_quita_autores(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    widget.cargar(proyecto)
    autores = widget.listas["autores"]
    primero = autores.entradas[0]
    autores.lista.setCurrentRow(0)
    autores.mover(1)
    assert autores.entradas[1] == primero
    autores.quitar()
    assert primero not in autores.entradas
    assert widget.ficha_actual()["autores"] == autores.entradas


def test_dialogo_de_indice_separa_las_formas(qapp) -> None:
    from jats_pub.gui.dialogos import IndiceDialog
    from jats_pub.libros.modelos import EntradaIndice

    dialogo = IndiceDialog(None, otros_terminos=["Pesca"])
    dialogo.campo_termino.setText("Río Magdalena")
    dialogo.campo_formas.setText("río Magdalena; Magdalena ;")
    dialogo.lista_vease.item(0).setCheckState(libro_widget.Qt.Checked)
    dialogo._intentar_aceptar()
    assert dialogo.entrada() == EntradaIndice(
        termino="Río Magdalena", formas=["río Magdalena", "Magdalena"], vease=["Pesca"]
    )


def test_widget_tiene_pestania_de_indice_y_renombra_remisiones(qapp, proyecto: Path) -> None:
    widget = libro_widget.LibroWidget()
    widget.cargar(proyecto)
    titulos = [widget.pestanias.tabText(i) for i in range(widget.pestanias.count())]
    assert "Índice" in titulos
    indice = widget.listas["indice"]
    fila = next(
        i for i, e in enumerate(indice.entradas) if e["termino"] == "Gestión integrada del agua"
    )
    indice.lista.setCurrentRow(fila)
    _con_dialogo(widget, [{**indice.entradas[fila], "termino": "Gestión del agua"}])
    indice.editar()
    assert any(e.get("vease") == ["Gestión del agua"] for e in indice.entradas)
    assert widget.guardar_cambios()
    assert cargar_libro(proyecto).indice[6].termino == "Gestión del agua"
