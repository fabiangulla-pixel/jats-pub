"""Formulario de metadatos: revista + articulo + autores + referencias, sin
tocar YAML a mano. Reemplaza directo al formulario equivalente de gbpublisher
(ver project_jats_pub en memoria) manteniendo el YAML como formato de
interchange -- se puede seguir editando a mano o generando por script, el
formulario solo lo lee/escribe con los mismos modelos pydantic que ya usa
metadatos.py.
"""

from pathlib import Path

import yaml
from pydantic import ValidationError
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from jats_pub.gui.dialogos import AutorDialog, FinanciadorDialog, ReferenciaDialog
from jats_pub.gui.formulario_logica import (
    CampoRequerido,
    FechaInvalida,
    construir_articulo,
    construir_revista,
)
from jats_pub.licencias import licencias_disponibles
from jats_pub.modelos.articulo import Articulo, TipoArticulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista


def preguntar_cambios_sin_guardar(padre: QWidget) -> QMessageBox.StandardButton:
    """Guardar / Descartar / Cancelar. Funcion aparte para poder sustituirla
    en las pruebas (offscreen no hay quien pulse el boton).
    """
    return QMessageBox.question(
        padre,
        "jats-pub",
        "Hay cambios sin guardar en los metadatos.\n¿Quieres guardarlos?",
        QMessageBox.StandardButton.Save
        | QMessageBox.StandardButton.Discard
        | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Save,
    )


def confirmar_descartar(formulario: "MetadatosFormWidget") -> bool:
    """True si se puede seguir: se guardo o se eligio descartar."""
    respuesta = preguntar_cambios_sin_guardar(formulario)
    if respuesta == QMessageBox.StandardButton.Save:
        return formulario.guardar_cambios()
    return respuesta == QMessageBox.StandardButton.Discard


def _fila(etiqueta: str, campo: QWidget) -> QWidget:
    fila = QWidget()
    layout = QHBoxLayout(fila)
    layout.setContentsMargins(0, 0, 0, 0)
    rotulo = QLabel(etiqueta)
    rotulo.setMinimumWidth(140)
    layout.addWidget(rotulo)
    layout.addWidget(campo, stretch=1)
    return fila


