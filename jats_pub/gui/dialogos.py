"""Dialogos modales para agregar/editar un Autor o una Referencia dentro del
formulario de metadatos. Cada uno valida contra el modelo pydantic real al
aceptar, para no dejar entrar un ORCID mal formado o un anio no numerico a
las tablas del formulario.
"""

from pydantic import ValidationError
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.referencia import Referencia


class AutorDialog(QDialog):
    def __init__(self, autor: Autor | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Autor")

        self.campo_nombre = QLineEdit()
        self.campo_apellido = QLineEdit()
        self.campo_orcid = QLineEdit()
        self.campo_orcid.setPlaceholderText("0000-0000-0000-0000")
        self.campo_afiliacion = QLineEdit()
        self.campo_email = QLineEdit()
        self.combo_rol = QComboBox()
        for rol in RolContribuyente:
            self.combo_rol.addItem(rol.value, rol)

        formulario = QFormLayout()
        formulario.addRow("Nombre:", self.campo_nombre)
        formulario.addRow("Apellido:", self.campo_apellido)
        formulario.addRow("ORCID:", self.campo_orcid)
        formulario.addRow("Afiliacion:", self.campo_afiliacion)
        formulario.addRow("Email:", self.campo_email)
        formulario.addRow("Rol:", self.combo_rol)

        self.etiqueta_error = QLabel()
        self.etiqueta_error.setStyleSheet("color: red;")
        self.etiqueta_error.setWordWrap(True)
        self.etiqueta_error.hide()

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self._intentar_aceptar)
        botones.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(formulario)
        layout.addWidget(self.etiqueta_error)
        layout.addWidget(botones)

        if autor is not None:
            self.campo_nombre.setText(autor.nombre)
            self.campo_apellido.setText(autor.apellido)
            self.campo_orcid.setText(autor.orcid or "")
            self.campo_afiliacion.setText(autor.afiliacion or "")
            self.campo_email.setText(autor.email or "")
            indice = self.combo_rol.findData(autor.rol)
            if indice >= 0:
                self.combo_rol.setCurrentIndex(indice)

        self._autor: Autor | None = None

    def _intentar_aceptar(self) -> None:
        try:
            self._autor = Autor(
                nombre=self.campo_nombre.text().strip(),
                apellido=self.campo_apellido.text().strip(),
                orcid=self.campo_orcid.text().strip() or None,
                afiliacion=self.campo_afiliacion.text().strip() or None,
                email=self.campo_email.text().strip() or None,
                rol=self.combo_rol.currentData(),
            )
        except ValidationError as error:
            self.etiqueta_error.setText(str(error))
            self.etiqueta_error.show()
            return
        self.accept()

    def autor(self) -> Autor:
        assert self._autor is not None
        return self._autor


class ReferenciaDialog(QDialog):
    def __init__(self, referencia: Referencia | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Referencia")

        self.campo_autores = QLineEdit()
        self.campo_titulo = QLineEdit()
        self.campo_anio = QSpinBox()
        self.campo_anio.setRange(1500, 2100)
        self.campo_anio.setValue(2024)
        self.campo_fuente = QLineEdit()
        self.campo_doi = QLineEdit()
        self.campo_url = QLineEdit()
        self.campo_volumen = QLineEdit()
        self.campo_numero = QLineEdit()
        self.campo_paginas = QLineEdit()

        formulario = QFormLayout()
        formulario.addRow("Autores:", self.campo_autores)
        formulario.addRow("Titulo:", self.campo_titulo)
        formulario.addRow("Anio:", self.campo_anio)
        formulario.addRow("Fuente:", self.campo_fuente)
        formulario.addRow("DOI:", self.campo_doi)
        formulario.addRow("URL:", self.campo_url)
        formulario.addRow("Volumen:", self.campo_volumen)
        formulario.addRow("Numero:", self.campo_numero)
        formulario.addRow("Paginas:", self.campo_paginas)

        self.etiqueta_error = QLabel()
        self.etiqueta_error.setStyleSheet("color: red;")
        self.etiqueta_error.setWordWrap(True)
        self.etiqueta_error.hide()

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self._intentar_aceptar)
        botones.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(formulario)
        layout.addWidget(self.etiqueta_error)
        layout.addWidget(botones)

        if referencia is not None:
            self.campo_autores.setText(referencia.autores)
            self.campo_titulo.setText(referencia.titulo)
            self.campo_anio.setValue(referencia.anio)
            self.campo_fuente.setText(referencia.fuente)
            self.campo_doi.setText(referencia.doi or "")
            self.campo_url.setText(referencia.url or "")
            self.campo_volumen.setText(referencia.volumen or "")
            self.campo_numero.setText(referencia.numero or "")
            self.campo_paginas.setText(referencia.paginas or "")

        self._referencia: Referencia | None = None

    def _intentar_aceptar(self) -> None:
        try:
            self._referencia = Referencia(
                autores=self.campo_autores.text().strip(),
                titulo=self.campo_titulo.text().strip(),
                anio=self.campo_anio.value(),
                fuente=self.campo_fuente.text().strip(),
                doi=self.campo_doi.text().strip() or None,
                url=self.campo_url.text().strip() or None,
                volumen=self.campo_volumen.text().strip() or None,
                numero=self.campo_numero.text().strip() or None,
                paginas=self.campo_paginas.text().strip() or None,
            )
        except ValidationError as error:
            self.etiqueta_error.setText(str(error))
            self.etiqueta_error.show()
            return
        self.accept()

    def referencia(self) -> Referencia:
        assert self._referencia is not None
        return self._referencia
