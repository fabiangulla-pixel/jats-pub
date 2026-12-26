"""Lógica de la pestaña «Libro» sin Qt: leer la ficha, aplicar lo editado en
el formulario, validar con el mismo modelo que usa la CLI y guardar.

El formulario edita los campos de uso diario y la lista de piezas. Lo demás
(autores con ORCID y ROR, siglas, glosario, referencias, financiamiento) se
conserva tal cual al guardar: editar el título no borra el glosario.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from jats_pub.estilos import ESTILOS
from jats_pub.libros.modelos import Encuadernacion, Libro, TipoLibro, TipoPieza
from jats_pub.libros.thoth import revisar_thoth


@dataclass(frozen=True)
class Campo:
    clave: str
    etiqueta: str
    tipo: str = "texto"  # texto | entero | lista | parrafo | opciones
    opciones: tuple[str, ...] = ()
    ayuda: str = ""


CAMPOS_FICHA: tuple[Campo, ...] = (
    Campo("titulo", "Título"),
    Campo("subtitulo", "Subtítulo"),
    Campo("tipo", "Tipo de obra", "opciones", tuple(t.value for t in TipoLibro)),
    Campo("idioma", "Idioma (ISO 639-1)", ayuda="es, en, pt…"),
    Campo("edicion", "Edición", "entero"),
    Campo("editorial", "Editorial"),
    Campo("lugar", "Lugar de publicación"),
    Campo("fecha_publicacion", "Fecha de publicación", ayuda="AAAA-MM-DD"),
    Campo("isbn_impreso", "ISBN impreso"),
    Campo("isbn_pdf", "ISBN PDF", ayuda="Vacío: el PDF usa el ISBN impreso"),
    Campo("isbn_epub", "ISBN EPUB"),
    Campo(
        "encuadernacion",
        "Encuadernación",
        "opciones",
        ("",) + tuple(e.value for e in Encuadernacion),
    ),
    Campo("doi", "DOI del libro"),
    Campo("url", "URL del libro"),
    Campo("licencia", "Licencia (SPDX)", ayuda="CC-BY-4.0, CC-BY-NC-SA-4.0…"),
    Campo("titular_derechos", "Titular de los derechos"),
    Campo("estilo_cita", "Estilo de cita", "opciones", tuple(ESTILOS)),
    Campo("thema", "Thema", "lista", ayuda="Códigos separados por coma"),
    Campo("bisac", "BISAC", "lista", ayuda="Códigos separados por coma"),
    Campo("palabras_clave", "Palabras clave", "lista", ayuda="Separadas por coma"),
    Campo("resumen", "Resumen", "parrafo"),
    Campo("depositante_nombre", "Depositante Crossref"),
    Campo("depositante_email", "Correo del depositante"),
)

COLUMNAS_PIEZAS: tuple[tuple[str, str], ...] = (
    ("tipo", "Tipo"),
    ("titulo", "Título"),
    ("archivo", "Archivo"),
    ("parte", "Parte"),
    ("doi", "DOI"),
)
TIPOS_PIEZA: tuple[str, ...] = tuple(t.value for t in TipoPieza)


class FichaInvalida(ValueError):
    pass


def ficha_vacia() -> dict:
    return {"titulo": "", "idioma": "es", "tipo": "monografia", "piezas": []}


def leer_ficha(ruta: Path) -> dict:
    """Devuelve el diccionario crudo bajo la clave «libro» del YAML."""
    try:
        contenido = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise FichaInvalida(f"No se pudo leer {ruta}: {error}") from error
    if not isinstance(contenido, dict) or not isinstance(contenido.get("libro"), dict):
        raise FichaInvalida(f"Falta la clave 'libro' en {ruta}")
    return contenido["libro"]


def valores_de_ficha(ficha: dict) -> dict[str, str]:
    """Valores de texto para mostrar en el formulario."""
    valores = {}
    for campo in CAMPOS_FICHA:
        valor = ficha.get(campo.clave)
        if valor is None:
            texto = ""
        elif campo.tipo == "lista":
            texto = ", ".join(str(v) for v in valor)
        else:
            texto = str(valor)
        valores[campo.clave] = texto
    if not valores["estilo_cita"]:
        valores["estilo_cita"] = "apa"
    return valores


def filas_de_piezas(ficha: dict) -> list[dict[str, str]]:
    return [
        {clave: str(pieza.get(clave) or "") for clave, _ in COLUMNAS_PIEZAS}
        for pieza in ficha.get("piezas", [])
    ]


def aplicar_formulario(
    ficha: dict, valores: dict[str, str], filas: list[dict[str, str]], origen: list[int | None]
) -> dict:
    """Devuelve una ficha nueva con lo editado y todo lo demás intacto.

    `origen[i]` es el índice de la pieza original de la fila i (None si la
    fila es nueva): así una pieza movida o renombrada conserva su resumen,
    sus autores y su DOI aunque la tabla no los muestre.
    """
    nueva = copy.deepcopy(ficha)
    for campo in CAMPOS_FICHA:
        texto = valores.get(campo.clave, "").strip()
        if not texto:
            nueva.pop(campo.clave, None)
        elif campo.tipo == "lista":
            nueva[campo.clave] = [p.strip() for p in texto.split(",") if p.strip()]
        elif campo.tipo == "entero":
            try:
                nueva[campo.clave] = int(texto)
            except ValueError:
                raise FichaInvalida(f"{campo.etiqueta}: «{texto}» no es un número") from None
        else:
            nueva[campo.clave] = texto
    originales = ficha.get("piezas", [])
    piezas = []
    for fila, indice in zip(filas, origen, strict=True):
        pieza = copy.deepcopy(originales[indice]) if indice is not None else {}
        for clave, _ in COLUMNAS_PIEZAS:
            texto = fila.get(clave, "").strip()
            if texto:
                pieza[clave] = texto
            else:
                pieza.pop(clave, None)
        piezas.append(pieza)
    nueva["piezas"] = piezas
    return nueva


def _ubicacion(error: dict) -> str:
    partes = []
    for paso in error["loc"]:
        partes.append(f"pieza {paso + 1}" if isinstance(paso, int) else str(paso))
    return " › ".join(partes) or "ficha"


def revisar_ficha(ficha: dict, carpeta: Path | None) -> tuple[Libro | None, list[str]]:
    """Valida la ficha como lo hará `jats-pub libro`. Devuelve el libro (si
    valida) y la lista de problemas en lenguaje llano."""
    try:
        libro = Libro(**ficha)
    except ValidationError as error:
        return None, [
            f"{_ubicacion(e)}: {e['msg'].removeprefix('Value error, ')}" for e in error.errors()
        ]
    problemas = []
    if carpeta is not None:
        problemas += [
            f"No existe el archivo de la pieza «{p.titulo_visible}»: {p.archivo}"
            for p in libro.piezas
            if p.archivo and not (carpeta / p.archivo).exists()
        ]
    return libro, problemas


def informe_revision(ficha: dict, carpeta: Path | None) -> list[str]:
    """Lo que mostraría la revisión rápida: ficha, archivos y aptitud para Thoth."""
    libro, problemas = revisar_ficha(ficha, carpeta)
    if libro is None:
        return ["La ficha no valida:"] + [f"  - {p}" for p in problemas]
    lineas = [f"Ficha válida: «{libro.titulo}», {len(libro.piezas)} piezas."]
    lineas += [f"  - {p}" for p in problemas]
    revision = revisar_thoth(libro)
    lineas.append("Thoth: apto para enviar" if revision.apto else "Thoth: NO apto")
    lineas += [f"  - ERROR: {e}" for e in revision.errores]
    lineas += [f"  - aviso: {a}" for a in revision.avisos]
    return lineas


def guardar_ficha(ficha: dict, ruta: Path) -> None:
    """Escribe el YAML. Valida antes: nunca se guarda una ficha que la CLI
    rechazaría sin decirlo."""
    libro, problemas = revisar_ficha(ficha, None)
    if libro is None:
        raise FichaInvalida("No se guardó, la ficha no valida:\n" + "\n".join(problemas))
    ruta.write_text(
        yaml.dump({"libro": ficha}, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )
