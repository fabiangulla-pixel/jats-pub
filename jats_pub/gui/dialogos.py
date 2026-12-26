"""Dialogos modales para agregar/editar un Autor, una Referencia, un
Financiador (formulario de metadatos y pestania Libro), una Sigla o una
entrada de glosario (pestania Libro). Cada uno valida contra el
modelo pydantic real al aceptar, para no dejar entrar un ORCID con el digito
verificador equivocado, un ROR mal copiado o un anio no numerico.

Cada dialogo precarga TODOS los campos del modelo y los devuelve todos: si
un campo no tuviera control en el dialogo, editar un autor ya cargado desde
YAML lo borraria en silencio al aceptar.
"""

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from jats_pub.libros.modelos import EntradaGlosario, EntradaIndice, Sigla
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.credit import RolCredit
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia, TipoReferencia

_NOMBRES_TIPO_REFERENCIA = {
    TipoReferencia.REVISTA: "Articulo de revista",
    TipoReferencia.LIBRO: "Libro",
    TipoReferencia.TESIS: "Tesis",
    TipoReferencia.INFORME: "Informe",
    TipoReferencia.CONGRESO: "Ponencia / congreso",
    TipoReferencia.DATOS: "Conjunto de datos",
    TipoReferencia.SOFTWARE: "Software",
    TipoReferencia.WEB: "Pagina web",
    TipoReferencia.PREPRINT: "Preprint",
    TipoReferencia.OTRO: "Otro",
}


class _DialogoModelo(QDialog):
    """Base comun: formulario + etiqueta de error + botones Aceptar/Cancelar."""

    def __init__(self, titulo: str, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.formulario = QFormLayout()

        self.etiqueta_error = QLabel()
        self.etiqueta_error.setStyleSheet("color: #b42318;")
        self.etiqueta_error.setWordWrap(True)
        self.etiqueta_error.hide()

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self._intentar_aceptar)
        botones.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(self.formulario)
        layout.addWidget(self.etiqueta_error)
        layout.addWidget(botones)

    def _mostrar_error(self, error: ValidationError) -> None:
        mensajes = [e["msg"].removeprefix("Value error, ") for e in error.errors()]
        self.etiqueta_error.setText("\n".join(mensajes))
        self.etiqueta_error.show()

    def _intentar_aceptar(self) -> None:  # pragma: no cover - lo redefine cada hijo
        raise NotImplementedError


def _texto(campo: QLineEdit) -> str | None:
    return campo.text().strip() or None


