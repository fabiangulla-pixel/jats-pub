"""Índice analítico del libro.

Los términos están en la ficha (`indice:`), cada uno con las formas en que
aparece en el texto. Un filtro Lua de Pandoc los marca solos donde aparecen:

- en el PDF, con \\index{orden@Término}, y LaTeX + makeindex arman el índice
  con números de página (Quarto corre makeindex cuando hay un .idx);
- en DocBook, con <indexterm>, para que cualquier procesador lo regenere;
- en HTML y EPUB no hay páginas: el índice lista los capítulos donde aparece
  cada término, con enlace.

No se marcan los títulos, las citas ni el texto de los enlaces. Una aparición
que el texto no deja encontrar (un pronombre, una paráfrasis) se marca a mano
con [texto]{.indice termino="Término"}.
"""

import re
import unicodedata
from pathlib import Path
from xml.sax.saxutils import escape

from jats_pub.canonico.pdfa import _escapar_latex
from jats_pub.libros.cargar import leer_pieza
from jats_pub.libros.modelos import PIEZAS_GENERADAS, EntradaIndice, Libro


def clave_orden(texto: str) -> str:
    """Clave para ordenar en español con makeindex: sin tildes ni
    mayúsculas, y la ñ después de la n."""
    texto = texto.lower().replace("ñ", "n~")
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9~ ]+", "", sin_tildes).strip() or "~"


def _escapar_makeindex(texto: str) -> str:
    # ! @ | y " son especiales para makeindex: se citan con ".
    return re.sub(r'([!@|"])', r'"\1', texto)


def entrada_latex(termino: str) -> str:
    """Argumento de \\index para un término: orden@Término tal como se ve."""
    visible = _escapar_makeindex(_escapar_latex(termino))
    return f"{clave_orden(termino)}@{visible}"


def entrada_docbook(termino: str) -> str:
    return f"<indexterm><primary>{escape(termino)}</primary></indexterm>"


def _cadena_lua(texto: str) -> str:
    nivel = "="
    while f"]{nivel}]" in texto:
        nivel += "="
    return f"[{nivel}[{texto}]{nivel}]"


_FILTRO = r"""
-- Filtro de jats-pub: marca los términos del índice analítico.
local SIGNOS = { "«", "»", "“", "”", "‘", "’", "¿", "¡", "—", "–" }

local function limpiar(palabra)
  local cambio = true
  while cambio do
    cambio = false
    local antes = palabra
    palabra = palabra:gsub("^[%.,;:!%?%(%)%[%]\"'%-]+", ""):gsub("[%.,;:!%?%(%)%[%]\"'%-]+$", "")
    for _, signo in ipairs(SIGNOS) do
      if palabra:sub(1, #signo) == signo then palabra = palabra:sub(#signo + 1) end
      if #palabra >= #signo and palabra:sub(-#signo) == signo then
        palabra = palabra:sub(1, -#signo - 1)
      end
    end
    cambio = palabra ~= antes
  end
  return pandoc.text.lower(palabra)
end

local formato = FORMAT:match("latex") and "latex" or (FORMAT:match("docbook") and "docbook")

local function marca(entrada)
  if formato == "latex" then
    return pandoc.RawInline("latex", "\\index{" .. entrada.latex .. "}")
  end
  return pandoc.RawInline(formato, entrada.docbook)
end

-- Palabras del texto en orden, con la posición de su Str en la lista.
local function palabras(inlines)
  local lista = {}
  for i, el in ipairs(inlines) do
    if el.t == "Str" then table.insert(lista, { i = i, texto = limpiar(el.text) }) end
    if el.t ~= "Str" and el.t ~= "Space" and el.t ~= "SoftBreak" then
      table.insert(lista, { i = i, texto = nil })
    end
  end
  return lista
end

local function marcar(inlines)
  local lista = palabras(inlines)
  local despues = {}
  local k = 1
  while k <= #lista do
    local hallada = nil
    for _, forma in ipairs(FORMAS) do
      local n = #forma.palabras
      local ok = k + n - 1 <= #lista
      for j = 1, n do
        if not ok then break end
        ok = lista[k + j - 1].texto == forma.palabras[j]
      end
      if ok then hallada = forma; break end
    end
    if hallada then
      local ultima = lista[k + #hallada.palabras - 1].i
      despues[ultima] = hallada.entrada
      k = k + #hallada.palabras
    else
      k = k + 1
    end
  end
  if next(despues) == nil then return nil end
  local resultado = pandoc.List()
  for i, el in ipairs(inlines) do
    resultado:insert(el)
    if despues[i] then resultado:insert(marca(despues[i])) end
  end
  return resultado
end

local function span(el)
  if not el.classes:includes("indice") then return nil end
  local termino = el.attributes["termino"] or pandoc.utils.stringify(el.content)
  local entrada = POR_TERMINO[pandoc.text.lower(termino)]
  if not entrada then return nil end
  local contenido = el.content
  contenido:insert(marca(entrada))
  return contenido, false
end

if not formato then return {} end

return {
  {
    traverse = "topdown",
    Header = function(el) return el, false end,
    -- Siglas, glosario, bibliografía y la lista del índice no se indexan.
    Div = function(el)
      if el.classes:includes("frances") or el.identifier == "refs" then return el, false end
    end,
    Cite = function(el) return el, false end,
    Link = function(el) return el, false end,
    Image = function(el) return el, false end,
    Span = span,
    Inlines = marcar,
  },
}
"""


