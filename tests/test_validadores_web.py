"""Validadores de EPUB y HTML: instalación fija y verificada, lectura de
informes, y separación de los avisos que vienen de la plantilla de Quarto."""

import base64
import hashlib
import io
import tarfile
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from jats_pub import validadores_web as vw
from jats_pub.canonico.generar_qmd import construir_qmd
from tests.test_canonico import _articulo_demo

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "libro_demo"


@pytest.fixture
def sin_herramientas(tmp_path, monkeypatch):
    monkeypatch.setenv("JATS_PUB_HERRAMIENTAS", str(tmp_path / "herramientas"))
    return tmp_path / "herramientas"


def _zip(archivos: dict[str, bytes]) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as zf:
        for nombre, datos in archivos.items():
            zf.writestr(nombre, datos)
    return memoria.getvalue()


def _tgz(archivos: dict[str, bytes]) -> bytes:
    memoria = io.BytesIO()
    with tarfile.open(fileobj=memoria, mode="w:gz") as tf:
        for nombre, datos in archivos.items():
            info = tarfile.TarInfo(nombre)
            info.size = len(datos)
            tf.addfile(info, io.BytesIO(datos))
    return memoria.getvalue()


def _falsa(monkeypatch, nombre: str, datos: bytes, algoritmo: str, jar: str):
    if algoritmo == "sha256":
        resumen = hashlib.sha256(datos).hexdigest()
    else:
        resumen = base64.b64encode(hashlib.sha512(datos).digest()).decode()
    falsa = replace(vw.HERRAMIENTAS[nombre], algoritmo=algoritmo, hash_esperado=resumen, jar=jar)
    monkeypatch.setitem(vw.HERRAMIENTAS, nombre, falsa)
    return falsa


# -- Instalación ----------------------------------------------------------------


def test_instala_zip_con_hash_correcto_y_no_repite(sin_herramientas, monkeypatch) -> None:
    datos = _zip({"epubcheck/epubcheck.jar": b"jar"})
    _falsa(monkeypatch, "epubcheck", datos, "sha256", "epubcheck/epubcheck.jar")
    llamadas = []

    def descargar(url):
        llamadas.append(url)
        return datos

    ruta = vw.instalar("epubcheck", descargar=descargar)
    assert ruta.read_bytes() == b"jar"
    assert vw.localizar("epubcheck") == ruta
    vw.instalar("epubcheck", descargar=descargar)
    assert len(llamadas) == 1  # ya instalado: no vuelve a descargar


def test_instala_tgz_con_integrity_de_npm(sin_herramientas, monkeypatch) -> None:
    datos = _tgz({"package/build/dist/vnu.jar": b"vnu"})
    _falsa(monkeypatch, "vnu", datos, "sha512", "package/build/dist/vnu.jar")
    assert vw.instalar("vnu", descargar=lambda _url: datos).read_bytes() == b"vnu"


def test_hash_distinto_no_instala_nada(sin_herramientas, monkeypatch) -> None:
    _falsa(monkeypatch, "epubcheck", b"original", "sha256", "e/epubcheck.jar")
    alterado = _zip({"e/epubcheck.jar": b"otro"})
    with pytest.raises(vw.DescargaCorrupta, match="hash"):
        vw.instalar("epubcheck", descargar=lambda _url: alterado)
    assert vw.localizar("epubcheck") is None
    assert not any(sin_herramientas.glob("epubcheck-*"))


def test_rechaza_rutas_que_salen_de_la_carpeta(sin_herramientas, monkeypatch) -> None:
    datos = _zip({"../../fuera.jar": b"x", "e/epubcheck.jar": b"jar"})
    _falsa(monkeypatch, "epubcheck", datos, "sha256", "e/epubcheck.jar")
    with pytest.raises(vw.DescargaCorrupta, match="peligrosa"):
        vw.instalar("epubcheck", descargar=lambda _url: datos)


def test_archivo_sin_el_jar_esperado(sin_herramientas, monkeypatch) -> None:
    datos = _zip({"otra/cosa.txt": b"x"})
    _falsa(monkeypatch, "epubcheck", datos, "sha256", "e/epubcheck.jar")
    with pytest.raises(vw.DescargaCorrupta, match="no trae"):
        vw.instalar("epubcheck", descargar=lambda _url: datos)


