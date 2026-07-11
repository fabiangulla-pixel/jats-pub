"""Recorte del Markdown convertido desde Word para quedarse solo con el cuerpo
del articulo.

El .docx tipico trae titulo, autores, resumen y palabras clave ANTES de la
introduccion, y las referencias al final. Esos datos ya viven en los metadatos
(YAML/BD) y en el .bib, asi que si quedaran tambien en el cuerpo saldrian
duplicados en el JATS/PDF/HTML. El corte es por encabezados de nivel 2 (##),
que es como pandoc convierte los Heading 2 de Word.
"""

import re

_ENCABEZADO_NIVEL_2 = re.compile(r"^## +(.+?)\s*$", re.MULTILINE)


def extraer_cuerpo(
    markdown: str,
    primera_seccion: str = "Introduccion",
    secciones_excluidas: tuple[str, ...] = ("Resumen", "Abstract", "Referencias"),
) -> str:
    """Devuelve el Markdown desde `primera_seccion` (inclusive), sin las
    `secciones_excluidas`.

    Si `primera_seccion` no aparece, devuelve el texto completo sin las
    excluidas (mejor conservar de mas que perder contenido en silencio).
    """
    encabezados = list(_ENCABEZADO_NIVEL_2.finditer(markdown))
    if not encabezados:
        return markdown.strip()

    titulos_normalizados = [_normalizar(m.group(1)) for m in encabezados]
    objetivo = _normalizar(primera_seccion)
    inicio = 0
    if objetivo in titulos_normalizados:
        indice_inicio = titulos_normalizados.index(objetivo)
        inicio = encabezados[indice_inicio].start()

    recortado = markdown[inicio:]

    # Elimina cada seccion excluida: desde su encabezado hasta el siguiente ##
    # o el final del documento.
    for excluida in secciones_excluidas:
        recortado = _quitar_seccion(recortado, excluida)

    return recortado.strip()


def _normalizar(titulo: str) -> str:
    sin_acentos = titulo.translate(str.maketrans("áéíóúÁÉÍÓÚñÑ", "aeiouAEIOUnN"))
    return sin_acentos.strip().lower()


def _quitar_seccion(markdown: str, titulo_seccion: str) -> str:
    objetivo = _normalizar(titulo_seccion)
    encabezados = list(_ENCABEZADO_NIVEL_2.finditer(markdown))
    for i, encabezado in enumerate(encabezados):
        if _normalizar(encabezado.group(1)) == objetivo:
            fin = encabezados[i + 1].start() if i + 1 < len(encabezados) else len(markdown)
            return markdown[: encabezado.start()] + markdown[fin:]
    return markdown
