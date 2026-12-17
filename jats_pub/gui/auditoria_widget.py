"""Pestania "Auditar JATS": elegir uno o varios XML (o una carpeta), correr
el auditor en un hilo aparte y guardar el informe en HTML para enviarlo a la
revista. Sirve para JATS de cualquier origen, no solo el que genera jats-pub.
"""

from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jats_pub.auditor import (
    InformeAuditoria,
    auditar_archivo,
    informe_html,
    informe_json,
    lineas_informe,
)


def rutas_a_auditar(rutas: list[Path]) -> list[Path]:
    """Expande carpetas a sus .xml (orden alfabetico) y descarta duplicados."""
    archivos: list[Path] = []
    for ruta in rutas:
        candidatos = sorted(ruta.glob("*.xml")) if ruta.is_dir() else [ruta]
        for candidato in candidatos:
            if candidato not in archivos:
                archivos.append(candidato)
    return archivos


class AuditoriaWorker(QThread):
    terminado = Signal(list)
    fallo = Signal(str)

    def __init__(self, archivos: list[Path], verificar_imagenes: bool) -> None:
        super().__init__()
        self._archivos = archivos
        self._verificar_imagenes = verificar_imagenes

    def run(self) -> None:
        try:
            informes = [
                auditar_archivo(a, verificar_imagenes=self._verificar_imagenes)
                for a in self._archivos
            ]
        except Exception as error:  # el hilo no debe morir en silencio
            self.fallo.emit(f"{type(error).__name__}: {error}")
            return
        self.terminado.emit(informes)


class AuditoriaWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._archivos: list[Path] = []
        self._informes: list[InformeAuditoria] = []
        self._worker: AuditoriaWorker | None = None

        layout = QVBoxLayout(self)
        explicacion = QLabel(
            "Audita cualquier XML JATS (el de jats-pub, el de OJS o el de un proveedor): "
            "codificación, esquema, identificadores, coherencia, metadatos mínimos y "
            "accesibilidad. Cada hallazgo dice por qué importa y qué hacer."
        )
        explicacion.setWordWrap(True)
        layout.addWidget(explicacion)

        barra = QHBoxLayout()
        boton_archivos = QPushButton("Elegir XML...")
        boton_archivos.clicked.connect(self._elegir_archivos)
        boton_carpeta = QPushButton("Elegir carpeta...")
        boton_carpeta.clicked.connect(self._elegir_carpeta)
        self.check_imagenes = QCheckBox("Comprobar imágenes")
        self.check_imagenes.setChecked(True)
        barra.addWidget(boton_archivos)
        barra.addWidget(boton_carpeta)
        barra.addWidget(self.check_imagenes)
        barra.addStretch(1)
        layout.addLayout(barra)

        self.etiqueta_seleccion = QLabel("Ningún archivo elegido.")
        layout.addWidget(self.etiqueta_seleccion)

        acciones = QHBoxLayout()
        self.boton_auditar = QPushButton("Auditar")
        self.boton_auditar.clicked.connect(self.auditar)
        self.boton_guardar = QPushButton("Guardar informe HTML...")
        self.boton_guardar.clicked.connect(self._guardar_html)
        self.boton_guardar.setEnabled(False)
        acciones.addWidget(self.boton_auditar)
        acciones.addWidget(self.boton_guardar)
        acciones.addStretch(1)
        layout.addLayout(acciones)

        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        layout.addWidget(self.registro, stretch=1)

    def fijar_rutas(self, rutas: list[Path]) -> None:
        self._archivos = rutas_a_auditar(rutas)
        if not self._archivos:
            self.etiqueta_seleccion.setText("No hay archivos .xml en lo elegido.")
        elif len(self._archivos) == 1:
            self.etiqueta_seleccion.setText(str(self._archivos[0]))
        else:
            self.etiqueta_seleccion.setText(f"{len(self._archivos)} archivos XML elegidos.")

    def _elegir_archivos(self) -> None:
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elegir XML JATS", "", "XML (*.xml)")
        if rutas:
            self.fijar_rutas([Path(r) for r in rutas])

    def _elegir_carpeta(self) -> None:
        ruta = QFileDialog.getExistingDirectory(self, "Elegir carpeta con XML JATS")
        if ruta:
            self.fijar_rutas([Path(ruta)])

    def auditar(self) -> None:
        if not self._archivos:
            QMessageBox.warning(self, "jats-pub", "Elige primero uno o más archivos XML.")
            return
        self.registro.clear()
        self.registro.appendPlainText(f"Auditando {len(self._archivos)} archivo(s)...")
        self.boton_auditar.setEnabled(False)
        self.boton_guardar.setEnabled(False)
        self._worker = AuditoriaWorker(self._archivos, self.check_imagenes.isChecked())
        self._worker.terminado.connect(self.mostrar_informes)
        self._worker.fallo.connect(lambda m: self.registro.appendPlainText(f"[error] {m}"))
        self._worker.finished.connect(lambda: self.boton_auditar.setEnabled(True))
        self._worker.start()

    def mostrar_informes(self, informes: list[InformeAuditoria]) -> None:
        self._informes = informes
        self.registro.clear()
        for informe in informes:
            for linea in lineas_informe(informe):
                self.registro.appendPlainText(linea)
            self.registro.appendPlainText("")
        aptos = sum(1 for i in informes if i.apto)
        self.registro.appendPlainText(f"{aptos}/{len(informes)} archivo(s) aptos para depósito.")
        self.boton_guardar.setEnabled(bool(informes))

    def guardar_informe(self, ruta: Path) -> None:
        if ruta.suffix.lower() == ".json":
            ruta.write_text(informe_json(self._informes), encoding="utf-8")
        else:
            ruta.write_text(informe_html(self._informes), encoding="utf-8")

    def _guardar_html(self) -> None:
        if not self._informes:
            return
        sugerido = (
            self._archivos[0].with_name(self._archivos[0].stem + "_auditoria.html")
            if self._archivos
            else Path("auditoria.html")
        )
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar informe", str(sugerido), "HTML (*.html);;JSON (*.json)"
        )
        if ruta:
            self.guardar_informe(Path(ruta))
            self.registro.appendPlainText(f"Informe guardado en {ruta}")
