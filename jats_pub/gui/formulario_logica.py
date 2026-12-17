"""Logica del formulario de metadatos que no depende de Qt: parseo de fechas
y listas separadas por coma, y construccion de los modelos Revista/Articulo
a partir de diccionarios planos de valores de campo. Separada de
formulario_metadatos.py por el mismo motivo que gui/logica.py: probarla sin
levantar QApplication (ver feedback_probar_gui_offscreen_no_clicks_reales).
"""

import datetime

from jats_pub.modelos.articulo import Articulo, TipoArticulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista


class FechaInvalida(ValueError):
    """Se lanza cuando un campo de fecha no esta vacio ni en formato AAAA-MM-DD."""


class CampoRequerido(ValueError):
    """Se lanza cuando falta un campo obligatorio del formulario.

    Pydantic no rechaza `str` vacio por defecto (no hay min_length declarado
    en Revista/Articulo -- esos modelos tambien los llena `metadatos.py`
    desde YAML, donde una clave ausente ya es un error distinto). El
    formulario si necesita avisar de un titulo/nombre vacio antes de
    construir el modelo.
    """


def parsear_fecha(texto: str) -> datetime.date | None:
    """Convierte el texto de un campo de fecha opcional. Vacio -> None."""
    texto = texto.strip()
    if not texto:
        return None
    try:
        return datetime.date.fromisoformat(texto)
    except ValueError as error:
        raise FechaInvalida(f"Fecha invalida: {texto!r} (formato esperado AAAA-MM-DD)") from error


def parsear_lista_csv(texto: str) -> list[str]:
    """Convierte 'a, b,  c' en ['a', 'b', 'c'], descartando vacios."""
    return [parte.strip() for parte in texto.split(",") if parte.strip()]


def construir_revista(campos: dict[str, str]) -> Revista:
    """`campos` trae texto crudo de los QLineEdit del formulario, ya con las
    claves del modelo Revista. Los campos opcionales vacios se guardan como
    None para no ensuciar el YAML con cadenas vacias.
    """

    def _o_none(clave: str) -> str | None:
        valor = campos.get(clave, "").strip()
        return valor or None

    nombre = campos.get("nombre", "").strip()
    institucion = campos.get("institucion_editora", "").strip()
    if not nombre:
        raise CampoRequerido("El nombre de la revista es obligatorio.")
    if not institucion:
        raise CampoRequerido("La institucion editora es obligatoria.")

    return Revista(
        nombre=nombre,
        abreviatura=_o_none("abreviatura"),
        issn_impreso=_o_none("issn_impreso"),
        issn_electronico=_o_none("issn_electronico"),
        editor_jefe=_o_none("editor_jefe"),
        email=_o_none("email"),
        institucion_editora=institucion,
        licencia=campos.get("licencia", "").strip() or "CC-BY-4.0",
        url=_o_none("url"),
        idioma=campos.get("idioma", "").strip() or "es",
        depositante_nombre=_o_none("depositante_nombre"),
        depositante_email=_o_none("depositante_email"),
        registrante=_o_none("registrante"),
    )


def construir_articulo(
    campos: dict[str, str],
    tipo_articulo: TipoArticulo,
    autores: list[Autor],
    referencias: list[Referencia],
    financiamiento: list[Financiador] | None = None,
) -> Articulo:
    """`campos` trae texto crudo de los QLineEdit/QTextEdit del formulario;
    autores/referencias vienen ya construidos (son tablas con dialogos
    propios, no campos de texto planos).
    """

    def _o_none(clave: str) -> str | None:
        valor = campos.get(clave, "").strip()
        return valor or None

    titulo = campos.get("titulo", "").strip()
    resumen_es = campos.get("resumen_es", "").strip()
    if not titulo:
        raise CampoRequerido("El titulo del articulo es obligatorio.")
    if not resumen_es:
        raise CampoRequerido("El resumen en espaniol es obligatorio.")

    return Articulo(
        titulo=titulo,
        subtitulo=_o_none("subtitulo"),
        titulo_en=_o_none("titulo_en"),
        tipo_articulo=tipo_articulo,
        autores=autores,
        resumen_es=resumen_es,
        resumen_en=_o_none("resumen_en"),
        palabras_clave_es=parsear_lista_csv(campos.get("palabras_clave_es", "")),
        palabras_clave_en=parsear_lista_csv(campos.get("palabras_clave_en", "")),
        doi=_o_none("doi"),
        url=_o_none("url"),
        fecha_publicacion=parsear_fecha(campos.get("fecha_publicacion", "")),
        volumen=_o_none("volumen"),
        numero=_o_none("numero"),
        primera_pagina=_o_none("primera_pagina"),
        ultima_pagina=_o_none("ultima_pagina"),
        fecha_recepcion=parsear_fecha(campos.get("fecha_recepcion", "")),
        fecha_aceptacion=parsear_fecha(campos.get("fecha_aceptacion", "")),
        financiamiento=list(financiamiento or []),
        conflicto_intereses=_o_none("conflicto_intereses"),
        referencias=referencias,
    )
