"""Procesa un numero completo de revista: una carpeta con varios pares
docx+yaml (un articulo cada uno), corriendo el pipeline sobre cada uno y
devolviendo un resultado por articulo mas un resumen agregado -- equivalente
a gbpublisher armando un numero completo en vez de un articulo suelto.

Convencion de nombres: cada articulo es un par `<nombre>.docx` +
`<nombre>.yaml` en la misma carpeta (tambien se acepta
`<nombre>_metadatos.yaml`, mas explicito, como en samples/).

Un articulo que falla (sin metadatos emparejados, o error del pipeline) no
detiene el resto del numero por defecto: se reporta al final en `fallidos`,
para que el editor pueda seguir armando el numero con lo que si funciono.
"""

from dataclasses import dataclass, field
from pathlib import Path

from jats_pub.pipeline import FORMATOS_VALIDOS, ResultadoPipeline, procesar_articulo


class NumeroSinArticulos(ValueError):
    """Se lanza cuando la carpeta del numero no tiene ningun .docx."""


@dataclass
class ResultadoArticuloLote:
    docx: Path
    resultado: ResultadoPipeline | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class ResultadoLote:
    articulos: list[ResultadoArticuloLote] = field(default_factory=list)

    @property
    def exitosos(self) -> list[ResultadoArticuloLote]:
        return [a for a in self.articulos if a.ok]

    @property
    def fallidos(self) -> list[ResultadoArticuloLote]:
        return [a for a in self.articulos if not a.ok]

    @property
    def todo_exitoso(self) -> bool:
        return not self.fallidos


def _localizar_yaml(docx: Path) -> Path | None:
    candidatos = (docx.with_suffix(".yaml"), docx.with_name(f"{docx.stem}_metadatos.yaml"))
    for candidato in candidatos:
        if candidato.exists():
            return candidato
    return None


def procesar_numero(
    carpeta_numero: Path,
    carpeta_salidas: Path,
    formatos: tuple[str, ...] = FORMATOS_VALIDOS,
    continuar_si_falla: bool = True,
) -> ResultadoLote:
    """Procesa todos los .docx de `carpeta_numero`, cada uno con su .yaml
    emparejado, y deja las salidas de cada articulo en su propia subcarpeta
    dentro de `carpeta_salidas` (nombrada como el .docx, sin extension).
    """
    docs = sorted(carpeta_numero.glob("*.docx"))
    if not docs:
        raise NumeroSinArticulos(f"No hay archivos .docx en {carpeta_numero}")

    resultado = ResultadoLote()
    for docx in docs:
        ruta_yaml = _localizar_yaml(docx)
        if ruta_yaml is None:
            resultado.articulos.append(
                ResultadoArticuloLote(
                    docx=docx,
                    resultado=None,
                    error=(
                        f"Sin metadatos: se esperaba {docx.stem}.yaml o "
                        f"{docx.stem}_metadatos.yaml junto al .docx"
                    ),
                )
            )
            if not continuar_si_falla:
                return resultado
            continue

        try:
            pipeline_resultado = procesar_articulo(
                docx, ruta_yaml, carpeta_salidas / docx.stem, formatos=formatos
            )
        except Exception as error:
            resultado.articulos.append(
                ResultadoArticuloLote(docx=docx, resultado=None, error=str(error))
            )
            if not continuar_si_falla:
                return resultado
            continue

        resultado.articulos.append(ResultadoArticuloLote(docx=docx, resultado=pipeline_resultado))

    return resultado
