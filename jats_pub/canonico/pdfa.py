"""Generacion y validacion del PDF/A-2b para repositorio.

gbpublisher lo resuelve con un script Lua que regenera el PDF desde el .tex.
Aqui se genera nativo: el paquete LaTeX `pdfx` (con XeLaTeX como motor — pdfx
es incompatible con el LuaTeX moderno de TinyTeX por usar \\shellescape) emite
directamente un PDF/A-2b con perfil de color y fuentes embebidas, y veraPDF
(el validador oficial del estandar, instalado via `quarto install verapdf`)
confirma la conformidad. Mismo contenido visual que el PDF de lectura;
metadatos XMP autodeclarativos para el cosechador del repositorio.
"""

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from jats_pub.canonico.generar_qmd import construir_qmd
from jats_pub.canonico.render import renderizar_a_archivo
from jats_pub.entorno import localizar_java, localizar_verapdf
from jats_pub.modelos.articulo import Articulo

_NOMBRE_HEADER = "pdfa_header.tex"
# pdfx lee los metadatos XMP de \jobname.xmpdata; Quarto compila articulo.qmd
# asi que el jobname es "articulo".
_NOMBRE_XMPDATA = "articulo.xmpdata"


@dataclass(frozen=True)
class ResultadoValidacionPdfa:
    valido: bool
    detalle: str


_REEMPLAZOS_LATEX = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_ESPECIALES_LATEX = re.compile("|".join(re.escape(c) for c in _REEMPLAZOS_LATEX))


def _escapar_latex(texto: str) -> str:
    """Escapa texto para los metadatos XMP de pdfx.

    El reemplazo se hace en una sola pasada: reemplazar caracter por caracter
    volvia a escapar las llaves de `\\textbackslash{}`. Los saltos de linea
    (titulo escrito en dos renglones en el YAML) se convierten en un espacio:
    una linea en blanco cortaria el argumento de \\Title, y gbpublisher
    0.0.485 corrigio justo ese caso («libroen» en los metadatos).
    """
    texto = " ".join(texto.split())
    return _ESPECIALES_LATEX.sub(lambda m: _REEMPLAZOS_LATEX[m.group(0)], texto)


def _generar_xmpdata(articulo: Articulo, idioma: str) -> str:
    autores = r"\sep ".join(_escapar_latex(a.nombre_completo) for a in articulo.autores)
    lineas = [
        rf"\Title{{{_escapar_latex(articulo.titulo)}}}",
        rf"\Author{{{autores}}}",
        rf"\Language{{{idioma}}}",
    ]
    if articulo.palabras_clave_es:
        palabras = r"\sep ".join(_escapar_latex(p) for p in articulo.palabras_clave_es)
        lineas.append(rf"\Keywords{{{palabras}}}")
    if articulo.doi:
        lineas.append(rf"\Doi{{{_escapar_latex(articulo.doi)}}}")
    return "\n".join(lineas) + "\n"


def generar_pdfa(
    articulo: Articulo,
    cuerpo_markdown: str,
    destino: Path,
    ruta_bib: Path | None = None,
    idioma: str = "es-CO",
    csl: Path | None = None,
) -> Path:
    """Genera un PDF/A-2b del articulo en `destino`."""
    formato_pdfa = {
        "pdf": {
            "pdf-engine": "xelatex",
            "include-in-header": _NOMBRE_HEADER,
        }
    }
    qmd = construir_qmd(
        articulo,
        cuerpo_markdown,
        ruta_bib=ruta_bib.name if ruta_bib else None,
        formato=formato_pdfa,
        csl=csl,
        idioma=idioma,
    )
    archivos_extra = {
        _NOMBRE_HEADER: "\\usepackage[a-2b,mathxmp]{pdfx}\n",
        _NOMBRE_XMPDATA: _generar_xmpdata(articulo, idioma),
    }
    return renderizar_a_archivo(
        qmd, "pdf", destino, ruta_bib=ruta_bib, archivos_extra=archivos_extra
    )


def validar_pdfa(ruta_pdf: Path) -> ResultadoValidacionPdfa:
    """Valida conformidad PDF/A-2b con veraPDF (el validador oficial del estandar).

    veraPDF es un .bat que invoca `java` por su cuenta: se le antepone al PATH
    del subproceso la carpeta del java localizado (portatil o del sistema),
    sin tocar el PATH del proceso de jats-pub.
    """
    verapdf = localizar_verapdf()
    java_bin = localizar_java().parent
    entorno = dict(os.environ)
    entorno["PATH"] = f"{java_bin}{os.pathsep}{entorno.get('PATH', '')}"

    resultado = subprocess.run(
        [str(verapdf), "--format", "text", "-f", "2b", str(ruta_pdf)],
        capture_output=True,
        text=True,
        env=entorno,
        check=False,
    )
    salida = (resultado.stdout or "") + (resultado.stderr or "")
    valido = salida.strip().startswith("PASS")
    return ResultadoValidacionPdfa(valido=valido, detalle=salida.strip()[:500])
