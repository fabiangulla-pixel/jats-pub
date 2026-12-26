"""Pestaña «Libro»: abrir o crear la ficha de un libro; editar sus datos,
autores, siglas, glosario, referencias, financiamiento y la lista de piezas;
revisarla en segundos (sin componer) y generar DocBook, PDF, PDF/A, HTML,
EPUB, Crossref y Thoth.

La lógica vive en libro_logica.py (probada sin Qt); aquí solo hay widgets.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from jats_pub.gui import libro_logica as logica
from jats_pub.gui.dialogos import (
    AutorDialog,
    FinanciadorDialog,
    GlosarioDialog,
    IndiceDialog,
    ReferenciaDialog,
    SiglaDialog,
)
from jats_pub.gui.worker import LibroWorker
from jats_pub.libros.pipeline_libro import (
    FORMATOS_LIBRO_VALIDOS,
    hubo_fallo_libro,
    lineas_reporte_libro,
)

_FORMATOS_POR_DEFECTO = {"docbook", "pdf", "html", "epub"}
_ORIGEN = Qt.ItemDataRole.UserRole  # índice de la pieza original en la fila


class ListaEditable(QWidget):
    """Lista de entradas (dicts del YAML) con agregar, editar, quitar y
    reordenar. Qué diálogo se abre y cómo se describe cada entrada lo decide
    quien la crea."""

    cambiada = Signal()

    def __init__(
        self,
        describir: Callable[[list[dict]], list[str]],
        editar: Callable[[list[dict], int | None], list[dict] | None],
        quitar: Callable[[list[dict], int], list[dict]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.entradas: list[dict] = []
        self._describir = describir
        self._editar = editar
        self._quitar = quitar
        layout = QVBoxLayout(self)
        self.lista = QListWidget()
        self.lista.itemDoubleClicked.connect(lambda _item: self.editar())
        layout.addWidget(self.lista, stretch=1)
        botones = QHBoxLayout()
        for texto, accion in (
            ("Agregar", self.agregar),
            ("Editar", self.editar),
            ("Quitar", self.quitar),
            ("Subir", lambda: self.mover(-1)),
            ("Bajar", lambda: self.mover(1)),
        ):
            boton = QPushButton(texto)
            boton.clicked.connect(accion)
            botones.addWidget(boton)
        layout.addLayout(botones)

    def poner(self, entradas: list[dict], seleccion: int = -1) -> None:
        self.entradas = copy.deepcopy(list(entradas))
        self.lista.clear()
        self.lista.addItems(self._describir(self.entradas))
        if 0 <= seleccion < len(self.entradas):
            self.lista.setCurrentRow(seleccion)

    def _actualizar(self, entradas: list[dict], seleccion: int) -> None:
        self.poner(entradas, seleccion)
        self.cambiada.emit()

    def agregar(self) -> None:
        nuevas = self._editar(self.entradas, None)
        if nuevas is not None:
            self._actualizar(nuevas, len(nuevas) - 1)

    def editar(self) -> None:
        fila = self.lista.currentRow()
        if fila < 0:
            return
        nuevas = self._editar(self.entradas, fila)
        if nuevas is not None:
            self._actualizar(nuevas, fila)

    def quitar(self) -> None:
        fila = self.lista.currentRow()
        if fila < 0:
            return
        if self._quitar is not None:
            nuevas = self._quitar(self.entradas, fila)
        else:
            nuevas = self.entradas[:fila] + self.entradas[fila + 1 :]
        self._actualizar(nuevas, min(fila, len(nuevas) - 1))

    def mover(self, paso: int) -> None:
        fila = self.lista.currentRow()
        destino = fila + paso
        if fila < 0 or not 0 <= destino < len(self.entradas):
            return
        nuevas = list(self.entradas)
        nuevas[fila], nuevas[destino] = nuevas[destino], nuevas[fila]
        self._actualizar(nuevas, destino)


def preguntar_cambios_sin_guardar(padre: QWidget) -> QMessageBox.StandardButton:
    """Guardar / Descartar / Cancelar (sustituible en las pruebas)."""
    return QMessageBox.question(
        padre,
        "jats-pub",
        "Hay cambios sin guardar en la ficha del libro.\n¿Quieres guardarlos?",
        QMessageBox.StandardButton.Save
        | QMessageBox.StandardButton.Discard
        | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Save,
    )


def confirmar_descartar(widget: LibroWidget) -> bool:
    respuesta = preguntar_cambios_sin_guardar(widget)
    if respuesta == QMessageBox.StandardButton.Save:
        return widget.guardar_cambios()
    return respuesta == QMessageBox.StandardButton.Discard


class LibroWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ruta: Path | None = None
        self._ficha: dict = logica.ficha_vacia()
        self._guardado: tuple | None = None
        self._worker: LibroWorker | None = None
        self._campos: dict[str, QWidget] = {}
        self._checks: dict[str, QCheckBox] = {}

        raiz = QVBoxLayout(self)

        barra = QHBoxLayout()
        self.etiqueta_ruta = QLabel("Ficha nueva (sin guardar)")
        for texto, accion in (
            ("Abrir ficha…", self._abrir),
            ("Nueva", self._nueva),
            ("Guardar", self.guardar_cambios),
            ("Guardar como…", self._guardar_como),
        ):
            boton = QPushButton(texto)
            boton.clicked.connect(accion)
            barra.addWidget(boton)
        barra.addWidget(self.etiqueta_ruta, stretch=1)
        raiz.addLayout(barra)

        divisor = QSplitter()
        raiz.addWidget(divisor, stretch=1)

        # Ficha
        contenedor = QWidget()
        formulario = QFormLayout(contenedor)
        formulario.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for campo in logica.CAMPOS_FICHA:
            widget: QWidget
            if campo.tipo == "opciones":
                widget = QComboBox()
                widget.addItems(list(campo.opciones))
            elif campo.tipo == "parrafo":
                widget = QPlainTextEdit()
                widget.setFixedHeight(90)
            else:
                widget = QLineEdit()
                if campo.ayuda:
                    widget.setPlaceholderText(campo.ayuda)
            if campo.ayuda:
                widget.setToolTip(campo.ayuda)
            self._campos[campo.clave] = widget
            formulario.addRow(campo.etiqueta, widget)
        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        desplazable.setWidget(contenedor)
        self.pestanias = QTabWidget()
        self.pestanias.addTab(desplazable, "Ficha")
        self.listas: dict[str, ListaEditable] = {}
        for lista in logica.LISTAS:
            editor = ListaEditable(
                describir=self._describir(lista),
                editar=lambda entradas, indice, c=lista.clave: self._editar(c, entradas, indice),
                quitar=logica.quitar_termino if lista.clave in logica.CON_REMISIONES else None,
            )
            self.listas[lista.clave] = editor
            self.pestanias.addTab(editor, lista.titulo)
        divisor.addWidget(self.pestanias)

        # Piezas + generación
        derecha = QWidget()
        columna = QVBoxLayout(derecha)
        columna.addWidget(QLabel("Piezas, en el orden del libro:"))
        self.tabla = QTableWidget(0, len(logica.COLUMNAS_PIEZAS))
        self.tabla.setHorizontalHeaderLabels([t for _, t in logica.COLUMNAS_PIEZAS])
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setWordWrap(False)
        self.tabla.verticalHeader().setDefaultSectionSize(28)
        columna.addWidget(self.tabla, stretch=1)
        botones = QHBoxLayout()
        for texto, accion in (
            ("Agregar", self._agregar_pieza),
            ("Quitar", self._quitar_pieza),
            ("Subir", lambda: self._mover_pieza(-1)),
            ("Bajar", lambda: self._mover_pieza(1)),
            ("Elegir archivo…", self._elegir_archivo),
        ):
            boton = QPushButton(texto)
            boton.clicked.connect(accion)
            botones.addWidget(boton)
        columna.addLayout(botones)

        grupo = QGroupBox("Formatos a generar")
        cuadricula = QGridLayout(grupo)
        for i, formato in enumerate(FORMATOS_LIBRO_VALIDOS):
            check = QCheckBox(formato)
            check.setChecked(formato in _FORMATOS_POR_DEFECTO)
            self._checks[formato] = check
            cuadricula.addWidget(check, i // 4, i % 4)
        columna.addWidget(grupo)

        fila_salidas = QHBoxLayout()
        fila_salidas.addWidget(QLabel("Salidas:"))
        self.campo_salidas = QLineEdit()
        self.campo_salidas.setPlaceholderText("salidas (junto a la ficha)")
        fila_salidas.addWidget(self.campo_salidas, stretch=1)
        columna.addLayout(fila_salidas)

        acciones = QHBoxLayout()
        self.boton_revisar = QPushButton("Revisar ficha")
        self.boton_revisar.clicked.connect(self._revisar)
        self.boton_generar = QPushButton("Generar libro")
        self.boton_generar.clicked.connect(self._generar)
        acciones.addWidget(self.boton_revisar)
        acciones.addWidget(self.boton_generar)
        columna.addLayout(acciones)

        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        columna.addWidget(self.registro, stretch=1)
        divisor.addWidget(derecha)
        divisor.setSizes([420, 520])

        self._mostrar(self._ficha)

    # -- Estado ---------------------------------------------------------------

    def _valor(self, clave: str) -> str:
        widget = self._campos[clave]
        if isinstance(widget, QComboBox):
            return widget.currentText()
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText()
        return widget.text()

    def _filas(self) -> tuple[list[dict[str, str]], list[int | None]]:
        filas, origen = [], []
        for fila in range(self.tabla.rowCount()):
            valores = {}
            for columna, (clave, _) in enumerate(logica.COLUMNAS_PIEZAS):
                if clave == "tipo":
                    valores[clave] = self.tabla.cellWidget(fila, columna).currentText()
                else:
                    item = self.tabla.item(fila, columna)
                    valores[clave] = item.text() if item else ""
            filas.append(valores)
            primera = self.tabla.item(fila, 1)
            origen.append(primera.data(_ORIGEN) if primera else None)
        return filas, origen

    def ficha_actual(self) -> dict:
        filas, origen = self._filas()
        valores = {c.clave: self._valor(c.clave) for c in logica.CAMPOS_FICHA}
        listas = {clave: editor.entradas for clave, editor in self.listas.items()}
        return logica.aplicar_formulario(self._ficha, valores, filas, origen, listas)

    def _instantanea(self) -> tuple:
        filas, _ = self._filas()
        valores = tuple(self._valor(c.clave) for c in logica.CAMPOS_FICHA)
        listas = tuple(repr(editor.entradas) for editor in self.listas.values())
        return valores, tuple(tuple(f.values()) for f in filas), listas

    def hay_cambios_sin_guardar(self) -> bool:
        return self._instantanea() != self._guardado

    def marcar_guardado(self) -> None:
        self._guardado = self._instantanea()

    def esta_trabajando(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _mostrar(self, ficha: dict) -> None:
        self._ficha = ficha
        valores = logica.valores_de_ficha(ficha)
        for clave, widget in self._campos.items():
            if isinstance(widget, QComboBox):
                indice = widget.findText(valores[clave])
                widget.setCurrentIndex(max(indice, 0))
            elif isinstance(widget, QPlainTextEdit):
                widget.setPlainText(valores[clave])
            else:
                widget.setText(valores[clave])
        self.tabla.setRowCount(0)
        for indice, fila in enumerate(logica.filas_de_piezas(ficha)):
            self._insertar_fila(self.tabla.rowCount(), fila, indice)
        for clave, editor in self.listas.items():
            editor.poner(ficha.get(clave, []))
        self.marcar_guardado()

    # -- Listas ---------------------------------------------------------------

    @staticmethod
    def _describir(lista: logica.Lista) -> Callable[[list[dict]], list[str]]:
        if lista.clave == "referencias":
            return logica.descripciones_referencias
        return lambda entradas: [lista.describir(e) for e in entradas]

    def _editar(self, clave: str, entradas: list[dict], indice: int | None) -> list[dict] | None:
        """Abre el diálogo de la entrada `indice` (None = nueva) y devuelve la
        lista completa ya modificada, o None si se canceló."""
        actual = entradas[indice] if indice is not None else None
        otros = [
            e.get("termino", "")
            for i, e in enumerate(entradas)
            if clave in logica.CON_REMISIONES and i != indice
        ]
        nueva = self.abrir_dialogo(clave, actual, otros)
        if nueva is None:
            return None
        resultado = copy.deepcopy(entradas)
        if indice is None:
            resultado.append(nueva)
            return resultado
        if clave in logica.CON_REMISIONES:
            resultado = logica.renombrar_termino(resultado, actual["termino"], nueva["termino"])
        resultado[indice] = nueva
        return resultado

    def abrir_dialogo(self, clave: str, entrada: dict | None, otros: list[str]) -> dict | None:
        """Único punto que abre un diálogo modal (las pruebas lo sustituyen)."""
        lista = next(lst for lst in logica.LISTAS if lst.clave == clave)
        modelo = None
        if entrada is not None:
            try:
                modelo = lista.modelo(**entrada)
            except (ValidationError, TypeError) as error:
                QMessageBox.warning(
                    self, "jats-pub", f"La entrada no valida y se abre vacía:\n{error}"
                )
        dialogos = {
            "autores": (AutorDialog, "autor"),
            "siglas": (SiglaDialog, "sigla"),
            "referencias": (ReferenciaDialog, "referencia"),
            "financiamiento": (FinanciadorDialog, "financiador"),
        }
        if clave in logica.CON_REMISIONES:
            clase = GlosarioDialog if clave == "glosario" else IndiceDialog
            dialogo = clase(modelo, otros_terminos=otros, parent=self)
            obtener = dialogo.entrada
        else:
            clase, metodo = dialogos[clave]
            dialogo = clase(modelo, parent=self)
            obtener = getattr(dialogo, metodo)
        if not dialogo.exec():
            return None
        return logica.entrada_a_dict(obtener())

    def _insertar_fila(self, posicion: int, fila: dict[str, str], origen: int | None) -> None:
        self.tabla.insertRow(posicion)
        for columna, (clave, _) in enumerate(logica.COLUMNAS_PIEZAS):
            if clave == "tipo":
                combo = QComboBox()
                combo.addItems(list(logica.TIPOS_PIEZA))
                combo.setCurrentIndex(max(combo.findText(fila.get("tipo", "")), 0))
                self.tabla.setCellWidget(posicion, columna, combo)
            else:
                item = QTableWidgetItem(fila.get(clave, ""))
                if clave == "titulo":
                    item.setData(_ORIGEN, origen)
                self.tabla.setItem(posicion, columna, item)

    # -- Piezas ---------------------------------------------------------------

    def _agregar_pieza(self) -> None:
        actual = self.tabla.currentRow()
        posicion = actual + 1 if actual >= 0 else self.tabla.rowCount()
        self._insertar_fila(posicion, {"tipo": "capitulo"}, None)
        self.tabla.selectRow(posicion)

    def _quitar_pieza(self) -> None:
        fila = self.tabla.currentRow()
        if fila >= 0:
            self.tabla.removeRow(fila)

    def _mover_pieza(self, paso: int) -> None:
        fila = self.tabla.currentRow()
        destino = fila + paso
        if fila < 0 or not 0 <= destino < self.tabla.rowCount():
            return
        filas, origen = self._filas()
        self.tabla.removeRow(fila)
        self._insertar_fila(destino, filas[fila], origen[fila])
        self.tabla.selectRow(destino)

    def _elegir_archivo(self) -> None:
        fila = self.tabla.currentRow()
        if fila < 0:
            return
        base = str(self.ruta.parent) if self.ruta else ""
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Archivo de la pieza", base, "Texto (*.md *.qmd *.docx)"
        )
        if not ruta:
            return
        if self.ruta:
            try:
                ruta = Path(ruta).relative_to(self.ruta.parent).as_posix()
            except ValueError:
                pass
        self.tabla.setItem(fila, 2, QTableWidgetItem(str(ruta)))

    # -- Archivo --------------------------------------------------------------

    def cargar(self, ruta: Path) -> bool:
        try:
            ficha = logica.leer_ficha(ruta)
        except logica.FichaInvalida as error:
            QMessageBox.warning(self, "jats-pub", str(error))
            return False
        self.ruta = ruta
        self.etiqueta_ruta.setText(str(ruta))
        if not self.campo_salidas.text():
            self.campo_salidas.setText(str(ruta.parent / "salidas"))
        self._mostrar(ficha)
        self.registro.clear()
        return True

    def _abrir(self) -> None:
        if self.hay_cambios_sin_guardar() and not confirmar_descartar(self):
            return
        ruta, _ = QFileDialog.getOpenFileName(self, "Ficha del libro", "", "YAML (*.yaml *.yml)")
        if ruta:
            self.cargar(Path(ruta))

    def _nueva(self) -> None:
        if self.hay_cambios_sin_guardar() and not confirmar_descartar(self):
            return
        self.ruta = None
        self.etiqueta_ruta.setText("Ficha nueva (sin guardar)")
        self._mostrar(logica.ficha_vacia())

    def guardar_en(self, ruta: Path) -> bool:
        try:
            ficha = self.ficha_actual()
            logica.guardar_ficha(ficha, ruta)
        except logica.FichaInvalida as error:
            QMessageBox.warning(self, "jats-pub", str(error))
            return False
        self.ruta = ruta
        self.etiqueta_ruta.setText(str(ruta))
        self._ficha = ficha
        self.marcar_guardado()
        return True

    def guardar_cambios(self) -> bool:
        if self.ruta is None:
            return self._guardar_como()
        return self.guardar_en(self.ruta)

    def _guardar_como(self) -> bool:
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar ficha", "libro.yaml", "YAML (*.yaml)")
        return bool(ruta) and self.guardar_en(Path(ruta))

    # -- Revisar y generar ------------------------------------------------------

    def _revisar(self) -> None:
        self.registro.clear()
        try:
            ficha = self.ficha_actual()
        except logica.FichaInvalida as error:
            self.registro.appendPlainText(str(error))
            return
        carpeta = self.ruta.parent if self.ruta else None
        for linea in logica.informe_revision(ficha, carpeta):
            self.registro.appendPlainText(linea)

    def formatos_marcados(self) -> tuple[str, ...]:
        return tuple(f for f in FORMATOS_LIBRO_VALIDOS if self._checks[f].isChecked())

    def _generar(self) -> None:
        formatos = self.formatos_marcados()
        if not formatos:
            QMessageBox.warning(self, "jats-pub", "Selecciona al menos un formato.")
            return
        # Se compone lo que está en disco: primero se guarda lo editado.
        if (self.ruta is None or self.hay_cambios_sin_guardar()) and not self.guardar_cambios():
            return
        salidas = Path(self.campo_salidas.text() or self.ruta.parent / "salidas")
        self.registro.clear()
        self.registro.appendPlainText(f"Generando {', '.join(formatos)}…")
        self.boton_generar.setEnabled(False)
        self._worker = LibroWorker(self.ruta, salidas, formatos)
        self._worker.terminado.connect(self._on_terminado)
        self._worker.fallo.connect(
            lambda mensaje: self.registro.appendPlainText(f"[error] {mensaje}")
        )
        self._worker.finished.connect(lambda: self.boton_generar.setEnabled(True))
        self._worker.start()

    def _on_terminado(self, resultado) -> None:
        for linea in lineas_reporte_libro(resultado):
            self.registro.appendPlainText(linea)
        estado = "con problemas" if hubo_fallo_libro(resultado) else "sin problemas"
        self.registro.appendPlainText(f"\nLibro terminado, {estado}.")
