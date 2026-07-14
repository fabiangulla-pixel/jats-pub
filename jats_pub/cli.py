"""CLI de jats-pub: procesamiento por archivo individual o por lote.

Uso:  jats-pub --help
"""

import subprocess
from pathlib import Path

import typer

from jats_pub import __version__
from jats_pub.entorno import HerramientaNoEncontrada, localizar_pandoc, localizar_quarto

app = typer.Typer(add_completion=False)


@app.command()
def version() -> None:
    """Muestra la version instalada de jats-pub."""
    typer.echo(f"jats-pub {__version__}")


@app.command()
def doctor() -> None:
    """Verifica que las herramientas externas del pipeline esten disponibles."""
    for nombre, localizar in (("quarto", localizar_quarto), ("pandoc", localizar_pandoc)):
        try:
            ruta = localizar()
        except HerramientaNoEncontrada as error:
            typer.echo(f"[FALTA] {error}")
            continue
        resultado = subprocess.run(
            [str(ruta), "--version"], capture_output=True, text=True, check=False
        )
        primera_linea = resultado.stdout.strip().splitlines()[0] if resultado.stdout else "?"
        typer.echo(f"[OK] {nombre}: {primera_linea} ({ruta})")


@app.command()
def procesar(
    docx: Path = typer.Argument(..., help="Articulo en Word (.docx)"),
    metadatos: Path = typer.Option(..., "--metadatos", "-m", help="YAML de revista+articulo"),
    salidas: Path = typer.Option(Path("salidas"), "--salidas", "-s", help="Carpeta de salidas"),
    formatos: str = typer.Option(
        "jats,pdf,html",
        "--formatos",
        "-f",
        help="ej: jats,pdf,pdfa,html,crossref,doaj,scielo,redalyc",
    ),
) -> None:
    """Pipeline completo: docx+metadatos -> JATS/PDF/PDFA/HTML/CrossRef/DOAJ/SciELO/Redalyc."""
    from jats_pub.pipeline import procesar_articulo

    tupla_formatos = tuple(f.strip() for f in formatos.split(",") if f.strip())
    resultado = procesar_articulo(docx, metadatos, salidas, formatos=tupla_formatos)

    if resultado.reporte_limpieza is not None:
        typer.echo(f"[limpieza] {resultado.reporte_limpieza.total_cambios} cambios aplicados")
    for formato, ruta in resultado.salidas.items():
        typer.echo(f"[salida] {formato}: {ruta}")

    fallo = False
    if resultado.validacion_jats is not None:
        if resultado.validacion_jats.valido:
            typer.echo("[jats] VALIDO contra NISO JATS Archiving 1.2")
        else:
            fallo = True
            typer.echo("[jats] INVALIDO:")
            for error in resultado.validacion_jats.errores:
                typer.echo(f"  - {error}")
    if resultado.validacion_crossref is not None:
        if resultado.validacion_crossref.valido:
            typer.echo("[crossref] VALIDO contra el esquema oficial CrossRef 5.5.0")
        else:
            fallo = True
            typer.echo("[crossref] INVALIDO:")
            for error in resultado.validacion_crossref.errores:
                typer.echo(f"  - {error}")
    if resultado.validacion_doaj is not None:
        if resultado.validacion_doaj.valido:
            typer.echo("[doaj] VALIDO segun las reglas de la API de DOAJ")
        else:
            fallo = True
            typer.echo("[doaj] INVALIDO (DOAJ lo rechazaria):")
            for error in resultado.validacion_doaj.errores:
                typer.echo(f"  - {error}")
        for advertencia in resultado.validacion_doaj.advertencias:
            typer.echo(f"  [doaj:advertencia] {advertencia}")
    if resultado.validacion_pdfa is not None:
        if resultado.validacion_pdfa.valido:
            typer.echo("[pdfa] VALIDO PDF/A-2b (veraPDF)")
        else:
            fallo = True
            typer.echo(f"[pdfa] INVALIDO:\n  {resultado.validacion_pdfa.detalle}")
    if resultado.chequeo_scielo is not None:
        if resultado.chequeo_scielo.valido:
            typer.echo("[scielo] cumple las reglas de estilo criticas de SPS")
        else:
            fallo = True
            typer.echo("[scielo] NO cumple reglas criticas de estilo SPS:")
            for chequeo in resultado.chequeo_scielo.chequeos:
                if chequeo.critico and not chequeo.cumple:
                    typer.echo(f"  - {chequeo.regla}: {chequeo.detalle}")
        for chequeo in resultado.chequeo_scielo.recomendaciones_pendientes:
            typer.echo(f"  [scielo:recomendado] {chequeo.regla}: {chequeo.detalle}")
    if resultado.chequeo_redalyc is not None:
        if resultado.chequeo_redalyc.completo:
            typer.echo("[redalyc] metadatos completos segun guias de autor publicas")
        else:
            typer.echo("[redalyc] metadatos incompletos (no bloqueante, sin esquema oficial):")
            for chequeo in resultado.chequeo_redalyc.faltantes:
                typer.echo(f"  - {chequeo.campo}: {chequeo.detalle}")
    if fallo:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
