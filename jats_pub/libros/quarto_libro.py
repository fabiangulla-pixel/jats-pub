"""PDF, HTML y EPUB del libro con un proyecto Quarto de tipo «book».

El proyecto se arma en una carpeta temporal:
- página legal (créditos) generada desde la ficha, con el ISBN rotulado por
  formato como en gbpublisher 0.0.485 («impreso y PDF», «EPUB»);
- una .qmd por pieza, agrupadas en partes;
- siglas y glosario en párrafo francés con raya, con remisiones «véase»
  enlazadas;
- bibliografía completa del libro;
- índice analítico (jats_pub.libros.indice).

El párrafo francés se resuelve con un filtro Lua propio para el PDF y con CSS
para HTML y EPUB.
"""

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from jats_pub.canonico.bibliografia import referencias_a_bibtex
from jats_pub.canonico.pdfa import _escapar_latex
from jats_pub.entorno import localizar_quarto
from jats_pub.estilos import ruta_csl
from jats_pub.libros.cargar import leer_pieza
from jats_pub.libros.docbook import ids_de_piezas, slug
from jats_pub.libros.indice import CABECERA_LATEX, cuerpo_indice, filtro_lua
from jats_pub.libros.modelos import Libro, Pieza, TipoPieza
from jats_pub.licencias import buscar_licencia, url_licencia
from jats_pub.modelos.autor import RolContribuyente

FORMATOS_LIBRO = ("pdf", "pdfa", "html", "epub")
_NOMBRE_SALIDA = "libro"

_CSS = """
.frances p { padding-left: 2em; text-indent: -2em; margin: 0 0 .4em 0; }
.legal p { margin: 0 0 .3em 0; }
.autoria-pieza { font-style: italic; margin-bottom: 1.5em; }
"""

# Filtro Lua propio: en LaTeX, cada parrafo de un div .frances lleva sangria
# francesa (la primera linea sale al margen, las siguientes entran 2em).
_FILTRO_FRANCES = r"""
function Div(div)
  if not div.classes:includes("frances") or not FORMAT:match("latex") then
    return nil
  end
  local bloques = { pandoc.RawBlock("latex", "\\begingroup\\setlength{\\parindent}{0pt}") }
  for _, bloque in ipairs(div.content) do
    if bloque.t == "Para" then
      table.insert(bloque.content, 1, pandoc.RawInline("latex", "\\hangindent=2em\\hangafter=1 "))
    end
    table.insert(bloques, bloque)
  end
  table.insert(bloques, pandoc.RawBlock("latex", "\\endgroup"))
  return bloques
end
"""

_ROTULO_ROL = {
    RolContribuyente.EDITOR: "Edición",
    RolContribuyente.TRADUCTOR: "Traducción",
    RolContribuyente.PROLOGUISTA: "Prólogo",
    RolContribuyente.EPILOGUISTA: "Epílogo",
    RolContribuyente.AUTOR_INTRODUCCION: "Introducción",
    RolContribuyente.ANOTADOR: "Notas",
    RolContribuyente.COMENTARISTA: "Comentarios",
}


class RenderLibroFallido(RuntimeError):
    """Quarto terminó con error al componer el libro."""


@dataclass
class SalidasLibro:
    archivos: dict[str, Path] = field(default_factory=dict)


def _lineas_isbn(libro: Libro) -> list[str]:
    lineas = []
    if libro.isbn_impreso and not libro.isbn_pdf:
        lineas.append(f"ISBN impreso y PDF: {libro.isbn_impreso}")
    else:
        if libro.isbn_impreso:
            lineas.append(f"ISBN impreso: {libro.isbn_impreso}")
        if libro.isbn_pdf:
            lineas.append(f"ISBN PDF: {libro.isbn_pdf}")
    if libro.isbn_epub:
        lineas.append(f"ISBN EPUB: {libro.isbn_epub}")
    return lineas


