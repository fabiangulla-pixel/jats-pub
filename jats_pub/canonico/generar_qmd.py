"""Construye el documento .qmd (YAML + cuerpo Markdown) que Quarto va a
renderizar. El YAML es deliberadamente minimo: los datos que Quarto no mapea
bien (nombre/apellido separados a la manera hispana, tipo de articulo,
licencia, segundo idioma del resumen) se corrigen despues en enriquecer.py
via lxml directamente sobre el JATS ya generado, no forzando al YAML de
Quarto a hacer algo para lo que no esta pensado.
"""

from pathlib import Path

import yaml

from jats_pub.modelos.articulo import Articulo


def _autor_a_yaml(autor: dict, index: int) -> dict:
    entrada: dict = {
        "name": f"{autor['nombre']} {autor['apellido']}",
        "affiliations": [{"name": autor["afiliacion"]}] if autor.get("afiliacion") else [],
    }
    if autor.get("orcid"):
        entrada["orcid"] = autor["orcid"]
    return entrada


def construir_qmd(
    articulo: Articulo,
    cuerpo_markdown: str,
    ruta_bib: str | None = None,
    formato: str | dict = "jats_archiving",
    csl: Path | None = None,
    idioma: str | None = None,
) -> str:
    """Devuelve el contenido completo de un .qmd: YAML frontmatter + cuerpo.

    `idioma` va a `lang`: sin él Quarto declara lang="en" en el HTML y el EPUB, y
    LaTeX divide las palabras y rotula («Figure», «Contents») en inglés.
    """
    frontmatter: dict = {
        "title": articulo.titulo,
        "author": [
            _autor_a_yaml(autor.model_dump(), i) for i, autor in enumerate(articulo.autores)
        ],
        "abstract": articulo.resumen_es,
        "keywords": articulo.palabras_clave_es,
        "format": formato,
    }
    if idioma:
        frontmatter["lang"] = idioma
    if ruta_bib is not None:
        frontmatter["bibliography"] = ruta_bib
        if csl is not None:
            # Ruta absoluta con barras normales: pandoc la acepta en Windows y
            # tambien dentro del .exe (donde el CSL vive en la carpeta temporal).
            frontmatter["csl"] = csl.as_posix()

    yaml_texto = yaml.dump(frontmatter, allow_unicode=True, sort_keys=False)
    return f"---\n{yaml_texto}---\n\n{cuerpo_markdown}\n"
