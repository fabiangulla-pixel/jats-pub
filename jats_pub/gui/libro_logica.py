"""Lógica de la pestaña «Libro» sin Qt: leer la ficha, aplicar lo editado en
el formulario, validar con el mismo modelo que usa la CLI y guardar.

El formulario edita los campos de uso diario y la lista de piezas. Lo demás
(autores con ORCID y ROR, siglas, glosario, referencias, financiamiento) se
conserva tal cual al guardar: editar el título no borra el glosario.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from jats_pub.canonico.bibliografia import claves_bibtex
from jats_pub.estilos import ESTILOS
from jats_pub.libros.cargar import leer_pieza
from jats_pub.libros.docbook import ids_de_piezas
from jats_pub.libros.indice import terminos_sin_aparicion
from jats_pub.libros.modelos import (
    Encuadernacion,
    EntradaGlosario,
    EntradaIndice,
    Libro,
    Sigla,
    TipoLibro,
    TipoPieza,
)
from jats_pub.libros.thoth import revisar_thoth
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.financiador import Financiador
from jats_pub.modelos.referencia import Referencia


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
    ficha: dict,
    valores: dict[str, str],
    filas: list[dict[str, str]],
    origen: list[int | None],
    listas: dict[str, list[dict]] | None = None,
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
    for clave, entradas in (listas or {}).items():
        if entradas:
            nueva[clave] = copy.deepcopy(entradas)
        else:
            nueva.pop(clave, None)
    return nueva


# -- Listas: autores, siglas, glosario, referencias, financiamiento -------------


@dataclass(frozen=True)
class Lista:
    clave: str
    titulo: str
    modelo: type
    describir: Callable[[dict], str]


def _describir_autor(d: dict) -> str:
    texto = f"{d.get('nombre', '')} {d.get('apellido', '')}".strip()
    rol = d.get("rol", "author")
    if rol != "author":
        texto += f" [{rol}]"
    if d.get("orcid"):
        texto += f" ({d['orcid']})"
    return texto


def _describir_sigla(d: dict) -> str:
    texto = f"{d.get('sigla', '')} – {d.get('desarrollo', '')}"
    return texto + (f" [{d['idioma']}]" if d.get("idioma") else "")


def _describir_glosario(d: dict) -> str:
    texto = f"{d.get('termino', '')}: {d.get('definicion', '')}"
    if d.get("vease"):
        texto += f" (véase {', '.join(d['vease'])})"
    return texto


def _describir_indice(d: dict) -> str:
    texto = d.get("termino", "")
    if d.get("formas"):
        texto += f" ({'; '.join(d['formas'])})"
    if d.get("vease"):
        texto += f" → véase {', '.join(d['vease'])}"
    return texto


def _describir_referencia(d: dict) -> str:
    return f"{d.get('autores', '')} ({d.get('anio', '')}). {d.get('titulo', '')}"


def _describir_financiador(d: dict) -> str:
    texto = d.get("nombre", "")
    if d.get("numero_proyecto"):
        texto += f" – proyecto {d['numero_proyecto']}"
    return texto


LISTAS: tuple[Lista, ...] = (
    Lista("autores", "Autores", Autor, _describir_autor),
    Lista("siglas", "Siglas", Sigla, _describir_sigla),
    Lista("glosario", "Glosario", EntradaGlosario, _describir_glosario),
    Lista("indice", "Índice", EntradaIndice, _describir_indice),
    Lista("referencias", "Referencias", Referencia, _describir_referencia),
    Lista("financiamiento", "Financiamiento", Financiador, _describir_financiador),
)


# Listas cuyas entradas remiten unas a otras por el término («véase»).
CON_REMISIONES = frozenset({"glosario", "indice"})


def entrada_a_dict(modelo) -> dict:
    """Modelo pydantic -> dict para el YAML, sin campos vacíos."""
    return modelo.model_dump(mode="json", exclude_none=True, exclude_defaults=True)


def descripciones_referencias(referencias: list[dict]) -> list[str]:
    """Texto de cada referencia con la clave con que se cita (@Clave).

    La clave sale del primer apellido y el año: si se corrigen, cambia, y las
    citas del texto dejan de apuntar. Mostrarla evita la sorpresa.
    """
    try:
        claves = claves_bibtex([Referencia(**r) for r in referencias])
    except (ValidationError, TypeError):
        return [_describir_referencia(r) for r in referencias]
    return [f"@{c} — {_describir_referencia(r)}" for c, r in zip(claves, referencias, strict=True)]


def renombrar_termino(glosario: list[dict], viejo: str, nuevo: str) -> list[dict]:
    """Renombra una entrada y las remisiones «véase» que apuntan a ella."""
    resultado = copy.deepcopy(glosario)
    if viejo == nuevo:
        return resultado
    for entrada in resultado:
        if entrada.get("vease"):
            entrada["vease"] = [nuevo if v == viejo else v for v in entrada["vease"]]
    return resultado


def quitar_termino(glosario: list[dict], indice: int) -> list[dict]:
    """Quita una entrada y las remisiones que apuntaban a ella."""
    resultado = copy.deepcopy(glosario)
    termino = resultado.pop(indice).get("termino")
    for entrada in resultado:
        if entrada.get("vease"):
            entrada["vease"] = [v for v in entrada["vease"] if v != termino]
            if not entrada["vease"]:
                del entrada["vease"]
    return resultado


# Cita de pandoc: @Clave al comienzo, tras espacio, corchete, punto y coma o
# guion (supresión del autor). Así no se toma el dominio de un correo.
_CITA_RE = re.compile(r"(?:^|(?<=[\s\[;(-]))@([A-Za-z][\w:-]*\w)", re.MULTILINE)
# Referencias cruzadas de Quarto, que también empiezan con @.
_REFERENCIA_CRUZADA = ("fig-", "tbl-", "sec-", "eq-", "lst-", "thm-")


def citas_sin_referencia(libro: Libro, carpeta: Path) -> list[str]:
    """Citas @Clave del texto que no corresponden a ninguna referencia."""
    conocidas = set(claves_bibtex(libro.referencias))
    problemas = []
    for pieza in libro.piezas:
        if not pieza.archivo or not (carpeta / pieza.archivo).exists():
            continue
        texto = leer_pieza(pieza, carpeta)
        faltan = []
        for clave in _CITA_RE.findall(texto):
            if clave.startswith(_REFERENCIA_CRUZADA) or clave in conocidas or clave in faltan:
                continue
            faltan.append(clave)
        if faltan:
            problemas.append(
                f"«{pieza.titulo_visible}» cita sin referencia: "
                + ", ".join(f"@{c}" for c in faltan)
            )
    return problemas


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
    if carpeta is not None:
        lineas += [f"  - {p}" for p in citas_sin_referencia(libro, carpeta)]
        lineas += [
            f"  - aviso: el término del índice «{t}» no aparece en el texto"
            for t in terminos_sin_aparicion(libro, carpeta, ids_de_piezas(libro))
        ]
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