def _lineas_legales(libro: Libro) -> list[str]:
    """Lineas de la pagina de creditos en Markdown: todo sale de la ficha,
    nada se inventa."""
    autores = [a for a in libro.autores if a.rol == RolContribuyente.AUTOR]
    lineas = [f"**{libro.titulo}**" + (f": {libro.subtitulo}" if libro.subtitulo else "")]
    if autores:
        lineas.append(", ".join(a.nombre_completo for a in autores))
    otros: dict[str, list[str]] = {}
    for persona in libro.autores:
        if persona.rol in _ROTULO_ROL:
            otros.setdefault(_ROTULO_ROL[persona.rol], []).append(persona.nombre_completo)
    lineas += [f"{rotulo}: {', '.join(nombres)}" for rotulo, nombres in otros.items()]
    if libro.titulo_original:
        lineas.append(f"Título original: *{libro.titulo_original}*")
    if libro.coleccion:
        texto = f"Colección {libro.coleccion.nombre}"
        if libro.coleccion.numero:
            texto += f", n.º {libro.coleccion.numero}"
        lineas.append(texto)
    lineas.append(f"{libro.edicion}.ª edición" + (f", {libro.anio}" if libro.anio else ""))
    pie = libro.editorial + (f", {libro.lugar}" if libro.lugar else "")
    lineas.append(pie)
    lineas += _lineas_isbn(libro)
    if libro.doi:
        lineas.append(f"DOI: <https://doi.org/{libro.doi}>")
    if libro.thema:
        lineas.append(f"Thema: {', '.join(libro.thema)}")
    if libro.titular_derechos and libro.anio:
        lineas.append(f"© {libro.anio}, {libro.titular_derechos}")
    licencia = buscar_licencia(libro.licencia)
    if licencia:
        url = url_licencia(libro.licencia)
        lineas.append(f"Esta obra se publica bajo licencia {licencia.nombre} (<{url}>).")
    for financiador in libro.financiamiento:
        texto = f"Financiado por {financiador.nombre}"
        if financiador.numero_proyecto:
            texto += f", proyecto {financiador.numero_proyecto}"
        lineas.append(texto + ".")
    return lineas


def pagina_legal(libro: Libro) -> str:
    """index.qmd del proyecto: los creditos en HTML y EPUB. En el PDF van al
    reverso de la portada (ver `creditos_latex`), asi que aqui se ocultan."""
    cuerpo = "\n\n".join(_lineas_legales(libro))
    return (
        '::: {.content-visible unless-format="pdf"}\n'
        f"# Créditos {{.unnumbered .unlisted}}\n\n::: {{.legal}}\n{cuerpo}\n:::\n:::\n"
    )


_URL_MD_RE = re.compile(r"<(https?://[^>]+)>")


def _linea_a_latex(linea: str) -> str:
    """Una linea de creditos en Markdown (negrita, cursiva, <url>) a LaTeX."""
    urls = _URL_MD_RE.findall(linea)
    texto = _URL_MD_RE.sub(lambda m: f"\x00{urls.index(m.group(1))}\x00", linea)
    texto = re.sub(r"\*\*(.+?)\*\*", "\x01\\1\x02", texto)
    texto = re.sub(r"\*(.+?)\*", "\x03\\1\x04", texto)
    texto = _escapar_latex(texto)
    texto = texto.replace("\x01", r"\textbf{").replace("\x02", "}")
    texto = texto.replace("\x03", r"\emph{").replace("\x04", "}")
    return re.sub(r"\x00(\d+)\x00", lambda m: r"\url{" + urls[int(m.group(1))] + "}", texto)


def creditos_latex(libro: Libro) -> str:
    """Pagina de creditos para el reverso de la portada del PDF."""
    lineas = [_linea_a_latex(linea) for linea in _lineas_legales(libro)]
    cuerpo = "\\par\\smallskip\n".join(lineas)
    return (
        "\\thispagestyle{empty}\n\\vspace*{\\fill}\n"
        "{\\footnotesize\\setlength{\\parindent}{0pt}\n"
        f"{cuerpo}\\par}}\n\\clearpage\n"
    )