def test_herramienta_desconocida() -> None:
    with pytest.raises(vw.HerramientaDesconocida, match="epubcheck, vnu"):
        vw.localizar("tidy")


def test_versiones_fijas_y_hash_declarado() -> None:
    for herramienta in vw.HERRAMIENTAS.values():
        assert herramienta.version in herramienta.url
        assert "latest" not in herramienta.url
        assert len(herramienta.hash_esperado) in (64, 88)


# -- Informe --------------------------------------------------------------------


def test_sin_herramienta_avisa_pero_no_hace_fallar(sin_herramientas) -> None:
    resultado = vw.validar_epub(MUESTRA / "no-importa.epub")
    assert not resultado.disponible
    assert not vw.falla(resultado)
    assert vw.lineas_validacion_web(resultado, "epub") == [
        "[epub] sin validar: epubcheck no está instalado: jats-pub instalar epubcheck"
    ]


def test_errores_del_contenido_hacen_fallar_y_la_plantilla_no() -> None:
    resultado = vw.ResultadoValidacionWeb(
        herramienta="vnu",
        errores=["cap.html:3: Element “p” not allowed"],
        de_plantilla=["Attribute “append-hash” not allowed on element “link”"],
    )
    assert vw.falla(resultado)
    lineas = vw.lineas_validacion_web(resultado, "html")
    assert lineas[0] == "[html] INVÁLIDO (Nu Html Checker):"
    assert "plantilla de Quarto" in lineas[-1]
    assert not vw.falla(vw.ResultadoValidacionWeb(herramienta="vnu", de_plantilla=["x"]))
    assert not vw.falla(None)


@pytest.mark.parametrize(
    ("mensaje", "de_plantilla"),
    [
        ("Attribute “append-hash” not allowed on element “link” at this point.", True),
        ("The “type” attribute is unnecessary for JavaScript resources.", True),
        ("Document uses the Unicode Private Use Area(s), which should not be used", True),
        ("Duplicate ID “fig-1”.", False),
        ("This document appears to be written in Spanish but the “html” start tag", False),
    ],
)
def test_clasifica_mensajes_de_la_plantilla(mensaje: str, de_plantilla: bool) -> None:
    assert vw._es_de_plantilla(mensaje) is de_plantilla


# -- Con las herramientas reales (si están instaladas) ---------------------------

requiere_epubcheck = pytest.mark.skipif(
    vw.localizar("epubcheck") is None, reason="EPUBCheck no instalado (jats-pub instalar)"
)
requiere_vnu = pytest.mark.skipif(
    vw.localizar("vnu") is None, reason="vnu no instalado (jats-pub instalar)"
)


@requiere_epubcheck
def test_epubcheck_detecta_un_epub_roto(tmp_path: Path) -> None:
    roto = tmp_path / "roto.epub"
    with zipfile.ZipFile(roto, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", "<container/>")
    resultado = vw.validar_epub(roto)
    assert resultado.disponible
    assert vw.falla(resultado)
    assert resultado.errores


@requiere_vnu
def test_vnu_valida_html_y_separa_lo_que_falla(tmp_path: Path) -> None:
    bueno = tmp_path / "bueno.html"
    bueno.write_text(
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>T</title>'
        "</head><body><p>Hola</p></body></html>",
        encoding="utf-8",
    )
    assert vw.validar_html(bueno).valido
    malo = tmp_path / "malo.html"
    malo.write_text(
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>T</title>'
        '</head><body><p id="a">x</p><p id="a">y</p></body></html>',
        encoding="utf-8",
    )
    resultado = vw.validar_html(malo)
    assert vw.falla(resultado)
    assert any("malo.html" in e and "Duplicate ID" in e for e in resultado.errores)


# -- Idioma del documento -------------------------------------------------------


def test_construir_qmd_declara_el_idioma() -> None:
    def frontmatter(qmd: str) -> dict:
        return yaml.safe_load(qmd.split("---")[1])

    assert frontmatter(construir_qmd(_articulo_demo(), "x", idioma="es"))["lang"] == "es"
    assert "lang" not in frontmatter(construir_qmd(_articulo_demo(), "x"))
