"""Carga del libro desde su YAML y lectura del texto de cada pieza.

El YAML del libro vive en la carpeta del proyecto, y las piezas se nombran
relativas a ella. Un .docx se convierte a Markdown con el mismo normalizador
que usan los artículos. Los encabezados de cada pieza se desplazan para que
el más alto quede en el nivel 2: el nivel 1 es el título de la pieza, que
sale de la ficha y no del archivo.
"""

import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from jats_pub.libros.modelos import Libro, Pieza

_ENCABEZADO_RE = re.compile(r"^(#{1,6})(\s)", re.MULTILINE)
_BLOQUE_CODIGO_RE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


class LibroInvalido(ValueError):
    """El YAML del libro no existe, no tiene la forma esperada o no valida."""


def cargar_libro(ruta_yaml: Path) -> Libro:
    if not ruta_yaml.exists():
        raise LibroInvalido(f"No existe el archivo del libro: {ruta_yaml}")
    contenido = yaml.safe_load(ruta_yaml.read_text(encoding="utf-8"))
    if not isinstance(contenido, dict) or "libro" not in contenido:
        raise LibroInvalido(f"Falta la clave 'libro' en {ruta_yaml}")
    try:
        libro = Libro(**contenido["libro"])
    except ValidationError as error:
        raise LibroInvalido(f"Ficha del libro inválida en {ruta_yaml}:\n{error}") from error

    carpeta = ruta_yaml.parent
    faltantes = [
        p.archivo for p in libro.piezas if p.archivo and not (carpeta / p.archivo).exists()
    ]
    if faltantes:
        raise LibroInvalido("No se encontraron estos archivos de piezas: " + ", ".join(faltantes))
    return libro


def guardar_libro(libro: Libro, ruta_yaml: Path) -> None:
    contenido = {"libro": libro.model_dump(mode="json", exclude_none=True, exclude_defaults=False)}
    ruta_yaml.write_text(
        yaml.dump(contenido, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8"
    )


def _sin_titulo_inicial(texto: str) -> str:
    """Quita un '# Titulo' al comienzo: el titulo de la pieza va en la ficha."""
    lineas = texto.lstrip("\ufeff").lstrip("\n").split("\n")
    if lineas and re.match(r"^#\s", lineas[0]):
        return "\n".join(lineas[1:]).lstrip("\n")
    return "\n".join(lineas)


def ajustar_encabezados(texto: str, nivel_minimo: int = 2) -> str:
    """Desplaza los encabezados para que el mas alto quede en `nivel_minimo`.

    No toca lo que esta dentro de bloques de codigo (un '# comentario' de
    Python no es un encabezado).
    """
    protegidos: list[str] = []

    def proteger(m: re.Match) -> str:
        protegidos.append(m.group(0))
        return f"\x00{len(protegidos) - 1}\x00"

    trabajo = _BLOQUE_CODIGO_RE.sub(proteger, texto)
    niveles = [len(m.group(1)) for m in _ENCABEZADO_RE.finditer(trabajo)]
    if niveles:
        desplazamiento = nivel_minimo - min(niveles)
        if desplazamiento:

            def mover(m: re.Match) -> str:
                nivel = max(1, min(6, len(m.group(1)) + desplazamiento))
                return "#" * nivel + m.group(2)

            trabajo = _ENCABEZADO_RE.sub(mover, trabajo)
    return re.sub(r"\x00(\d+)\x00", lambda m: protegidos[int(m.group(1))], trabajo)


def leer_pieza(pieza: Pieza, carpeta: Path) -> str:
    """Markdown de la pieza, sin titulo inicial y con encabezados desde ##."""
    if not pieza.archivo:
        return ""
    ruta = carpeta / pieza.archivo
    if ruta.suffix.lower() == ".docx":
        from jats_pub.normalizador_word.convertir import docx_a_markdown
        from jats_pub.normalizador_word.limpieza import limpiar_markdown

        texto, _ = limpiar_markdown(docx_a_markdown(ruta))
    else:
        texto = ruta.read_text(encoding="utf-8")
    return ajustar_encabezados(_sin_titulo_inicial(texto)).strip() + "\n"
