"""Modelo de libro: la ficha del libro y la de cada una de sus piezas.

Cubre lo que gbpublisher maneja en su ficha de libro y capítulos (hasta su
versión 0.0.485):
- un ISBN por formato: impreso y PDF comparten uno, el EPUB lleva el suyo, y el
  PDF puede tener uno propio opcional;
- encuadernación;
- materias Thema y BISAC;
- financiamiento del libro y de cada pieza;
- piezas traducidas, con su idioma y título original;
- siglas y glosario con remisiones «véase».

Además se validan los dígitos de control de ISBN, ORCID y ROR, algo que
gbpublisher no hace.

Partes del libro: cada pieza declara a qué parte pertenece (`parte`). Las
piezas consecutivas con la misma parte se agrupan. Así el YAML y la GUI siguen
siendo una lista plana, sin anidar.
"""

import datetime
import re
from enum import StrEnum

from pydantic import BaseModel, field_validator, model_validator

from jats_pub.estilos import EstiloDesconocido, validar_estilo
from jats_pub.identificadores import IdentificadorInvalido, normalizar_doi, normalizar_isbn
from jats_pub.licencias import buscar_licencia
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia

_THEMA_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,8}$")
_BISAC_RE = re.compile(r"^[A-Z]{3}\d{6}$")
_IDIOMA_RE = re.compile(r"^[a-z]{2,3}$")


class TipoLibro(StrEnum):
    MONOGRAFIA = "monografia"
    OBRA_COLECTIVA = "obra_colectiva"
    MANUAL = "manual"


class Encuadernacion(StrEnum):
    RUSTICA = "rustica"
    TAPA_DURA = "tapa_dura"


class TipoPieza(StrEnum):
    DEDICATORIA = "dedicatoria"
    PROLOGO = "prologo"
    PREFACIO = "prefacio"
    INTRODUCCION = "introduccion"
    CAPITULO = "capitulo"
    EPILOGO = "epilogo"
    APENDICE = "apendice"
    SIGLAS = "siglas"
    GLOSARIO = "glosario"
    BIBLIOGRAFIA = "bibliografia"
    INDICE = "indice"
    COLOFON = "colofon"


# Piezas que la aplicacion arma sola desde la ficha: no tienen archivo propio.
PIEZAS_GENERADAS = {
    TipoPieza.SIGLAS,
    TipoPieza.GLOSARIO,
    TipoPieza.BIBLIOGRAFIA,
    TipoPieza.INDICE,
}

# Piezas con contenido o autoria propia: son las que van a Crossref y a Thoth
# como capitulo (gbpublisher deja fuera dedicatoria, listas e indices).
PIEZAS_CON_CONTENIDO = {
    TipoPieza.PROLOGO,
    TipoPieza.PREFACIO,
    TipoPieza.INTRODUCCION,
    TipoPieza.CAPITULO,
    TipoPieza.EPILOGO,
    TipoPieza.APENDICE,
}

TITULO_POR_DEFECTO = {
    TipoPieza.DEDICATORIA: "Dedicatoria",
    TipoPieza.PROLOGO: "Prólogo",
    TipoPieza.PREFACIO: "Prefacio",
    TipoPieza.INTRODUCCION: "Introducción",
    TipoPieza.EPILOGO: "Epílogo",
    TipoPieza.SIGLAS: "Lista de siglas",
    TipoPieza.GLOSARIO: "Glosario",
    TipoPieza.BIBLIOGRAFIA: "Bibliografía",
    TipoPieza.INDICE: "Índice analítico",
    TipoPieza.COLOFON: "Colofón",
}


def _vacio_a_none(valor):
    if isinstance(valor, str) and not valor.strip():
        return None
    return valor


def _validar_idioma(valor: str | None) -> str | None:
    valor = _vacio_a_none(valor)
    if valor is None:
        return None
    valor = valor.strip().lower()
    if not _IDIOMA_RE.match(valor):
        raise ValueError(f"Idioma inválido: {valor!r} (código ISO 639, ej. es, en, pt)")
    return valor


