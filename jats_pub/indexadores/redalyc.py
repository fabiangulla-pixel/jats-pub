"""Chequeo de completitud de metadatos para Redalyc.

A diferencia de JATS/CrossRef/DOAJ/SciELO, Redalyc no publica un DTD/XSD ni
una API publica documentada — gbpublisher valida contra un DTD propio que no
pudimos ubicar (queda anotado como riesgo conocido, no resuelto). Lo que SI
es publico son los requisitos de metadatos que Redalyc pide a las revistas en
sus guias de autor/postulacion: titulo, autores con afiliacion completa,
resumen y palabras clave en espaniol E ingles, ISSN y DOI.

Este chequeo replica ese checklist (clave-valor, igual que el resto de
indexadores) sobre nuestros propios modelos, no contra un esquema oficial. Es
deliberadamente mas conservador: todo lo marca como "recomendado", no
"critico", porque no hay una fuente autoritativa que confirme que Redalyc
vaya a rechazar el envio por su ausencia.
"""

from dataclasses import dataclass

from jats_pub.modelos.articulo import Articulo
from jats_pub.modelos.revista import Revista


@dataclass(frozen=True)
class ChequeoRedalyc:
    campo: str
    presente: bool
    detalle: str


@dataclass(frozen=True)
class ResultadoRedalyc:
    chequeos: list[ChequeoRedalyc]

    @property
    def completo(self) -> bool:
        return all(c.presente for c in self.chequeos)

    @property
    def faltantes(self) -> list[ChequeoRedalyc]:
        return [c for c in self.chequeos if not c.presente]


def chequear_completitud_redalyc(revista: Revista, articulo: Articulo) -> ResultadoRedalyc:
    """Verifica los metadatos que las guias de autor de Redalyc piden completos."""
    autores_sin_afiliacion = [a.nombre_completo for a in articulo.autores if not a.afiliacion]

    chequeos = [
        ChequeoRedalyc("titulo", bool(articulo.titulo), "OK"),
        ChequeoRedalyc(
            "autores_con_afiliacion",
            not autores_sin_afiliacion,
            "OK"
            if not autores_sin_afiliacion
            else f"sin afiliacion: {', '.join(autores_sin_afiliacion)}",
        ),
        ChequeoRedalyc(
            "orcid_declarado",
            all(a.orcid for a in articulo.autores),
            "OK" if all(a.orcid for a in articulo.autores) else "no todos los autores tienen ORCID",
        ),
        ChequeoRedalyc(
            "titulo_en",
            bool(articulo.titulo_en),
            "OK" if articulo.titulo_en else "Redalyc pide el titulo tambien en ingles",
        ),
        ChequeoRedalyc("resumen_es", bool(articulo.resumen_es), "OK"),
        ChequeoRedalyc(
            "resumen_en",
            bool(articulo.resumen_en),
            "OK" if articulo.resumen_en else "Redalyc pide resumen bilingue ES/EN",
        ),
        ChequeoRedalyc(
            "palabras_clave_es",
            bool(articulo.palabras_clave_es),
            "OK" if articulo.palabras_clave_es else "sin palabras clave en espaniol",
        ),
        ChequeoRedalyc(
            "palabras_clave_en",
            bool(articulo.palabras_clave_en),
            "OK" if articulo.palabras_clave_en else "sin palabras clave en ingles",
        ),
        ChequeoRedalyc(
            "issn",
            bool(revista.issn_electronico or revista.issn_impreso),
            "OK" if (revista.issn_electronico or revista.issn_impreso) else "sin ISSN",
        ),
        ChequeoRedalyc("doi", bool(articulo.doi), "OK" if articulo.doi else "sin DOI"),
        ChequeoRedalyc(
            "referencias_con_doi",
            any(r.doi for r in articulo.referencias) if articulo.referencias else True,
            "OK",
        ),
    ]
    return ResultadoRedalyc(chequeos=chequeos)
