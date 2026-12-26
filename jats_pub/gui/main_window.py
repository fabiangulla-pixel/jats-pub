"""Ventana principal de jats-pub: pestania "Metadatos" (formulario real,
sin tocar YAML a mano), pestania "Procesar" (elegir formatos de salida,
correr el pipeline y ver el mismo reporte de validaciones que la CLI via
jats_pub.reporte, para no duplicar la logica de que cuenta como fallo) y
pestania "Auditar JATS" (auditor sobre cualquier XML JATS) y pestania
"Libro" (ficha, piezas y generacion de libros: jats_pub/gui/libro_widget.py).

El YAML sigue siendo el formato de interchange (el formulario lo lee/escribe
con los mismos modelos pydantic que metadatos.py), asi que se puede seguir
editando a mano o generando por script sin perder compatibilidad.
"""

from pathlib import Path

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from jats_pub.gui import formulario_metadatos as _formulario
from jats_pub.gui import libro_widget as _libro
from jats_pub.gui.auditoria_widget import AuditoriaWidget
from jats_pub.gui.formulario_metadatos import MetadatosFormWidget
from jats_pub.gui.logica import formatos_seleccionados, validar_entradas
from jats_pub.gui.worker import PipelineWorker
from jats_pub.pipeline import FORMATOS_VALIDOS, ResultadoPipeline
from jats_pub.reporte import hubo_fallo, lineas_reporte

_FORMATOS_POR_DEFECTO = {"jats", "pdf", "html"}


def _fila_archivo(etiqueta: str, filtro: str, on_examinar) -> tuple[QWidget, QLineEdit]:
    fila = QWidget()
    layout = QHBoxLayout(fila)
    layout.setContentsMargins(0, 0, 0, 0)
    campo = QLineEdit()
    boton = QPushButton("Examinar...")
    boton.clicked.connect(lambda: on_examinar(campo, filtro))
    layout.addWidget(QLabel(etiqueta))
    layout.addWidget(campo, stretch=1)
    layout.addWidget(boton)
    return fila, campo


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("jats-pub")
        self.resize(820, 680)

        self._worker: PipelineWorker | None = None
        self._checks: dict[str, QCheckBox] = {}

        pestanias = QTabWidget()
        self.setCentralWidget(pestanias)

        self.formulario_metadatos = MetadatosFormWidget()
        self.formulario_metadatos.metadatos_guardados.connect(self._usar_metadatos_del_formulario)
        pestanias.addTab(self.formulario_metadatos, "Metadatos")

        pestania_procesar = QWidget()
        pestanias.addTab(pestania_procesar, "Procesar")
        self._pestanias = pestanias
        layout = QVBoxLayout(pestania_procesar)

        fila_docx, self.campo_docx = _fila_archivo(
            "Articulo (.docx):", "Word (*.docx)", self._examinar_archivo
        )
        fila_metadatos, self.campo_metadatos = _fila_archivo(
            "Metadatos (.yaml):", "YAML (*.yaml *.yml)", self._examinar_archivo
        )
        fila_salidas, self.campo_salidas = _fila_archivo(
            "Carpeta de salidas:", "", self._examinar_carpeta
        )
        self.campo_salidas.setText("salidas")
        layout.addWidget(fila_docx)
        layout.addWidget(fila_metadatos)
        layout.addWidget(fila_salidas)

        grupo_formatos = QGroupBox("Formatos a generar")
        cuadricula = QGridLayout(grupo_formatos)
        for i, formato in enumerate(FORMATOS_VALIDOS):
            check = QCheckBox(formato)
            check.setChecked(formato in _FORMATOS_POR_DEFECTO)
            self._checks[formato] = check
            cuadricula.addWidget(check, i // 3, i % 3)
        layout.addWidget(grupo_formatos)

        self.boton_procesar = QPushButton("Procesar")
        self.boton_procesar.clicked.connect(self._procesar)
        layout.addWidget(self.boton_procesar)

        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        layout.addWidget(self.registro, stretch=1)

        self.auditoria = AuditoriaWidget()
        pestanias.addTab(self.auditoria, "Auditar JATS")

        self.libro = _libro.LibroWidget()
        pestanias.addTab(self.libro, "Libro")

    def closeEvent(self, evento: QCloseEvent) -> None:  # noqa: N802 (API de Qt)
        """Antes de cerrar: avisa si quedaron metadatos sin guardar
        (gbpublisher 0.0.488 agrego el mismo aviso: los cambios se perdian
        sin decir nada) y si hay un proceso corriendo.
        """
        if (self._worker is not None and self._worker.isRunning()) or self.libro.esta_trabajando():
            respuesta = QMessageBox.question(
                self,
                "jats-pub",
                "Hay un proceso en curso. Si cierras ahora se pierde su resultado.\n"
                "¿Cerrar de todos modos?",
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                evento.ignore()
                return
        if (
            self.formulario_metadatos.hay_cambios_sin_guardar()
            and not _formulario.confirmar_descartar(self.formulario_metadatos)
        ):
            evento.ignore()
            return
        if self.libro.hay_cambios_sin_guardar() and not _libro.confirmar_descartar(self.libro):
            evento.ignore()
            return
        evento.accept()

    def _usar_metadatos_del_formulario(self, ruta: Path) -> None:
        self.campo_metadatos.setText(str(ruta))
        self._pestanias.setCurrentIndex(1)

    def _examinar_archivo(self, campo: QLineEdit, filtro: str) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Seleccionar archivo", "", filtro or "*")
        if ruta:
            campo.setText(ruta)

    def _examinar_carpeta(self, campo: QLineEdit, _filtro: str) -> None:
        ruta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta")
        if ruta:
            campo.setText(ruta)

    def _formatos_marcados(self) -> dict[str, bool]:
        return {formato: check.isChecked() for formato, check in self._checks.items()}

    def _procesar(self) -> None:
        docx = self.campo_docx.text()
        metadatos = self.campo_metadatos.text()

        error = validar_entradas(docx, metadatos)
        if error is not None:
            QMessageBox.warning(self, "jats-pub", error)
            return

        formatos = formatos_seleccionados(self._formatos_marcados())
        if not formatos:
            QMessageBox.warning(self, "jats-pub", "Selecciona al menos un formato de salida.")
            return

        salidas = Path(self.campo_salidas.text() or "salidas")
        self.registro.clear()
        self.registro.appendPlainText(f"Procesando {Path(docx).name}...")
        self.boton_procesar.setEnabled(False)

        self._worker = PipelineWorker(Path(docx), Path(metadatos), salidas, formatos)
        self._worker.terminado.connect(self._on_terminado)
        self._worker.fallo.connect(self._on_fallo)
        self._worker.finished.connect(lambda: self.boton_procesar.setEnabled(True))
        self._worker.start()

    def _on_terminado(self, resultado: ResultadoPipeline) -> None:
        for linea in lineas_reporte(resultado):
            self.registro.appendPlainText(linea)
        estado = "con problemas bloqueantes" if hubo_fallo(resultado) else "sin problemas"
        self.registro.appendPlainText(f"\nProceso terminado, {estado}.")

    def _on_fallo(self, mensaje: str) -> None:
        self.registro.appendPlainText(f"[error] {mensaje}")