def _validar_doi(valor: str | None) -> str | None:
    valor = _vacio_a_none(valor)
    if valor is None:
        return None
    try:
        return normalizar_doi(valor)
    except IdentificadorInvalido as error:
        raise ValueError(str(error)) from error


class Sigla(BaseModel):
    sigla: str
    desarrollo: str
    # Idioma del desarrollo. Si difiere del idioma del libro, el desarrollo va
    # en cursiva (regla de gbpublisher 0.0.487); si es el mismo, en redonda.
    idioma: str | None = None

    _idioma = field_validator("idioma")(classmethod(lambda cls, v: _validar_idioma(v)))


class EntradaGlosario(BaseModel):
    termino: str
    definicion: str
    # Remisiones a otras entradas del glosario («véase»).
    vease: list[str] = []


class EntradaIndice(BaseModel):
    """Término del índice analítico. Se marca solo en el texto donde aparece
    alguna de sus formas (sin distinguir mayúsculas); sin formas, se busca el
    término mismo. Se puede marcar a mano con [texto]{.indice termino="X"}."""

    termino: str
    formas: list[str] = []
    # Remisiones a otras entradas del índice («véase»).
    vease: list[str] = []

    @field_validator("termino")
    @classmethod
    def _termino(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El término del índice está vacío")
        return valor

    @field_validator("formas")
    @classmethod
    def _formas(cls, valor: list[str]) -> list[str]:
        return [f.strip() for f in valor if f.strip()]

    @property
    def formas_buscadas(self) -> list[str]:
        return self.formas or [self.termino]


class Coleccion(BaseModel):
    nombre: str
    issn: str | None = None
    numero: str | None = None


class Pieza(BaseModel):
    tipo: TipoPieza = TipoPieza.CAPITULO
    titulo: str | None = None
    subtitulo: str | None = None
    # Archivo .md o .docx, relativo a la carpeta del YAML del libro.
    archivo: str | None = None
    parte: str | None = None
    # Sin autores propios, la pieza es del autor o autores del libro.
    autores: list[Autor] = []
    idioma: str | None = None
    # Pieza traducida: idioma, titulo y subtitulo de la obra original.
    idioma_original: str | None = None
    titulo_original: str | None = None
    subtitulo_original: str | None = None
    resumen: str | None = None
    palabras_clave: list[str] = []
    doi: str | None = None
    # Pagina de aterrizaje del DOI de la pieza; sin ella, el DOI apunta a la
    # pagina del libro.
    url: str | None = None
    financiamiento: list[Financiador] = []
    pagina_inicial: str | None = None
    pagina_final: str | None = None

    _vacios = field_validator(
        "titulo",
        "subtitulo",
        "archivo",
        "parte",
        "titulo_original",
        "subtitulo_original",
        "resumen",
        "url",
        "pagina_inicial",
        "pagina_final",
        mode="before",
    )(classmethod(lambda cls, v: _vacio_a_none(v)))
    _idiomas = field_validator("idioma", "idioma_original")(
        classmethod(lambda cls, v: _validar_idioma(v))
    )
    _doi = field_validator("doi")(classmethod(lambda cls, v: _validar_doi(v)))

    @model_validator(mode="after")
    def _coherencia(self) -> "Pieza":
        if self.tipo not in PIEZAS_GENERADAS and not self.archivo:
            raise ValueError(f"La pieza {self.tipo.value!r} necesita un archivo .md o .docx")
        if self.archivo and not self.archivo.lower().endswith((".md", ".docx", ".qmd")):
            raise ValueError(f"Archivo de pieza no admitido: {self.archivo!r} (.md, .qmd o .docx)")
        if self.tipo in (TipoPieza.CAPITULO, TipoPieza.APENDICE) and not self.titulo:
            raise ValueError(f"La pieza {self.tipo.value!r} necesita título")
        if self.titulo_original and not self.idioma_original:
            raise ValueError("Una pieza con título original necesita su idioma_original")
        return self

    @property
    def titulo_visible(self) -> str:
        return self.titulo or TITULO_POR_DEFECTO.get(self.tipo, self.tipo.value.capitalize())

    @property
    def es_traduccion(self) -> bool:
        return self.idioma_original is not None


class Libro(BaseModel):
    titulo: str
    subtitulo: str | None = None
    titulo_original: str | None = None
    subtitulo_original: str | None = None
    idioma: str = "es"
    idioma_original: str | None = None
    tipo: TipoLibro = TipoLibro.MONOGRAFIA
    edicion: int = 1
    autores: list[Autor]
    editorial: str
    lugar: str | None = None
    fecha_publicacion: datetime.date | None = None
    # ISBN por formato (gbpublisher 0.0.485): el impreso y el PDF comparten
    # uno; el EPUB lleva el suyo; el PDF puede tener uno propio opcional.
    isbn_impreso: str | None = None
    isbn_pdf: str | None = None
    isbn_epub: str | None = None
    encuadernacion: Encuadernacion | None = None
    doi: str | None = None
    url: str | None = None
    licencia: str = "CC-BY-4.0"
    titular_derechos: str | None = None
    resumen: str | None = None
    resumen_en: str | None = None
    palabras_clave: list[str] = []
    # Materias: el primer codigo es el principal.
    thema: list[str] = []
    bisac: list[str] = []
    coleccion: Coleccion | None = None
    financiamiento: list[Financiador] = []
    referencias: list[Referencia] = []
    # Estilo de cita (jats_pub.estilos); APA por defecto en libros.
    estilo_cita: str = "apa"
    siglas: list[Sigla] = []
    glosario: list[EntradaGlosario] = []
    indice: list[EntradaIndice] = []
    piezas: list[Pieza]
    depositante_nombre: str | None = None
    depositante_email: str | None = None
    registrante: str | None = None

    _vacios = field_validator(
        "subtitulo",
        "titulo_original",
        "subtitulo_original",
        "lugar",
        "url",
        "titular_derechos",
        "resumen",
        "resumen_en",
        "depositante_nombre",
        "depositante_email",
        "registrante",
        mode="before",
    )(classmethod(lambda cls, v: _vacio_a_none(v)))
    _doi = field_validator("doi")(classmethod(lambda cls, v: _validar_doi(v)))

    @field_validator("idioma")
    @classmethod
    def _validar_idioma_libro(cls, valor: str) -> str:
        return _validar_idioma(valor) or "es"

    @field_validator("idioma_original")
    @classmethod
    def _validar_idioma_original(cls, valor: str | None) -> str | None:
        return _validar_idioma(valor)

    @field_validator("isbn_impreso", "isbn_pdf", "isbn_epub", mode="before")
    @classmethod
    def _validar_isbn(cls, valor: str | None) -> str | None:
        valor = _vacio_a_none(valor)
        if valor is None:
            return None
        try:
            return normalizar_isbn(str(valor))
        except IdentificadorInvalido as error:
            raise ValueError(str(error)) from error

    @field_validator("thema")
    @classmethod
    def _validar_thema(cls, codigos: list[str]) -> list[str]:
        limpios = [c.strip().upper() for c in codigos if c.strip()]
        for codigo in limpios:
            if not _THEMA_RE.match(codigo):
                raise ValueError(f"Código Thema inválido: {codigo!r} (ej. JBSL, 1KLSC)")
        return limpios

    @field_validator("bisac")
    @classmethod
    def _validar_bisac(cls, codigos: list[str]) -> list[str]:
        limpios = [c.strip().upper() for c in codigos if c.strip()]
        for codigo in limpios:
            if not _BISAC_RE.match(codigo):
                raise ValueError(f"Código BISAC inválido: {codigo!r} (ej. SOC026000)")
        return limpios

    @field_validator("licencia")
    @classmethod
    def _validar_licencia(cls, valor: str) -> str:
        licencia = buscar_licencia(valor)
        if licencia is None:
            raise ValueError(f"Licencia desconocida: {valor!r} (usa un identificador SPDX)")
        return licencia.spdx

    @field_validator("estilo_cita")
    @classmethod
    def _validar_estilo_cita(cls, valor: str) -> str:
        try:
            return validar_estilo(valor) or "apa"
        except EstiloDesconocido as error:
            raise ValueError(str(error)) from error

    @field_validator("edicion")
    @classmethod
    def _validar_edicion(cls, valor: int) -> int:
        if valor < 1:
            raise ValueError("La edición empieza en 1")
        return valor

    @model_validator(mode="after")
    def _coherencia(self) -> "Libro":
        if not self.piezas:
            raise ValueError("El libro necesita al menos una pieza")
        if not self.autores:
            raise ValueError("El libro necesita al menos un autor o editor")
        if self.isbn_epub and self.isbn_epub in (self.isbn_impreso, self.isbn_pdf):
            raise ValueError("El EPUB necesita su propio ISBN, distinto del impreso y del PDF")
        if self.isbn_pdf and self.isbn_pdf == self.isbn_impreso:
            # Mismo numero: equivale a no cargar ISBN propio del PDF.
            self.isbn_pdf = None
        if self.titulo_original and not self.idioma_original:
            raise ValueError("Un libro con título original necesita su idioma_original")
        terminos = {e.termino for e in self.glosario}
        for entrada in self.glosario:
            for destino in entrada.vease:
                if destino not in terminos:
                    raise ValueError(
                        f"El glosario remite de {entrada.termino!r} a {destino!r}, "
                        "que no es una entrada del glosario"
                    )
        vistos: set[str] = set()
        for entrada in self.indice:
            if entrada.termino.lower() in vistos:
                raise ValueError(f"El término {entrada.termino!r} está repetido en el índice")
            vistos.add(entrada.termino.lower())
        for entrada in self.indice:
            for destino in entrada.vease:
                if destino.lower() not in vistos:
                    raise ValueError(
                        f"El índice remite de {entrada.termino!r} a {destino!r}, "
                        "que no es un término del índice"
                    )
        tipos = [p.tipo for p in self.piezas]
        if TipoPieza.SIGLAS in tipos and not self.siglas:
            raise ValueError("Hay una pieza 'siglas' pero la lista de siglas está vacía")
        if TipoPieza.GLOSARIO in tipos and not self.glosario:
            raise ValueError("Hay una pieza 'glosario' pero el glosario está vacío")
        if TipoPieza.INDICE in tipos and not self.indice:
            raise ValueError("Hay una pieza 'indice' pero el índice analítico está vacío")
        return self

    @property
    def anio(self) -> int | None:
        return self.fecha_publicacion.year if self.fecha_publicacion else None

    @property
    def isbn_del_pdf(self) -> str | None:
        """El PDF usa su ISBN propio si lo tiene; si no, el del impreso."""
        return self.isbn_pdf or self.isbn_impreso

    @property
    def editores(self) -> list[Autor]:
        return [a for a in self.autores if a.rol == RolContribuyente.EDITOR]

    @property
    def tipo_efectivo(self) -> TipoLibro:
        """Un libro solo con editores (sin autores) es obra colectiva aunque
        el YAML no lo diga."""
        if (
            self.tipo == TipoLibro.MONOGRAFIA
            and self.autores
            and not any(a.rol == RolContribuyente.AUTOR for a in self.autores)
        ):
            return TipoLibro.OBRA_COLECTIVA
        return self.tipo

    def autores_de(self, pieza: Pieza) -> list[Autor]:
        """Autoria de la pieza: la suya o, si no tiene, los autores del libro.
        Una pieza traducida suma a los traductores del libro."""
        if pieza.autores:
            return pieza.autores
        roles = {RolContribuyente.AUTOR}
        if pieza.es_traduccion:
            roles.add(RolContribuyente.TRADUCTOR)
        return [a for a in self.autores if a.rol in roles]

    def idioma_de(self, pieza: Pieza) -> str:
        return pieza.idioma or self.idioma

    def partes(self) -> list[tuple[str | None, list[Pieza]]]:
        """Agrupa piezas consecutivas de la misma parte, en orden."""
        grupos: list[tuple[str | None, list[Pieza]]] = []
        for pieza in self.piezas:
            if grupos and grupos[-1][0] == pieza.parte:
                grupos[-1][1].append(pieza)
            else:
                grupos.append((pieza.parte, [pieza]))
        return grupos