def filtro_lua(libro: Libro) -> str:
    """Filtro Lua que marca los términos de `libro.indice`."""
    entradas = []
    formas = []
    for n, entrada in enumerate(libro.indice, start=1):
        datos = (
            f"{{ termino = {_cadena_lua(entrada.termino)}, "
            f"latex = {_cadena_lua(entrada_latex(entrada.termino))}, "
            f"docbook = {_cadena_lua(entrada_docbook(entrada.termino))} }}"
        )
        entradas.append(f"local E{n} = {datos}")
        for forma in entrada.formas_buscadas:
            palabras = [p.lower() for p in forma.split()]
            formas.append((len(palabras), n, palabras))
    # Primero las formas más largas: «río Magdalena» antes que «río».
    formas.sort(key=lambda f: -f[0])
    lineas = entradas + ["FORMAS = {"]
    for _, n, palabras in formas:
        lista = ", ".join(_cadena_lua(p) for p in palabras)
        lineas.append(f"  {{ entrada = E{n}, palabras = {{ {lista} }} }},")
    lineas.append("}")
    lineas.append("POR_TERMINO = {")
    for n, entrada in enumerate(libro.indice, start=1):
        lineas.append(f"  [ {_cadena_lua(entrada.termino.lower())} ] = E{n},")
    lineas.append("}")
    return "\n".join(lineas) + "\n" + _FILTRO


def _patron(forma: str) -> re.Pattern:
    palabras = [re.escape(p) for p in forma.split()]
    return re.compile(r"(?<!\w)" + r"\s+".join(palabras) + r"(?!\w)", re.IGNORECASE)


def _marca_manual(entrada: EntradaIndice) -> re.Pattern:
    termino = re.escape(entrada.termino)
    return re.compile(
        r"\{[^}]*\.indice[^}]*termino=\"" + termino + r"\"|\[" + termino + r"\]\{\.indice",
        re.IGNORECASE,
    )


def apariciones(libro: Libro, carpeta: Path, ids: list[str]) -> dict[str, list[tuple[str, str]]]:
    """Por término, las piezas donde aparece: [(id de la pieza, título)].

    Busca en el texto fuente con la misma regla que el filtro (formas
    completas, sin distinguir mayúsculas). Sirve para el índice de HTML y
    EPUB y para avisar de términos que no aparecen en ninguna parte."""
    textos = []
    for pieza, id_pieza in zip(libro.piezas, ids, strict=True):
        if pieza.tipo in PIEZAS_GENERADAS or not pieza.archivo:
            continue
        if not (carpeta / pieza.archivo).exists():
            continue
        textos.append((id_pieza, pieza.titulo_visible, leer_pieza(pieza, carpeta)))
    resultado: dict[str, list[tuple[str, str]]] = {}
    for entrada in libro.indice:
        patrones = [_patron(f) for f in entrada.formas_buscadas] + [_marca_manual(entrada)]
        resultado[entrada.termino] = [
            (id_pieza, titulo)
            for id_pieza, titulo, texto in textos
            if any(p.search(texto) for p in patrones)
        ]
    return resultado


def terminos_sin_aparicion(libro: Libro, carpeta: Path, ids: list[str]) -> list[str]:
    """Términos del índice que no aparecen en ninguna pieza ni tienen
    remisión: en el PDF quedarían sin página."""
    halladas = apariciones(libro, carpeta, ids)
    return [e.termino for e in libro.indice if not halladas[e.termino] and not e.vease]


# El título lo pone la pieza (como cualquier capítulo, con su entrada en el
# índice general): theindex se redefine para que no abra otro capítulo.
_INDICE_SIN_TITULO = r"""\makeatletter
\renewenvironment{theindex}{\begin{multicols}{2}\setlength{\parindent}{0pt}%
\setlength{\parskip}{0pt plus .3pt}\raggedright\let\item\@idxitem}{\end{multicols}}
\makeatother"""

# Va en la cabecera del PDF cuando el libro tiene índice.
CABECERA_LATEX = "\\usepackage{makeidx}\n\\usepackage{multicol}\n\\makeindex\n"


def cuerpo_indice(libro: Libro, carpeta: Path, ids: list[str]) -> str:
    """Contenido de la pieza «índice» para el proyecto Quarto.

    En el PDF, \\printindex con las remisiones; el título lo pone la pieza.
    En HTML y EPUB, la lista de términos con enlace a cada capítulo."""
    remisiones = []
    for entrada in libro.indice:
        for destino in entrada.vease:
            nombre = next(e.termino for e in libro.indice if e.termino.lower() == destino.lower())
            remisiones.append(
                f"\\index{{{entrada_latex(entrada.termino)}|see{{{_escapar_latex(nombre)}}}}}"
            )
    latex = "\n".join(remisiones + [_INDICE_SIN_TITULO, "\\printindex"])
    halladas = apariciones(libro, carpeta, ids)
    lineas = []
    for entrada in sorted(libro.indice, key=lambda e: clave_orden(e.termino)):
        texto = f"**{entrada.termino}**"
        enlaces = [f"[{titulo}]({id_pieza}.qmd)" for id_pieza, titulo in halladas[entrada.termino]]
        if enlaces:
            texto += " – " + ", ".join(enlaces)
        if entrada.vease:
            texto += " *Véase* " + ", ".join(entrada.vease) + "."
        lineas.append(texto)
    lista = "\n\n".join(lineas)
    return (
        f"```{{=latex}}\n{latex}\n```\n\n"
        f'::: {{.content-visible unless-format="pdf"}}\n'
        f"::: {{.frances}}\n{lista}\n:::\n:::\n"
    )
