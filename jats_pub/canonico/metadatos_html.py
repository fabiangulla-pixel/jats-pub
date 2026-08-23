"""Inyecta metadatos scholarly en el <head> del HTML que renderiza Quarto:
Highwire Press tags (las que indexa Google Scholar), Dublin Core y JSON-LD
schema.org/ScholarlyArticle. Quarto no tiene un YAML estandar para esto, asi
que el HTML sale sin ellos -- sin estos metadatos Google Scholar y los
agregadores academicos no pueden indexar el articulo desde su pagina HTML,
un vacio de descubribilidad real, no cosmetico (el mismo tipo de vacio que
`enriquecer_jats` corrige para el XML: journal-meta/DOI que Quarto no sabe
escribir).

Se inserta como texto plano antes de `</head>` en vez de reparsear todo el
documento con un parser HTML: Quarto genera HTML con Bootstrap/Mermaid/MathJax
ya delicados, y un roundtrip de parseo+serializacion puede alterarlos. Insertar
un bloque de texto antes de una etiqueta de cierre conocida es mas seguro.
"""

import html as html_lib
import json

from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.revista import Revista


def _meta(nombre: str, contenido: str) -> str:
    nombre_seguro = html_lib.escape(nombre, quote=True)
    contenido_seguro = html_lib.escape(contenido, quote=True)
    return f'<meta name="{nombre_seguro}" content="{contenido_seguro}">'


def _tags_highwire(articulo: Articulo, revista: Revista) -> list[str]:
    tags = [_meta("citation_title", articulo.titulo)]
    tags += [_meta("citation_author", a.nombre_completo) for a in articulo.autores]
    for autor in articulo.autores:
        if autor.afiliacion:
            tags.append(_meta("citation_author_institution", autor.afiliacion))
    if articulo.fecha_publicacion:
        tags.append(_meta("citation_publication_date", articulo.fecha_publicacion.isoformat()))
    tags.append(_meta("citation_journal_title", revista.nombre))
    issn = revista.issn_electronico or revista.issn_impreso
    if issn:
        tags.append(_meta("citation_issn", issn))
    if articulo.doi:
        tags.append(_meta("citation_doi", articulo.doi))
    if articulo.volumen:
        tags.append(_meta("citation_volume", articulo.volumen))
    if articulo.numero:
        tags.append(_meta("citation_issue", articulo.numero))
    if articulo.primera_pagina:
        tags.append(_meta("citation_firstpage", articulo.primera_pagina))
    if articulo.ultima_pagina:
        tags.append(_meta("citation_lastpage", articulo.ultima_pagina))
    tags += [_meta("citation_keywords", kw) for kw in articulo.palabras_clave_es]
    if articulo.resumen_es:
        tags.append(_meta("citation_abstract", articulo.resumen_es))
    if articulo.url:
        tags.append(_meta("citation_public_url", articulo.url))
    return tags


def _tags_dublin_core(articulo: Articulo, revista: Revista) -> list[str]:
    tags = [_meta("DC.title", articulo.titulo)]
    tags += [_meta("DC.creator", a.nombre_completo) for a in articulo.autores]
    if articulo.fecha_publicacion:
        tags.append(_meta("DC.date", articulo.fecha_publicacion.isoformat()))
    tags.append(_meta("DC.publisher", revista.institucion_editora))
    tags.append(_meta("DC.language", revista.idioma))
    if articulo.resumen_es:
        tags.append(_meta("DC.description", articulo.resumen_es))
    tags += [_meta("DC.subject", kw) for kw in articulo.palabras_clave_es]
    if articulo.doi:
        tags.append(_meta("DC.identifier", f"doi:{articulo.doi}"))
    return tags


def _json_ld(articulo: Articulo, revista: Revista) -> str:
    issn = revista.issn_electronico or revista.issn_impreso
    datos: dict = {
        "@context": "https://schema.org",
        "@type": "ScholarlyArticle",
        "headline": articulo.titulo,
        "author": [{"@type": "Person", "name": a.nombre_completo} for a in articulo.autores],
        "isPartOf": {
            k: v
            for k, v in {
                "@type": "Periodical",
                "name": revista.nombre,
                "issn": issn,
            }.items()
            if v is not None
        },
        "publisher": {"@type": "Organization", "name": revista.institucion_editora},
        "inLanguage": revista.idioma,
    }
    if articulo.fecha_publicacion:
        datos["datePublished"] = articulo.fecha_publicacion.isoformat()
    if articulo.resumen_es:
        datos["abstract"] = articulo.resumen_es
    if articulo.palabras_clave_es:
        datos["keywords"] = articulo.palabras_clave_es
    if articulo.doi:
        datos["identifier"] = f"https://doi.org/{articulo.doi}"
        datos["sameAs"] = f"https://doi.org/{articulo.doi}"

    return json.dumps(datos, ensure_ascii=False, indent=2)


def inyectar_metadatos_scholarly(html_texto: str, articulo: Articulo, revista: Revista) -> str:
    """Inserta Highwire + Dublin Core + JSON-LD antes de `</head>`.

    Si el HTML no tiene `</head>` (no deberia pasar con salida de Quarto, pero
    evita romper si algo cambia rio arriba), devuelve el HTML sin modificar.
    """
    if "</head>" not in html_texto:
        return html_texto

    bloque = "\n".join(
        [
            *_tags_highwire(articulo, revista),
            *_tags_dublin_core(articulo, revista),
            f'<script type="application/ld+json">\n{_json_ld(articulo, revista)}\n</script>',
        ]
    )
    return html_texto.replace("</head>", f"{bloque}\n</head>", 1)
