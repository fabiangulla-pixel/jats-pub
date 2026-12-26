"""Validación de EPUB (EPUBCheck, W3C) y HTML (Nu Html Checker, W3C).

gbpublisher valida el EPUB con EPUBCheck y el HTML con vnu. Aquí se hace lo
mismo, con dos diferencias:

- Las herramientas se instalan solas (`jats-pub instalar epubcheck|vnu`), en
  versiones fijas y con el hash comprobado antes de descomprimir: la misma
  versión da el mismo veredicto hoy y dentro de un año.
- vnu se queja de cosas que vienen de la plantilla de Quarto (atributos de su
  buscador, iconos de Bootstrap) y que el editor no puede corregir. Esos
  mensajes se separan como «plantilla» y no hacen fallar el libro; lo que
  viene del contenido, sí.

Ninguna de las dos es obligatoria: si falta, el informe lo dice y sigue.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from jats_pub.entorno import HerramientaNoEncontrada, localizar_java


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    descripcion: str
    version: str
    url: str
    algoritmo: str  # "sha256" (hex) o "sha512" (base64, formato integrity de npm)
    hash_esperado: str
    jar: str  # ruta del .jar dentro de lo descomprimido

    @property
    def carpeta(self) -> Path:
        return carpeta_herramientas() / f"{self.nombre}-{self.version}"

    @property
    def ruta_jar(self) -> Path:
        return self.carpeta / self.jar


HERRAMIENTAS: dict[str, Herramienta] = {
    "epubcheck": Herramienta(
        nombre="epubcheck",
        descripcion="EPUBCheck (W3C), validador oficial de EPUB",
        version="5.4.0",
        url="https://github.com/w3c/epubcheck/releases/download/v5.4.0/epubcheck-5.4.0.zip",
        algoritmo="sha256",
        hash_esperado="33350c61038e71dfb3d45a76aed04bf5481e6d5500cb780f6e98db8bbd15a28c",
        jar="epubcheck-5.4.0/epubcheck.jar",
    ),
    # vnu no publica versiones numeradas en GitHub desde 2020 (solo «latest»,
    # que cambia): el paquete npm vnu-jar sí, con hash de integridad.
    "vnu": Herramienta(
        nombre="vnu",
        descripcion="Nu Html Checker (W3C), validador de HTML",
        version="26.12.22",
        url="https://registry.npmjs.org/vnu-jar/-/vnu-jar-26.12.22.tgz",
        algoritmo="sha512",
        hash_esperado=(
            "2wQDd2KJux5itvgwh+f1uND8lwLHFhfOgLL8TrXzgKxr4erSnTvJoijp+TyWm2pjcd1zofj4vHaFmjQEcW256Q=="
        ),
        jar="package/build/dist/vnu.jar",
    ),
}


class HerramientaDesconocida(ValueError):
    pass


class DescargaCorrupta(RuntimeError):
    pass


def carpeta_herramientas() -> Path:
    propia = os.environ.get("JATS_PUB_HERRAMIENTAS")
    return Path(propia) if propia else Path.home() / ".jats-pub" / "herramientas"


def _herramienta(nombre: str) -> Herramienta:
    try:
        return HERRAMIENTAS[nombre]
    except KeyError:
        raise HerramientaDesconocida(
            f"Herramienta desconocida: {nombre!r}. Disponibles: {', '.join(HERRAMIENTAS)}"
        ) from None


def localizar(nombre: str) -> Path | None:
    ruta = _herramienta(nombre).ruta_jar
    return ruta if ruta.is_file() else None


# -- Instalación ----------------------------------------------------------------


def _hash_coincide(datos: bytes, herramienta: Herramienta) -> bool:
    if herramienta.algoritmo == "sha256":
        return hashlib.sha256(datos).hexdigest() == herramienta.hash_esperado
    resumen = base64.b64encode(hashlib.sha512(datos).digest()).decode()
    return resumen == herramienta.hash_esperado


def _dentro_de(base: Path, nombre: str) -> bool:
    destino = (base / nombre).resolve()
    return destino == base.resolve() or base.resolve() in destino.parents


def _descomprimir(archivo: Path, destino: Path) -> None:
    """Descomprime rechazando rutas que salgan de `destino` (zip slip)."""
    if zipfile.is_zipfile(archivo):
        with zipfile.ZipFile(archivo) as zf:
            for nombre in zf.namelist():
                if not _dentro_de(destino, nombre):
                    raise DescargaCorrupta(f"Ruta peligrosa en el archivo: {nombre}")
            zf.extractall(destino)
        return
    with tarfile.open(archivo, "r:gz") as tf:
        tf.extractall(destino, filter="data")


def instalar(
    nombre: str,
    progreso: Callable[[str], None] | None = None,
    descargar: Callable[[str], bytes] | None = None,
) -> Path:
    """Descarga, comprueba el hash y descomprime. Devuelve la ruta del .jar.

    Si ya está instalada no descarga nada. `descargar` permite probar sin red.
    """
    herramienta = _herramienta(nombre)
    avisar = progreso or (lambda _texto: None)
    if herramienta.ruta_jar.is_file():
        avisar(f"{herramienta.nombre} {herramienta.version} ya estaba instalado")
        return herramienta.ruta_jar
    avisar(f"Descargando {herramienta.descripcion} {herramienta.version}…")
    datos = (descargar or _descargar)(herramienta.url)
    if not _hash_coincide(datos, herramienta):
        raise DescargaCorrupta(
            f"El hash de {herramienta.url} no coincide con el esperado: "
            "descarga incompleta o alterada. No se instaló nada."
        )
    herramienta.carpeta.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=herramienta.carpeta.parent) as temporal:
        archivo = Path(temporal) / Path(herramienta.url).name
        archivo.write_bytes(datos)
        provisional = Path(temporal) / "contenido"
        _descomprimir(archivo, provisional)
        if not (provisional / herramienta.jar).is_file():
            raise DescargaCorrupta(f"El archivo descargado no trae {herramienta.jar}")
        shutil.rmtree(herramienta.carpeta, ignore_errors=True)
        provisional.rename(herramienta.carpeta)
    avisar(f"Instalado en {herramienta.carpeta}")
    return herramienta.ruta_jar


def _descargar(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as respuesta:  # noqa: S310 (URL fija)
        return respuesta.read()


# -- Validación -----------------------------------------------------------------


@dataclass
class ResultadoValidacionWeb:
    herramienta: str
    disponible: bool = True
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    de_plantilla: list[str] = field(default_factory=list)
    detalle: str = ""

    @property
    def valido(self) -> bool:
        return self.disponible and not self.errores and not self.detalle


def _no_disponible(nombre: str) -> ResultadoValidacionWeb:
    return ResultadoValidacionWeb(
        herramienta=nombre,
        disponible=False,
        detalle=f"{nombre} no está instalado: jats-pub instalar {nombre}",
    )


def _java() -> Path | None:
    try:
        return localizar_java()
    except HerramientaNoEncontrada:
        return None


def validar_epub(ruta: Path) -> ResultadoValidacionWeb:
    jar, java = localizar("epubcheck"), _java()
    if jar is None or java is None:
        resultado = _no_disponible("epubcheck")
        if java is None:
            resultado.detalle = "Falta Java para correr EPUBCheck"
        return resultado
    with tempfile.TemporaryDirectory() as temporal:
        informe = Path(temporal) / "epubcheck.json"
        proceso = subprocess.run(
            [str(java), "-jar", str(jar), str(ruta), "--json", str(informe)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if not informe.is_file():
            return ResultadoValidacionWeb(
                herramienta="epubcheck",
                detalle=(proceso.stderr or proceso.stdout).strip()[:1500]
                or "EPUBCheck no produjo informe",
            )
        datos = json.loads(informe.read_text(encoding="utf-8"))
    resultado = ResultadoValidacionWeb(herramienta="epubcheck")
    for mensaje in datos.get("messages", []):
        lugares = [
            f"{lugar.get('path')}:{lugar.get('line')}"
            for lugar in mensaje.get("locations", [])[:2]
            if lugar.get("path")
        ]
        texto = f"{mensaje.get('ID')}: {mensaje.get('message')}"
        if lugares:
            texto += f" ({', '.join(lugares)})"
        if mensaje.get("severity") in ("FATAL", "ERROR"):
            resultado.errores.append(texto)
        elif mensaje.get("severity") == "WARNING":
            resultado.avisos.append(texto)
    return resultado


# Mensajes de vnu que vienen de la plantilla HTML de Quarto, no del contenido.
_PLANTILLA_QUARTO = tuple(
    re.compile(patron)
    for patron in (
        r"Attribute “append-hash” not allowed",  # buscador de Quarto
        r"The “type” attribute is unnecessary for JavaScript",
        r"The “button” role is unnecessary for element “button”",
        r"Unicode Private Use Area",  # iconos de Bootstrap
    )
)


def _es_de_plantilla(mensaje: str) -> bool:
    return any(patron.search(mensaje) for patron in _PLANTILLA_QUARTO)


def validar_html(ruta: Path) -> ResultadoValidacionWeb:
    """Valida un .html o todos los .html de una carpeta (el libro en HTML)."""
    jar, java = localizar("vnu"), _java()
    if jar is None or java is None:
        resultado = _no_disponible("vnu")
        if java is None:
            resultado.detalle = "Falta Java para correr vnu"
        return resultado
    proceso = subprocess.run(
        [str(java), "-jar", str(jar), "--format", "json", "--skip-non-html", str(ruta)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    try:
        datos = json.loads(proceso.stderr)
    except json.JSONDecodeError:
        return ResultadoValidacionWeb(
            herramienta="vnu", detalle=(proceso.stderr or proceso.stdout).strip()[:1500]
        )
    base = ruta if ruta.is_dir() else ruta.parent
    resultado = ResultadoValidacionWeb(herramienta="vnu")
    vistos: set[str] = set()
    for mensaje in datos.get("messages", []):
        texto_mensaje = mensaje.get("message", "")
        if _es_de_plantilla(texto_mensaje):
            if texto_mensaje not in vistos:
                vistos.add(texto_mensaje)
                resultado.de_plantilla.append(texto_mensaje)
            continue
        archivo = mensaje.get("url", "").removeprefix("file:/")
        nombre = Path(archivo).name if archivo else base.name
        texto = f"{nombre}:{mensaje.get('lastLine', '?')}: {texto_mensaje}"
        if mensaje.get("type") in ("error", "non-document-error"):
            resultado.errores.append(texto)
        else:
            resultado.avisos.append(texto)
    return resultado


def lineas_validacion_web(resultado: ResultadoValidacionWeb, formato: str) -> list[str]:
    """Líneas del informe, iguales para artículos y libros."""
    etiqueta = f"[{formato}]"
    nombre = "EPUBCheck" if resultado.herramienta == "epubcheck" else "Nu Html Checker"
    if not resultado.disponible:
        return [f"{etiqueta} sin validar: {resultado.detalle}"]
    if resultado.detalle:
        return [f"{etiqueta} no se pudo validar con {nombre}: {resultado.detalle}"]
    if resultado.valido:
        lineas = [f"{etiqueta} VÁLIDO ({nombre})"]
    else:
        lineas = [f"{etiqueta} INVÁLIDO ({nombre}):"]
        lineas += [f"  - {e}" for e in resultado.errores[:20]]
        if len(resultado.errores) > 20:
            lineas.append(f"  … y {len(resultado.errores) - 20} errores más")
    lineas += [f"  - aviso: {a}" for a in resultado.avisos[:10]]
    if resultado.de_plantilla:
        lineas.append(
            f"  ({len(resultado.de_plantilla)} tipos de aviso vienen de la plantilla "
            "de Quarto y no del contenido)"
        )
    return lineas


def falla(resultado: ResultadoValidacionWeb | None) -> bool:
    """Falla solo si se pudo validar y hubo errores: si falta la herramienta, no."""
    return bool(resultado and resultado.disponible and not resultado.valido)