class MetadatosFormWidget(QWidget):
    metadatos_guardados = Signal(Path)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._autores: list[Autor] = []
        self._referencias: list[Referencia] = []
        self._financiadores: list[Financiador] = []
        self._ultima_ruta: Path | None = None

        contenedor = QVBoxLayout(self)

        barra_archivo = QHBoxLayout()
        boton_cargar = QPushButton("Cargar YAML...")
        boton_cargar.clicked.connect(self._cargar_yaml)
        boton_guardar = QPushButton("Guardar YAML...")
        boton_guardar.clicked.connect(self._guardar_yaml)
        boton_usar = QPushButton("Guardar y usar en Procesar")
        boton_usar.clicked.connect(self._guardar_y_emitir)
        barra_archivo.addWidget(boton_cargar)
        barra_archivo.addWidget(boton_guardar)
        barra_archivo.addWidget(boton_usar)
        barra_archivo.addStretch(1)
        contenedor.addLayout(barra_archivo)

        area = QScrollArea()
        area.setWidgetResizable(True)
        contenido = QWidget()
        area.setWidget(contenido)
        layout = QVBoxLayout(contenido)
        contenedor.addWidget(area, stretch=1)

        layout.addWidget(self._grupo_revista())
        layout.addWidget(self._grupo_articulo())
        layout.addWidget(self._grupo_autores())
        layout.addWidget(self._grupo_financiamiento())
        layout.addWidget(self._grupo_referencias())

        # Estado de referencia para saber si hay cambios sin guardar: se
        # compara una instantanea de todos los campos en vez de escuchar
        # cada senial (un campo nuevo sin conectar quedaria fuera del aviso).
        self._instantanea_guardada = self._instantanea()

    # -- Revista ----------------------------------------------------------

    def _grupo_revista(self) -> QGroupBox:
        grupo = QGroupBox("Revista")
        layout = QVBoxLayout(grupo)

        self.r_nombre = QLineEdit()
        self.r_abreviatura = QLineEdit()
        self.r_abreviatura.setPlaceholderText("abreviatura ISO 4, ej. Acta Colomb. Psicol.")
        self.r_issn_impreso = QLineEdit()
        self.r_issn_electronico = QLineEdit()
        self.r_editor_jefe = QLineEdit()
        self.r_email = QLineEdit()
        self.r_institucion_editora = QLineEdit()
        self.r_licencia = QComboBox()
        self.r_licencia.setEditable(True)
        self.r_licencia.addItems(licencias_disponibles())
        self.r_url = QLineEdit()
        self.r_idioma = QLineEdit()
        self.r_idioma.setText("es")
        self.r_depositante_nombre = QLineEdit()
        self.r_depositante_email = QLineEdit()
        self.r_registrante = QLineEdit()

        for etiqueta, campo in [
            ("Nombre:*", self.r_nombre),
            ("Abreviatura:", self.r_abreviatura),
            ("ISSN impreso:", self.r_issn_impreso),
            ("ISSN electronico:", self.r_issn_electronico),
            ("Editor jefe:", self.r_editor_jefe),
            ("Email:", self.r_email),
            ("Institucion editora:*", self.r_institucion_editora),
            ("Licencia:", self.r_licencia),
            ("URL:", self.r_url),
            ("Idioma:", self.r_idioma),
            ("Depositante (nombre):", self.r_depositante_nombre),
            ("Depositante (email):", self.r_depositante_email),
            ("Registrante:", self.r_registrante),
        ]:
            layout.addWidget(_fila(etiqueta, campo))

        return grupo

    def _campos_revista(self) -> dict[str, str]:
        return {
            "nombre": self.r_nombre.text(),
            "abreviatura": self.r_abreviatura.text(),
            "issn_impreso": self.r_issn_impreso.text(),
            "issn_electronico": self.r_issn_electronico.text(),
            "editor_jefe": self.r_editor_jefe.text(),
            "email": self.r_email.text(),
            "institucion_editora": self.r_institucion_editora.text(),
            "licencia": self.r_licencia.currentText(),
            "url": self.r_url.text(),
            "idioma": self.r_idioma.text(),
            "depositante_nombre": self.r_depositante_nombre.text(),
            "depositante_email": self.r_depositante_email.text(),
            "registrante": self.r_registrante.text(),
        }

    def _volcar_revista(self, revista: Revista) -> None:
        self.r_nombre.setText(revista.nombre)
        self.r_abreviatura.setText(revista.abreviatura or "")
        self.r_issn_impreso.setText(revista.issn_impreso or "")
        self.r_issn_electronico.setText(revista.issn_electronico or "")
        self.r_editor_jefe.setText(revista.editor_jefe or "")
        self.r_email.setText(revista.email or "")
        self.r_institucion_editora.setText(revista.institucion_editora)
        self.r_licencia.setCurrentText(revista.licencia)
        self.r_url.setText(revista.url or "")
        self.r_idioma.setText(revista.idioma)
        self.r_depositante_nombre.setText(revista.depositante_nombre or "")
        self.r_depositante_email.setText(revista.depositante_email or "")
        self.r_registrante.setText(revista.registrante or "")

    # -- Articulo -----------------------------------------------------------

    def _grupo_articulo(self) -> QGroupBox:
        grupo = QGroupBox("Articulo")
        layout = QVBoxLayout(grupo)

        self.a_titulo = QLineEdit()
        self.a_subtitulo = QLineEdit()
        self.a_titulo_en = QLineEdit()
        self.a_tipo = QComboBox()
        for tipo in TipoArticulo:
            self.a_tipo.addItem(tipo.value, tipo)
        self.a_resumen_es = QPlainTextEdit()
        self.a_resumen_es.setFixedHeight(80)
        self.a_resumen_en = QPlainTextEdit()
        self.a_resumen_en.setFixedHeight(80)
        self.a_palabras_es = QLineEdit()
        self.a_palabras_es.setPlaceholderText("separadas por coma")
        self.a_palabras_en = QLineEdit()
        self.a_palabras_en.setPlaceholderText("separadas por coma")
        self.a_doi = QLineEdit()
        self.a_url = QLineEdit()
        self.a_fecha_publicacion = QLineEdit()
        self.a_fecha_publicacion.setPlaceholderText("AAAA-MM-DD")
        self.a_volumen = QLineEdit()
        self.a_numero = QLineEdit()
        self.a_primera_pagina = QLineEdit()
        self.a_ultima_pagina = QLineEdit()
        self.a_fecha_recepcion = QLineEdit()
        self.a_fecha_recepcion.setPlaceholderText("AAAA-MM-DD")
        self.a_fecha_aceptacion = QLineEdit()
        self.a_fecha_aceptacion.setPlaceholderText("AAAA-MM-DD")
        self.a_conflicto_intereses = QPlainTextEdit()
        self.a_conflicto_intereses.setFixedHeight(50)

        for etiqueta, campo in [
            ("Titulo:*", self.a_titulo),
            ("Subtitulo:", self.a_subtitulo),
            ("Titulo (EN):", self.a_titulo_en),
            ("Tipo:", self.a_tipo),
            ("Resumen (ES):*", self.a_resumen_es),
            ("Resumen (EN):", self.a_resumen_en),
            ("Palabras clave (ES):", self.a_palabras_es),
            ("Palabras clave (EN):", self.a_palabras_en),
            ("DOI:", self.a_doi),
            ("URL:", self.a_url),
            ("Fecha publicacion:", self.a_fecha_publicacion),
            ("Volumen:", self.a_volumen),
            ("Numero:", self.a_numero),
            ("Primera pagina:", self.a_primera_pagina),
            ("Ultima pagina:", self.a_ultima_pagina),
            ("Fecha recepcion:", self.a_fecha_recepcion),
            ("Fecha aceptacion:", self.a_fecha_aceptacion),
            ("Conflicto de intereses:", self.a_conflicto_intereses),
        ]:
            layout.addWidget(_fila(etiqueta, campo))

        return grupo

    def _campos_articulo(self) -> dict[str, str]:
        return {
            "titulo": self.a_titulo.text(),
            "subtitulo": self.a_subtitulo.text(),
            "titulo_en": self.a_titulo_en.text(),
            "conflicto_intereses": self.a_conflicto_intereses.toPlainText(),
            "resumen_es": self.a_resumen_es.toPlainText(),
            "resumen_en": self.a_resumen_en.toPlainText(),
            "palabras_clave_es": self.a_palabras_es.text(),
            "palabras_clave_en": self.a_palabras_en.text(),
            "doi": self.a_doi.text(),
            "url": self.a_url.text(),
            "fecha_publicacion": self.a_fecha_publicacion.text(),
            "volumen": self.a_volumen.text(),
            "numero": self.a_numero.text(),
            "primera_pagina": self.a_primera_pagina.text(),
            "ultima_pagina": self.a_ultima_pagina.text(),
            "fecha_recepcion": self.a_fecha_recepcion.text(),
            "fecha_aceptacion": self.a_fecha_aceptacion.text(),
        }

    def _volcar_articulo(self, articulo: Articulo) -> None:
        self.a_titulo.setText(articulo.titulo)
        self.a_subtitulo.setText(articulo.subtitulo or "")
        self.a_titulo_en.setText(articulo.titulo_en or "")
        self.a_conflicto_intereses.setPlainText(articulo.conflicto_intereses or "")
        indice = self.a_tipo.findData(articulo.tipo_articulo)
        if indice >= 0:
            self.a_tipo.setCurrentIndex(indice)
        self.a_resumen_es.setPlainText(articulo.resumen_es)
        self.a_resumen_en.setPlainText(articulo.resumen_en or "")
        self.a_palabras_es.setText(", ".join(articulo.palabras_clave_es))
        self.a_palabras_en.setText(", ".join(articulo.palabras_clave_en))
        self.a_doi.setText(articulo.doi or "")
        self.a_url.setText(articulo.url or "")
        self.a_fecha_publicacion.setText(
            articulo.fecha_publicacion.isoformat() if articulo.fecha_publicacion else ""
        )
        self.a_volumen.setText(articulo.volumen or "")
        self.a_numero.setText(articulo.numero or "")
        self.a_primera_pagina.setText(articulo.primera_pagina or "")
        self.a_ultima_pagina.setText(articulo.ultima_pagina or "")
        self.a_fecha_recepcion.setText(
            articulo.fecha_recepcion.isoformat() if articulo.fecha_recepcion else ""
        )
        self.a_fecha_aceptacion.setText(
            articulo.fecha_aceptacion.isoformat() if articulo.fecha_aceptacion else ""
        )
        self._autores = list(articulo.autores)
        self._referencias = list(articulo.referencias)
        self._financiadores = list(articulo.financiamiento)
        self._refrescar_autores()
        self._refrescar_referencias()
        self._refrescar_financiamiento()

    # -- Autores (tabla simple: la lista de Autor es la fuente de verdad) --

    def _grupo_autores(self) -> QGroupBox:
        grupo = QGroupBox("Autores")
        layout = QVBoxLayout(grupo)
        self.lista_autores = QListWidget()
        layout.addWidget(self.lista_autores)

        botones = QHBoxLayout()
        boton_agregar = QPushButton("Agregar...")
        boton_agregar.clicked.connect(self._agregar_autor)
        boton_editar = QPushButton("Editar...")
        boton_editar.clicked.connect(self._editar_autor)
        boton_eliminar = QPushButton("Eliminar")
        boton_eliminar.clicked.connect(self._eliminar_autor)
        botones.addWidget(boton_agregar)
        botones.addWidget(boton_editar)
        botones.addWidget(boton_eliminar)
        layout.addLayout(botones)
        return grupo

    def _refrescar_autores(self) -> None:
        self.lista_autores.clear()
        for autor in self._autores:
            texto = autor.nombre_completo
            if autor.orcid:
                texto += f" ({autor.orcid})"
            if autor.correspondencia:
                texto += " [correspondencia]"
            self.lista_autores.addItem(texto)

    def _agregar_autor(self) -> None:
        dialogo = AutorDialog(parent=self)
        if dialogo.exec():
            self._autores.append(dialogo.autor())
            self._refrescar_autores()

    def _editar_autor(self) -> None:
        fila = self.lista_autores.currentRow()
        if fila < 0:
            return
        dialogo = AutorDialog(autor=self._autores[fila], parent=self)
        if dialogo.exec():
            self._autores[fila] = dialogo.autor()
            self._refrescar_autores()

    def _eliminar_autor(self) -> None:
        fila = self.lista_autores.currentRow()
        if fila >= 0:
            del self._autores[fila]
            self._refrescar_autores()

    # -- Referencias ---------------------------------------------------------

    def _grupo_referencias(self) -> QGroupBox:
        grupo = QGroupBox("Referencias")
        layout = QVBoxLayout(grupo)
        self.lista_referencias = QListWidget()
        layout.addWidget(self.lista_referencias)

        botones = QHBoxLayout()
        boton_agregar = QPushButton("Agregar...")
        boton_agregar.clicked.connect(self._agregar_referencia)
        boton_editar = QPushButton("Editar...")
        boton_editar.clicked.connect(self._editar_referencia)
        boton_eliminar = QPushButton("Eliminar")
        boton_eliminar.clicked.connect(self._eliminar_referencia)
        botones.addWidget(boton_agregar)
        botones.addWidget(boton_editar)
        botones.addWidget(boton_eliminar)
        layout.addLayout(botones)
        return grupo

    def _refrescar_referencias(self) -> None:
        self.lista_referencias.clear()
        for referencia in self._referencias:
            self.lista_referencias.addItem(
                f"{referencia.autores} ({referencia.anio}). {referencia.titulo}"
            )

    def _agregar_referencia(self) -> None:
        dialogo = ReferenciaDialog(parent=self)
        if dialogo.exec():
            self._referencias.append(dialogo.referencia())
            self._refrescar_referencias()

    def _editar_referencia(self) -> None:
        fila = self.lista_referencias.currentRow()
        if fila < 0:
            return
        dialogo = ReferenciaDialog(referencia=self._referencias[fila], parent=self)
        if dialogo.exec():
            self._referencias[fila] = dialogo.referencia()
            self._refrescar_referencias()

    def _eliminar_referencia(self) -> None:
        fila = self.lista_referencias.currentRow()
        if fila >= 0:
            del self._referencias[fila]
            self._refrescar_referencias()

    # -- Financiamiento -------------------------------------------------------

    def _grupo_financiamiento(self) -> QGroupBox:
        grupo = QGroupBox("Financiamiento")
        layout = QVBoxLayout(grupo)
        self.lista_financiamiento = QListWidget()
        self.lista_financiamiento.setMaximumHeight(90)
        layout.addWidget(self.lista_financiamiento)

        botones = QHBoxLayout()
        for texto, accion in (
            ("Agregar...", self._agregar_financiador),
            ("Editar...", self._editar_financiador),
            ("Eliminar", self._eliminar_financiador),
        ):
            boton = QPushButton(texto)
            boton.clicked.connect(accion)
            botones.addWidget(boton)
        layout.addLayout(botones)
        return grupo

    def _refrescar_financiamiento(self) -> None:
        self.lista_financiamiento.clear()
        for financiador in self._financiadores:
            texto = financiador.nombre
            if financiador.identificador_url:
                texto += f" ({financiador.identificador_url})"
            if financiador.numero_proyecto:
                texto += f" - proyecto {financiador.numero_proyecto}"
            self.lista_financiamiento.addItem(texto)

    def _agregar_financiador(self) -> None:
        dialogo = FinanciadorDialog(parent=self)
        if dialogo.exec():
            self._financiadores.append(dialogo.financiador())
            self._refrescar_financiamiento()

    def _editar_financiador(self) -> None:
        fila = self.lista_financiamiento.currentRow()
        if fila < 0:
            return
        dialogo = FinanciadorDialog(financiador=self._financiadores[fila], parent=self)
        if dialogo.exec():
            self._financiadores[fila] = dialogo.financiador()
            self._refrescar_financiamiento()

    def _eliminar_financiador(self) -> None:
        fila = self.lista_financiamiento.currentRow()
        if fila >= 0:
            del self._financiadores[fila]
            self._refrescar_financiamiento()

    # -- Construccion / persistencia -----------------------------------------

    def construir_modelos(self) -> tuple[Revista, Articulo]:
        """Construye Revista/Articulo desde el estado actual del formulario.

        Deja que se propaguen CampoRequerido/FechaInvalida/ValidationError:
        quien llama decide como mostrarlas (ver `_guardar_yaml`).
        """
        revista = construir_revista(self._campos_revista())
        articulo = construir_articulo(
            self._campos_articulo(),
            tipo_articulo=self.a_tipo.currentData(),
            autores=list(self._autores),
            referencias=list(self._referencias),
            financiamiento=list(self._financiadores),
        )
        return revista, articulo

    def _instantanea(self) -> tuple:
        return (
            tuple(sorted(self._campos_revista().items())),
            tuple(sorted(self._campos_articulo().items())),
            str(self.a_tipo.currentData()),
            tuple(repr(a.model_dump()) for a in self._autores),
            tuple(repr(r.model_dump()) for r in self._referencias),
            tuple(repr(f.model_dump()) for f in self._financiadores),
        )

    def hay_cambios_sin_guardar(self) -> bool:
        return self._instantanea() != self._instantanea_guardada

    def marcar_guardado(self) -> None:
        self._instantanea_guardada = self._instantanea()

    def guardar_cambios(self) -> bool:
        """Guarda en el ultimo YAML usado o pregunta donde. True si guardo."""
        if self._ultima_ruta is None:
            return self._guardar_yaml() is not None
        try:
            self.guardar_metadatos(self._ultima_ruta)
        except Exception as error:
            QMessageBox.warning(self, "jats-pub", self._mensaje_error_metadatos(error))
            return False
        return True

    def cargar_metadatos(self, ruta: Path) -> None:
        from jats_pub.metadatos import cargar_metadatos

        revista, articulo = cargar_metadatos(ruta)
        self._volcar_revista(revista)
        self._volcar_articulo(articulo)
        self._ultima_ruta = ruta
        self.marcar_guardado()

    def guardar_metadatos(self, ruta: Path) -> None:
        revista, articulo = self.construir_modelos()
        contenido = {
            "revista": revista.model_dump(mode="json", exclude_none=True),
            "articulo": articulo.model_dump(mode="json", exclude_none=True),
        }
        ruta.write_text(yaml.dump(contenido, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self._ultima_ruta = ruta
        self.marcar_guardado()

    def _mensaje_error_metadatos(self, error: Exception) -> str:
        if isinstance(error, CampoRequerido | FechaInvalida):
            return str(error)
        if isinstance(error, ValidationError):
            return f"Metadatos invalidos:\n{error}"
        return str(error)

    def _cargar_yaml(self) -> None:
        if self.hay_cambios_sin_guardar() and not confirmar_descartar(self):
            return
        ruta_texto, _ = QFileDialog.getOpenFileName(
            self, "Cargar metadatos", "", "YAML (*.yaml *.yml)"
        )
        if not ruta_texto:
            return
        try:
            self.cargar_metadatos(Path(ruta_texto))
        except Exception as error:
            QMessageBox.warning(self, "jats-pub", self._mensaje_error_metadatos(error))

    def _guardar_yaml(self) -> Path | None:
        ruta_texto, _ = QFileDialog.getSaveFileName(
            self, "Guardar metadatos", str(self._ultima_ruta or "metadatos.yaml"), "YAML (*.yaml)"
        )
        if not ruta_texto:
            return None
        try:
            self.guardar_metadatos(Path(ruta_texto))
        except Exception as error:
            QMessageBox.warning(self, "jats-pub", self._mensaje_error_metadatos(error))
            return None
        return Path(ruta_texto)

    def _guardar_y_emitir(self) -> None:
        ruta = self._guardar_yaml()
        if ruta is not None:
            self.metadatos_guardados.emit(ruta)