def _cabecera_pieza(libro: Libro, pieza: Pieza, id_pieza: str) -> str:
    clases = "" if pieza.tipo in (TipoPieza.CAPITULO, TipoPieza.APENDICE) else " .unnumbered"
    if pieza.tipo == TipoPieza.DEDICATORIA:
        clases += " .unlisted"
    partes = [f"# {pieza.titulo_visible} {{#{id_pieza}{clases}}}"]
    if pieza.subtitulo:
        partes.append(f"*{pieza.subtitulo}*")
    if pieza.autores:
        nombres = ", ".join(a.nombre_completo for a in pieza.autores)
        partes.append(f"::: {{.autoria-pieza}}\n{nombres}\n:::")
    if pieza.titulo_original:
        original = pieza.titulo_original
        if pieza.subtitulo_original:
            original += f": {pieza.subtitulo_original}"
        traductores = [
            a.nombre_completo for a in libro.autores if a.rol == RolContribuyente.TRADUCTOR
        ]
        nota = f"Título original: *{original}*"
        if traductores:
            nota += f". Traducción de {', '.join(traductores)}"
        partes.append(f"::: {{.autoria-pieza}}\n{nota}.\n:::")
    return "\n\n".join(partes)


def _siglas(libro: Libro) -> str:
    entradas = []
    for sigla in sorted(libro.siglas, key=lambda s: s.sigla.upper()):
        desarrollo = sigla.desarrollo
        if sigla.idioma and sigla.idioma != libro.idioma:
            desarrollo = f"*{desarrollo}*"
        entradas.append(f"[**{sigla.sigla}**]{{#sigla-{slug(sigla.sigla)}}} – {desarrollo}")
    return "::: {.frances}\n" + "\n\n".join(entradas) + "\n:::\n"


def _glosario(libro: Libro) -> str:
    entradas = []
    for entrada in sorted(libro.glosario, key=lambda e: slug(e.termino)):
        texto = f"[**{entrada.termino}**]{{#glos-{slug(entrada.termino)}}} – {entrada.definicion}"
        if entrada.vease:
            remisiones = ", ".join(f"[{d}](#glos-{slug(d)})" for d in entrada.vease)
            texto += f" *Véase* {remisiones}."
        entradas.append(texto)
    return "::: {.frances}\n" + "\n\n".join(entradas) + "\n:::\n"


def _cuerpo_pieza(libro: Libro, pieza: Pieza, carpeta: Path, ids: list[str]) -> str:
    if pieza.tipo == TipoPieza.INDICE:
        return cuerpo_indice(libro, carpeta, ids)
    if pieza.tipo == TipoPieza.SIGLAS:
        return _siglas(libro)
    if pieza.tipo == TipoPieza.GLOSARIO:
        return _glosario(libro)
    if pieza.tipo == TipoPieza.BIBLIOGRAFIA:
        return "::: {#refs}\n:::\n"
    return leer_pieza(pieza, carpeta)


def xmpdata_libro(libro: Libro) -> str:
    """Metadatos XMP del PDF/A del libro, para pdfx (\\jobname.xmpdata)."""
    autores = [a for a in libro.autores if a.rol == RolContribuyente.AUTOR] or libro.editores
    lineas = [
        rf"\Title{{{_escapar_latex(libro.titulo)}}}",
        rf"\Author{{{r'\sep '.join(_escapar_latex(a.nombre_completo) for a in autores)}}}",
        rf"\Language{{{libro.idioma}}}",
        rf"\Publisher{{{_escapar_latex(libro.editorial)}}}",
    ]
    if libro.palabras_clave:
        palabras = r"\sep ".join(_escapar_latex(p) for p in libro.palabras_clave)
        lineas.append(rf"\Keywords{{{palabras}}}")
    if libro.resumen:
        lineas.append(rf"\Subject{{{_escapar_latex(libro.resumen)}}}")
    if libro.doi:
        lineas.append(rf"\Doi{{{_escapar_latex(libro.doi)}}}")
    url = url_licencia(libro.licencia)
    if url:
        lineas.append(rf"\CopyrightURL{{{url}}}")
    if libro.titular_derechos:
        lineas.append(rf"\Copyright{{{_escapar_latex(libro.titular_derechos)}}}")
    return "\n".join(lineas) + "\n"


