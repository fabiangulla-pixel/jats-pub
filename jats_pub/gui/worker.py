"""Corre el pipeline en un QThread aparte para no congelar la ventana: un
articulo real (Quarto + veraPDF + validacion CrossRef/DOAJ) tarda varios
segundos, y correrlo en el hilo principal de Qt congela la GUI completa (ver
feedback_congelamiento_tkinter en la memoria del proyecto: el mismo problema
se repite en cualquier toolkit de GUI si el trabajo pesado corre en el hilo
de la interfaz, no es especifico de Tkinter).

El worker no toca ningun widget directamente: solo emite senales con datos
inmutables (ResultadoPipeline o un mensaje de error), y es la ventana quien
actualiza la UI al recibirlas -- la unica forma segura de cruzar de un
QThread al hilo principal en Qt.
"""

from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from jats_pub.pipeline import ResultadoPipeline, procesar_articulo


class PipelineWorker(QThread):
    terminado = Signal(object)  # ResultadoPipeline
    fallo = Signal(str)

    def __init__(
        self,
        docx: Path,
        metadatos: Path,
        salidas: Path,
        formatos: tuple[str, ...],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._docx = docx
        self._metadatos = metadatos
        self._salidas = salidas
        self._formatos = formatos

    def run(self) -> None:
        try:
            resultado: ResultadoPipeline = procesar_articulo(
                self._docx, self._metadatos, self._salidas, formatos=self._formatos
            )
        except Exception as error:  # se reporta en la GUI, no se propaga al hilo Qt
            self.fallo.emit(str(error))
            return
        self.terminado.emit(resultado)


class LibroWorker(QThread):
    """Igual que PipelineWorker, para `procesar_libro`: componer un libro con
    Quarto tarda de segundos a minutos (la primera vez TinyTeX baja paquetes)."""

    terminado = Signal(object)  # ResultadoLibro
    fallo = Signal(str)

    def __init__(
        self,
        ficha: Path,
        salidas: Path,
        formatos: tuple[str, ...],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._ficha = ficha
        self._salidas = salidas
        self._formatos = formatos

    def run(self) -> None:
        from jats_pub.libros.pipeline_libro import procesar_libro

        try:
            resultado = procesar_libro(self._ficha, self._salidas, formatos=self._formatos)
        except Exception as error:  # se reporta en la GUI, no se propaga al hilo Qt
            self.fallo.emit(str(error))
            return
        self.terminado.emit(resultado)