class AutorDialog(_DialogoModelo):
    def __init__(self, autor: Autor | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Autor", parent)

        self.campo_nombre = QLineEdit()
        self.campo_apellido = QLineEdit()
        self.campo_orcid = QLineEdit()
        self.campo_orcid.setPlaceholderText("0000-0000-0000-0000 (se verifica el digito)")
        self.campo_afiliacion = QLineEdit()
        self.campo_afiliacion_ror = QLineEdit()
        self.campo_afiliacion_ror.setPlaceholderText("ej. 01scwqh06 o https://ror.org/01scwqh06")
        self.campo_email = QLineEdit()
        self.combo_rol = QComboBox()
        for rol in RolContribuyente:
            self.combo_rol.addItem(rol.value, rol)
        self.check_correspondencia = QCheckBox("Autor de correspondencia")

        self.lista_credit = QListWidget()
        self.lista_credit.setMaximumHeight(150)
        self.setMinimumWidth(620)
        for rol in RolCredit:
            item = QListWidgetItem(f"{rol.nombre_es} ({rol.nombre_en})")
            item.setData(Qt.UserRole, rol)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            self.lista_credit.addItem(item)

        for etiqueta, campo in [
            ("Nombre:", self.campo_nombre),
            ("Apellido:", self.campo_apellido),
            ("ORCID:", self.campo_orcid),
            ("Afiliacion:", self.campo_afiliacion),
            ("ROR de la afiliacion:", self.campo_afiliacion_ror),
            ("Email:", self.campo_email),
            ("Rol:", self.combo_rol),
            ("", self.check_correspondencia),
            ("Contribucion (CRediT):", self.lista_credit),
        ]:
            self.formulario.addRow(etiqueta, campo)

        if autor is not None:
            self.campo_nombre.setText(autor.nombre)
            self.campo_apellido.setText(autor.apellido)
            self.campo_orcid.setText(autor.orcid or "")
            self.campo_afiliacion.setText(autor.afiliacion or "")
            self.campo_afiliacion_ror.setText(autor.afiliacion_ror or "")
            self.campo_email.setText(autor.email or "")
            indice = self.combo_rol.findData(autor.rol)
            if indice >= 0:
                self.combo_rol.setCurrentIndex(indice)
            self.check_correspondencia.setChecked(autor.correspondencia)
            self.marcar_roles_credit(autor.roles_credit)

        self._autor: Autor | None = None

    def marcar_roles_credit(self, roles: list[RolCredit]) -> None:
        for i in range(self.lista_credit.count()):
            item = self.lista_credit.item(i)
            marcado = item.data(Qt.UserRole) in roles
            item.setCheckState(Qt.Checked if marcado else Qt.Unchecked)

    def roles_credit_marcados(self) -> list[RolCredit]:
        return [
            self.lista_credit.item(i).data(Qt.UserRole)
            for i in range(self.lista_credit.count())
            if self.lista_credit.item(i).checkState() == Qt.Checked
        ]

    def _intentar_aceptar(self) -> None:
        try:
            self._autor = Autor(
                nombre=self.campo_nombre.text().strip(),
                apellido=self.campo_apellido.text().strip(),
                orcid=_texto(self.campo_orcid),
                afiliacion=_texto(self.campo_afiliacion),
                afiliacion_ror=_texto(self.campo_afiliacion_ror),
                email=_texto(self.campo_email),
                rol=self.combo_rol.currentData(),
                correspondencia=self.check_correspondencia.isChecked(),
                roles_credit=self.roles_credit_marcados(),
            )
        except ValidationError as error:
            self._mostrar_error(error)
            return
        self.accept()

    def autor(self) -> Autor:
        assert self._autor is not None
        return self._autor


class ReferenciaDialog(_DialogoModelo):
    def __init__(self, referencia: Referencia | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Referencia", parent)

        self.combo_tipo = QComboBox()
        for tipo in TipoReferencia:
            self.combo_tipo.addItem(_NOMBRES_TIPO_REFERENCIA[tipo], tipo)
        self.campo_autores = QLineEdit()
        self.campo_autores.setPlaceholderText("Apellido, N. and Apellido, N.")
        self.campo_titulo = QLineEdit()
        self.campo_anio = QSpinBox()
        self.campo_anio.setRange(1500, 2100)
        self.campo_anio.setValue(2024)
        self.campo_fuente = QLineEdit()
        self.campo_fuente.setPlaceholderText("Revista, sitio o institucion")
        self.campo_editorial = QLineEdit()
        self.campo_doi = QLineEdit()
        self.campo_url = QLineEdit()
        self.campo_volumen = QLineEdit()
        self.campo_numero = QLineEdit()
        self.campo_paginas = QLineEdit()
        self.campo_issn = QLineEdit()

        for etiqueta, campo in [
            ("Tipo:", self.combo_tipo),
            ("Autores:", self.campo_autores),
            ("Titulo:", self.campo_titulo),
            ("Anio:", self.campo_anio),
            ("Fuente:", self.campo_fuente),
            ("Editorial:", self.campo_editorial),
            ("DOI:", self.campo_doi),
            ("URL:", self.campo_url),
            ("Volumen:", self.campo_volumen),
            ("Numero:", self.campo_numero),
            ("Paginas:", self.campo_paginas),
            ("ISSN de la fuente:", self.campo_issn),
        ]:
            self.formulario.addRow(etiqueta, campo)

        if referencia is not None:
            indice = self.combo_tipo.findData(referencia.tipo)
            if indice >= 0:
                self.combo_tipo.setCurrentIndex(indice)
            self.campo_autores.setText(referencia.autores)
            self.campo_titulo.setText(referencia.titulo)
            self.campo_anio.setValue(referencia.anio)
            self.campo_fuente.setText(referencia.fuente)
            self.campo_editorial.setText(referencia.editorial or "")
            self.campo_doi.setText(referencia.doi or "")
            self.campo_url.setText(referencia.url or "")
            self.campo_volumen.setText(referencia.volumen or "")
            self.campo_numero.setText(referencia.numero or "")
            self.campo_paginas.setText(referencia.paginas or "")
            self.campo_issn.setText(referencia.issn or "")

        self._referencia: Referencia | None = None

    def _intentar_aceptar(self) -> None:
        try:
            self._referencia = Referencia(
                tipo=self.combo_tipo.currentData(),
                autores=self.campo_autores.text().strip(),
                titulo=self.campo_titulo.text().strip(),
                anio=self.campo_anio.value(),
                fuente=self.campo_fuente.text().strip(),
                editorial=_texto(self.campo_editorial),
                doi=_texto(self.campo_doi),
                url=_texto(self.campo_url),
                volumen=_texto(self.campo_volumen),
                numero=_texto(self.campo_numero),
                paginas=_texto(self.campo_paginas),
                issn=_texto(self.campo_issn),
            )
        except ValidationError as error:
            self._mostrar_error(error)
            return
        self.accept()

    def referencia(self) -> Referencia:
        assert self._referencia is not None
        return self._referencia


class FinanciadorDialog(_DialogoModelo):
    def __init__(
        self, financiador: Financiador | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__("Financiador", parent)

        self.campo_nombre = QLineEdit()
        self.campo_funder_id = QLineEdit()
        self.campo_funder_id.setPlaceholderText("ej. 10.13039/100022965 (Open Funder Registry)")
        self.campo_ror = QLineEdit()
        self.campo_ror.setPlaceholderText("si el financiador no tiene Funder ID")
        self.campo_numero_proyecto = QLineEdit()

        for etiqueta, campo in [
            ("Nombre:", self.campo_nombre),
            ("Funder ID:", self.campo_funder_id),
            ("ROR:", self.campo_ror),
            ("Numero de proyecto:", self.campo_numero_proyecto),
        ]:
            self.formulario.addRow(etiqueta, campo)

        if financiador is not None:
            self.campo_nombre.setText(financiador.nombre)
            self.campo_funder_id.setText(financiador.funder_id or "")
            self.campo_ror.setText(financiador.ror or "")
            self.campo_numero_proyecto.setText(financiador.numero_proyecto or "")

        self._financiador: Financiador | None = None

    def _intentar_aceptar(self) -> None:
        nombre = self.campo_nombre.text().strip()
        if not nombre:
            self.etiqueta_error.setText("El nombre del financiador es obligatorio.")
            self.etiqueta_error.show()
            return
        try:
            self._financiador = Financiador(
                nombre=nombre,
                funder_id=_texto(self.campo_funder_id),
                ror=_texto(self.campo_ror),
                numero_proyecto=_texto(self.campo_numero_proyecto),
            )
        except ValidationError as error:
            self._mostrar_error(error)
            return
        self.accept()

    def financiador(self) -> Financiador:
        assert self._financiador is not None
        return self._financiador


# -- Libros ---------------------------------------------------------------------


class SiglaDialog(_DialogoModelo):
    def __init__(self, sigla: Sigla | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Sigla", parent)
        self.campo_sigla = QLineEdit()
        self.campo_desarrollo = QLineEdit()
        self.campo_idioma = QLineEdit()
        self.campo_idioma.setPlaceholderText(
            "solo si el desarrollo está en otro idioma (en, pt…): sale en cursiva"
        )
        for etiqueta, campo in [
            ("Sigla:", self.campo_sigla),
            ("Desarrollo:", self.campo_desarrollo),
            ("Idioma del desarrollo:", self.campo_idioma),
        ]:
            self.formulario.addRow(etiqueta, campo)
        if sigla is not None:
            self.campo_sigla.setText(sigla.sigla)
            self.campo_desarrollo.setText(sigla.desarrollo)
            self.campo_idioma.setText(sigla.idioma or "")
        self._sigla: Sigla | None = None

    def _intentar_aceptar(self) -> None:
        if not self.campo_sigla.text().strip() or not self.campo_desarrollo.text().strip():
            self.etiqueta_error.setText("La sigla y su desarrollo son obligatorios.")
            self.etiqueta_error.show()
            return
        try:
            self._sigla = Sigla(
                sigla=self.campo_sigla.text().strip(),
                desarrollo=self.campo_desarrollo.text().strip(),
                idioma=_texto(self.campo_idioma),
            )
        except ValidationError as error:
            self._mostrar_error(error)
            return
        self.accept()

    def sigla(self) -> Sigla:
        assert self._sigla is not None
        return self._sigla


class GlosarioDialog(_DialogoModelo):
    """Entrada de glosario. Las remisiones «véase» se eligen de las demás
    entradas: no se puede remitir a un término que no existe."""

    def __init__(
        self,
        entrada: EntradaGlosario | None = None,
        otros_terminos: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Entrada de glosario", parent)
        self.campo_termino = QLineEdit()
        self.campo_definicion = QLineEdit()
        self.lista_vease = QListWidget()
        self.lista_vease.setMaximumHeight(140)
        marcados = set(entrada.vease) if entrada is not None else set()
        for termino in otros_terminos or []:
            item = QListWidgetItem(termino)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if termino in marcados else Qt.Unchecked)
            self.lista_vease.addItem(item)
        self.formulario.addRow("Término:", self.campo_termino)
        self.formulario.addRow("Definición:", self.campo_definicion)
        self.formulario.addRow("Véase:", self.lista_vease)
        if entrada is not None:
            self.campo_termino.setText(entrada.termino)
            self.campo_definicion.setText(entrada.definicion)
        self._entrada: EntradaGlosario | None = None

    def vease_marcados(self) -> list[str]:
        return [
            self.lista_vease.item(i).text()
            for i in range(self.lista_vease.count())
            if self.lista_vease.item(i).checkState() == Qt.Checked
        ]

    def _intentar_aceptar(self) -> None:
        termino = self.campo_termino.text().strip()
        definicion = self.campo_definicion.text().strip()
        if not termino or not definicion:
            self.etiqueta_error.setText("El término y su definición son obligatorios.")
            self.etiqueta_error.show()
            return
        self._entrada = EntradaGlosario(
            termino=termino, definicion=definicion, vease=self.vease_marcados()
        )
        self.accept()

    def entrada(self) -> EntradaGlosario:
        assert self._entrada is not None
        return self._entrada


class IndiceDialog(_DialogoModelo):
    """Término del índice analítico: el término como se imprime, las formas
    en que aparece en el texto y las remisiones «véase» a otros términos."""

    def __init__(
        self,
        entrada: EntradaIndice | None = None,
        otros_terminos: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Término del índice", parent)
        self.campo_termino = QLineEdit()
        self.campo_termino.setPlaceholderText("Como se imprime, ej. Ostrom, Elinor")
        self.campo_formas = QLineEdit()
        self.campo_formas.setPlaceholderText("Separadas por punto y coma; vacío = el término")
        self.campo_formas.setToolTip(
            "Formas que se buscan en el texto, sin distinguir mayúsculas: río Magdalena; Magdalena"
        )
        self.lista_vease = QListWidget()
        self.lista_vease.setMaximumHeight(140)
        marcados = set(entrada.vease) if entrada is not None else set()
        for termino in otros_terminos or []:
            item = QListWidgetItem(termino)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if termino in marcados else Qt.Unchecked)
            self.lista_vease.addItem(item)
        self.formulario.addRow("Término:", self.campo_termino)
        self.formulario.addRow("Formas en el texto:", self.campo_formas)
        self.formulario.addRow("Véase:", self.lista_vease)
        if entrada is not None:
            self.campo_termino.setText(entrada.termino)
            self.campo_formas.setText("; ".join(entrada.formas))
        self._entrada: EntradaIndice | None = None

    def vease_marcados(self) -> list[str]:
        return [
            self.lista_vease.item(i).text()
            for i in range(self.lista_vease.count())
            if self.lista_vease.item(i).checkState() == Qt.Checked
        ]

    def _intentar_aceptar(self) -> None:
        termino = self.campo_termino.text().strip()
        if not termino:
            self.etiqueta_error.setText("El término es obligatorio.")
            self.etiqueta_error.show()
            return
        formas = [f.strip() for f in self.campo_formas.text().split(";") if f.strip()]
        self._entrada = EntradaIndice(termino=termino, formas=formas, vease=self.vease_marcados())
        self.accept()

    def entrada(self) -> EntradaIndice:
        assert self._entrada is not None
        return self._entrada