def armar_proyecto(
    libro: Libro, carpeta: Path, destino: Path, para_pdf: bool = False, pdfa: bool = False
) -> Path:
    """Escribe el proyecto Quarto del libro en `destino` y devuelve su ruta.

    Quarto exige un index.qmd como primer capitulo. En HTML y EPUB es la
    pagina de creditos. En el PDF los creditos van al reverso de la portada,
    y el index.qmd es la primera pieza del libro: un index.qmd oculto dejaria
    una pagina «Créditos» vacia.
    """
    destino.mkdir(parents=True, exist_ok=True)
    if not para_pdf:
        (destino / "index.qmd").write_text(pagina_legal(libro), encoding="utf-8")
    (destino / "creditos.tex").write_text(creditos_latex(libro), encoding="utf-8")
    (destino / "estilos.css").write_text(_CSS, encoding="utf-8")
    shutil.copyfile(ruta_csl(libro.estilo_cita), destino / "estilo.csl")
    (destino / "frances.lua").write_text(_FILTRO_FRANCES, encoding="utf-8")
    filtros = ["frances.lua"]
    cabeceras = []
    if libro.indice:
        (destino / "indice.lua").write_text(filtro_lua(libro), encoding="utf-8")
        (destino / "indice_header.tex").write_text(CABECERA_LATEX, encoding="utf-8")
        # Antes que frances.lua, que deshace los div de siglas y glosario:
        # el filtro del índice los reconoce para no indexarlos.
        filtros.insert(0, "indice.lua")
        cabeceras.append("indice_header.tex")
    (destino / "referencias.bib").write_text(
        referencias_a_bibtex(libro.referencias), encoding="utf-8"
    )
    # Las imagenes de las piezas se buscan relativas a la carpeta del libro.
    for sub in carpeta.iterdir():
        if sub.is_dir() and sub.name not in ("_book", ".quarto"):
            shutil.copytree(sub, destino / sub.name, dirs_exist_ok=True)

    ids = dict(zip(map(id, libro.piezas), ids_de_piezas(libro), strict=True))
    capitulos: list = [] if para_pdf else ["index.qmd"]
    apendices: list[str] = []
    for nombre_parte, piezas in libro.partes():
        archivos = []
        for pieza in piezas:
            id_pieza = ids[id(pieza)]
            primera = para_pdf and pieza is libro.piezas[0]
            nombre = "index.qmd" if primera else f"{id_pieza}.qmd"
            texto = (
                _cabecera_pieza(libro, pieza, id_pieza)
                + "\n\n"
                + _cuerpo_pieza(libro, pieza, carpeta, list(ids.values()))
            )
            (destino / nombre).write_text(texto, encoding="utf-8")
            if pieza.tipo == TipoPieza.APENDICE:
                apendices.append(nombre)
            else:
                archivos.append(nombre)
        if nombre_parte and archivos:
            capitulos.append({"part": nombre_parte, "chapters": archivos})
        else:
            capitulos += archivos

    autores = [a.nombre_completo for a in libro.autores if a.rol == RolContribuyente.AUTOR]
    autores = autores or [a.nombre_completo for a in libro.editores]
    libro_yaml: dict = {
        "title": libro.titulo,
        "author": autores,
        "chapters": capitulos,
        "output-file": _NOMBRE_SALIDA,
    }
    if libro.subtitulo:
        libro_yaml["subtitle"] = libro.subtitulo
    if libro.fecha_publicacion:
        # En la portada va solo el anio. Se pasa la fecha completa con
        # date-format: un "2026" suelto Quarto lo lee como 1 de enero y, al
        # convertir la zona horaria, imprimia 2025-12-31.
        libro_yaml["date"] = libro.fecha_publicacion.isoformat()
        libro_yaml["date-format"] = "YYYY"
    if apendices:
        libro_yaml["appendices"] = apendices
    configuracion = {
        "project": {"type": "book", "output-dir": "_book"},
        "book": libro_yaml,
        "lang": libro.idioma,
        "bibliography": "referencias.bib",
        "csl": "estilo.csl",
        "nocite": "@*",
        "filters": filtros,
        "format": {
            "pdf": {
                "pdf-engine": "xelatex",
                "documentclass": "scrbook",
                "toc": True,
                "number-sections": True,
                "keywords": libro.palabras_clave,
                "include-before-body": "creditos.tex",
            },
            "html": {"css": "estilos.css", "number-sections": True},
            "epub": {"css": "estilos.css", "identifier": f"urn:isbn:{libro.isbn_epub}"}
            if libro.isbn_epub
            else {"css": "estilos.css"},
        },
    }
    if pdfa:
        # PDF/A-2b con pdfx (XeLaTeX), igual que los articulos: pdfx lee los
        # metadatos de <jobname>.xmpdata. En un proyecto book, Quarto compila
        # index.tex (jobname "index") y solo al final renombra a libro.pdf:
        # sin index.xmpdata el PDF sale valido pero sin titulo ni autor.
        (destino / "pdfa_header.tex").write_text(
            "\\usepackage[a-2b,mathxmp]{pdfx}\n", encoding="utf-8"
        )
        for nombre in ("index", _NOMBRE_SALIDA):
            (destino / f"{nombre}.xmpdata").write_text(xmpdata_libro(libro), encoding="utf-8")
        cabeceras.insert(0, "pdfa_header.tex")
    if cabeceras:
        configuracion["format"]["pdf"]["include-in-header"] = cabeceras
    (destino / "_quarto.yml").write_text(
        yaml.dump(configuracion, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return destino


def renderizar_libro(
    libro: Libro, carpeta: Path, salidas: Path, nombre_base: str, formatos: list[str]
) -> SalidasLibro:
    """Compone los formatos pedidos y los copia a `salidas`."""
    quarto = localizar_quarto()
    resultado = SalidasLibro()
    salidas.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="jats_pub_libro_") as temporal:
        for formato in formatos:
            proyecto = armar_proyecto(
                libro,
                carpeta,
                Path(temporal) / f"libro_{formato}",
                para_pdf=formato in ("pdf", "pdfa"),
                pdfa=formato == "pdfa",
            )
            proceso = subprocess.run(
                [str(quarto), "render", "--to", "pdf" if formato == "pdfa" else formato],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=proyecto,
                check=False,
            )
            if proceso.returncode != 0:
                raise RenderLibroFallido(
                    f"Quarto falló al componer el libro en {formato}:\n{proceso.stderr[-3000:]}"
                )
            libro_dir = proyecto / "_book"
            if formato == "html":
                destino = salidas / f"{nombre_base}_html"
                if destino.exists():
                    shutil.rmtree(destino)
                shutil.copytree(
                    libro_dir, destino, ignore=shutil.ignore_patterns("*.pdf", "*.epub", "*.tex")
                )
                resultado.archivos["html"] = destino / "index.html"
            else:
                extension = "pdf" if formato == "pdfa" else formato
                origen = libro_dir / f"{_NOMBRE_SALIDA}.{extension}"
                if not origen.exists():
                    raise RenderLibroFallido(
                        f"Quarto no generó {origen.name}:\n{proceso.stdout[-2000:]}"
                    )
                sufijo = "_pdfa.pdf" if formato == "pdfa" else f".{formato}"
                destino = salidas / f"{nombre_base}{sufijo}"
                shutil.copyfile(origen, destino)
                resultado.archivos[formato] = destino
    return resultado
