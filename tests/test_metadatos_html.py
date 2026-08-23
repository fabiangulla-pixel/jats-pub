import datetime
import json

from jats_pub.canonico.metadatos_html import inyectar_metadatos_scholarly
from jats_pub.modelos.articulo import Articulo, TipoArticulo
from jats_pub.modelos.autor import Autor
from jats_pub.modelos.revista import Revista

HTML_BASE = """<!DOCTYPE html>
<html>
<head>
<title>Bienestar psicologico</title>
</head>
<body>
<h1>Bienestar psicologico y uso de redes sociales</h1>
</body>
</html>
"""


def _articulo() -> Articulo:
    return Articulo(
        titulo="Bienestar psicologico y uso de redes sociales",
        tipo_articulo=TipoArticulo.INVESTIGACION,
        autores=[
            Autor(nombre="Maria Fernanda", apellido="Rojas Delgado"),
            Autor(nombre="Camilo Andres", apellido="Suarez Pena", afiliacion="UCatolica"),
        ],
        resumen_es="Resumen de prueba.",
        palabras_clave_es=["bienestar", "redes sociales"],
        doi="10.14718/acp.2026.29.1.5",
        url="https://example.org/articulo",
        fecha_publicacion=datetime.date(2026, 7, 1),
        volumen="29",
        numero="1",
        primera_pagina="45",
        ultima_pagina="62",
    )


def _revista() -> Revista:
    return Revista(
        nombre="Acta Colombiana de Psicologia",
        issn_electronico="0123-9155",
        institucion_editora="Universidad Catolica de Colombia",
    )


def test_inyecta_tags_highwire_para_google_scholar() -> None:
    resultado = inyectar_metadatos_scholarly(HTML_BASE, _articulo(), _revista())
    assert 'name="citation_title" content="Bienestar psicologico y uso de redes sociales"' in (
        resultado
    )
    assert 'name="citation_author" content="Maria Fernanda Rojas Delgado"' in resultado
    assert 'name="citation_author" content="Camilo Andres Suarez Pena"' in resultado
    assert 'name="citation_doi" content="10.14718/acp.2026.29.1.5"' in resultado
    assert 'name="citation_journal_title" content="Acta Colombiana de Psicologia"' in resultado
    assert 'name="citation_issn" content="0123-9155"' in resultado
    assert 'name="citation_firstpage" content="45"' in resultado


def test_inyecta_tags_dublin_core() -> None:
    resultado = inyectar_metadatos_scholarly(HTML_BASE, _articulo(), _revista())
    assert 'name="DC.title" content="Bienestar psicologico y uso de redes sociales"' in resultado
    assert 'name="DC.creator" content="Maria Fernanda Rojas Delgado"' in resultado
    assert 'name="DC.identifier" content="doi:10.14718/acp.2026.29.1.5"' in resultado


def test_inyecta_json_ld_scholarly_article_valido() -> None:
    resultado = inyectar_metadatos_scholarly(HTML_BASE, _articulo(), _revista())
    inicio = resultado.index('<script type="application/ld+json">') + len(
        '<script type="application/ld+json">'
    )
    fin = resultado.index("</script>", inicio)
    datos = json.loads(resultado[inicio:fin])

    assert datos["@type"] == "ScholarlyArticle"
    assert datos["headline"] == "Bienestar psicologico y uso de redes sociales"
    assert datos["author"][0]["name"] == "Maria Fernanda Rojas Delgado"
    assert datos["isPartOf"]["issn"] == "0123-9155"
    assert datos["identifier"] == "https://doi.org/10.14718/acp.2026.29.1.5"


def test_metadatos_se_insertan_antes_de_cierre_de_head() -> None:
    resultado = inyectar_metadatos_scholarly(HTML_BASE, _articulo(), _revista())
    assert resultado.index("citation_title") < resultado.index("</head>")
    assert "<h1>Bienestar psicologico y uso de redes sociales</h1>" in resultado


def test_html_sin_head_no_se_modifica() -> None:
    html_sin_head = "<html><body><p>Sin head.</p></body></html>"
    resultado = inyectar_metadatos_scholarly(html_sin_head, _articulo(), _revista())
    assert resultado == html_sin_head


def test_escapa_comillas_en_contenido() -> None:
    articulo = _articulo()
    articulo.titulo = 'Un titulo con "comillas" incrustadas'
    resultado = inyectar_metadatos_scholarly(HTML_BASE, articulo, _revista())
    assert "&quot;comillas&quot;" in resultado
    assert 'content="Un titulo con "comillas"' not in resultado
