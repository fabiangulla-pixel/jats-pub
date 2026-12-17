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

from jats_pub.identificadores import url_doi, url_ror
from jats_pub.licencias import url_licencia
from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista


def _meta(nombre: str, contenido: str) -> str:
    nombre_seguro = html_lib.escape(nombre, quote=True)
    contenido_seguro = html_lib.escape(contenido, quote=True)
    return f'<meta name="{nombre_seguro}" content="{contenido_seguro}">'


def _tags_highwire(articulo: Articulo, revista: Revista) -> list[str]:
    tags = [_meta("citation_title", articulo.titulo)]
    # Google Scholar asocia cada citation_author_institution/orcid al
    # citation_author que lo PRECEDE: van intercalados, no en bloques.
    for autor in articulo.autores_principales:
        tags.append(_meta("citation_author", autor.nombre_completo))
        if autor.afiliacion:
            tags.append(_meta("citation_author_institution", autor.afiliacion))
        if autor.orcid:
            tags.append(_meta("citation_author_orcid", f"https://orcid.org/{autor.orcid}"))
    tags.append(_meta("citation_language", revista.idioma))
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
    tags += [_meta("citation_reference", _cita_highwire(r)) for r in articulo.referencias]
    return tags


def _cita_highwire(referencia: Referencia) -> str:
    partes = [
        f"citation_author={referencia.autores}",
        f"citation_title={referencia.titulo}",
        f"citation_journal_title={referencia.fuente}",
        f"citation_publication_date={referencia.anio}",
    ]
    if referencia.volumen:
        partes.append(f"citation_volume={referencia.volumen}")
    if referencia.numero:
        partes.append(f"citation_issue={referencia.numero}")
    if referencia.pagina_inicial:
        partes.append(f"citation_firstpage={referencia.pagina_inicial}")
    if referencia.doi:
        partes.append(f"citation_doi={referencia.doi}")
    return "; ".join(partes)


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
    if articulo.titulo_en:
        tags.append(_meta("DC.title.alternative", articulo.titulo_en))
    licencia = url_licencia(revista.licencia)
    tags.append(_meta("DC.rights", licencia or revista.licencia))
    return tags


def _persona_json_ld(autor: Autor) -> dict:
    persona: dict = {"@type": "Person", "name": autor.nombre_completo}
    if autor.orcid:
        persona["sameAs"] = f"https://orcid.org/{autor.orcid}"
    if autor.afiliacion:
        organizacion: dict = {"@type": "Organization", "name": autor.afiliacion}
        if autor.afiliacion_ror:
            organizacion["sameAs"] = url_ror(autor.afiliacion_ror)
        persona["affiliation"] = organizacion
    return persona


def _json_ld(articulo: Articulo, revista: Revista) -> str:
    issn = revista.issn_electronico or revista.issn_impreso
    datos: dict = {
        "@context": "https://schema.org",
        "@type": "ScholarlyArticle",
        "headline": articulo.titulo,
        "author": [_persona_json_ld(a) for a in articulo.autores_principales],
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
    if articulo.titulo_en:
        datos["alternativeHeadline"] = articulo.titulo_en
    licencia = url_licencia(revista.licencia)
    if licencia:
        datos["license"] = licencia
    if articulo.financiamiento:
        datos["funder"] = [
            {
                k: v
                for k, v in {
                    "@type": "Organization",
                    "name": f.nombre,
                    "sameAs": f.identificador_url,
                }.items()
                if v
            }
            for f in articulo.financiamiento
        ]
    if articulo.referencias:
        datos["citation"] = [
            {
                k: v
                for k, v in {
                    "@type": "CreativeWork",
                    "name": r.titulo,
                    "author": r.autores,
                    "datePublished": str(r.anio),
                    "sameAs": url_doi(r.doi) if r.doi else None,
                }.items()
                if v
            }
            for r in articulo.referencias
        ]

    # "</" dentro de un <script> lo cerraria antes de tiempo (un titulo citado
    # con "</script>" romperia la pagina): se escapa como "<\/", JSON valido.
    return json.dumps(datos, ensure_ascii=False, indent=2).replace("</", r"<\/")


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
