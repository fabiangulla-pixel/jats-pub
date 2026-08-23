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
        help="ej: jats,pdf,pdfa,html,epub,crossref,doaj,scielo,redalyc,calidad",
    ),
) -> None:
    """Pipeline completo: docx+metadatos -> JATS/PDF/PDFA/HTML/EPUB/CrossRef/DOAJ/SciELO/Redalyc."""
    from jats_pub.pipeline import procesar_articulo
    from jats_pub.reporte import hubo_fallo, lineas_reporte

    tupla_formatos = tuple(f.strip() for f in formatos.split(",") if f.strip())
    resultado = procesar_articulo(docx, metadatos, salidas, formatos=tupla_formatos)

    for linea in lineas_reporte(resultado):
        typer.echo(linea)
    if hubo_fallo(resultado):
        raise typer.Exit(code=1)


@app.command()
def gui() -> None:
    """Lanza la interfaz grafica (requiere el extra opcional: pip install jats-pub[gui])."""
    try:
        from jats_pub.gui.app import main as lanzar_gui
    except ImportError as error:
        typer.echo(f"[error] Falta PySide6: instala con 'pip install jats-pub[gui]' ({error})")
        raise typer.Exit(code=1) from error

    raise typer.Exit(code=lanzar_gui())


@app.command("procesar-numero")
def procesar_numero_cmd(
    carpeta: Path = typer.Argument(..., help="Carpeta con pares <articulo>.docx + .yaml"),
    salidas: Path = typer.Option(Path("salidas"), "--salidas", "-s", help="Carpeta de salidas"),
    formatos: str = typer.Option(
        "jats,pdf,html",
        "--formatos",
        "-f",
        help="ej: jats,pdf,pdfa,html,epub,crossref,doaj,scielo,redalyc,calidad",
    ),
    detener_en_primer_error: bool = typer.Option(
        False, "--detener-en-primer-error", help="No seguir con el resto del numero si uno falla"
    ),
) -> None:
    """Procesa un numero completo de revista: cada .docx de la carpeta con su
    .yaml emparejado, dejando las salidas de cada articulo en su propia
    subcarpeta.
    """
    from jats_pub.lote import procesar_numero

    tupla_formatos = tuple(f.strip() for f in formatos.split(",") if f.strip())
    resultado = procesar_numero(
        carpeta, salidas, formatos=tupla_formatos, continuar_si_falla=not detener_en_primer_error
    )

    for articulo in resultado.articulos:
        if articulo.ok:
            typer.echo(f"[ok] {articulo.docx.name}")
        else:
            typer.echo(f"[fallo] {articulo.docx.name}: {articulo.error}")

    typer.echo(
        f"\n{len(resultado.exitosos)}/{len(resultado.articulos)} articulos procesados sin error"
    )
    if not resultado.todo_exitoso:
        raise typer.Exit(code=1)


@app.command("verificar-refs")
def verificar_refs(
    metadatos: Path = typer.Argument(..., help="YAML de revista+articulo"),
) -> None:
    """Cruza las referencias con DOI contra el registro real en CrossRef (requiere red)."""
    from jats_pub.calidad.referencias_crossref import (
        ErrorConsultaCrossref,
        cruzar_referencias_con_crossref,
    )
    from jats_pub.metadatos import cargar_metadatos

    _revista, articulo = cargar_metadatos(metadatos)
    con_doi = [r for r in articulo.referencias if r.doi]
    if not con_doi:
        typer.echo("Ninguna referencia declara DOI: nada que cruzar contra CrossRef.")
        return

    try:
        cruces = cruzar_referencias_con_crossref(con_doi)
    except ErrorConsultaCrossref as error:
        typer.echo(f"[error] {error}")
        raise typer.Exit(code=2) from error

    fallo = False
    for cruce in cruces:
        if not cruce.encontrada or cruce.anio_coincide is False or not cruce.titulo_coincide:
            fallo = True
            typer.echo(f"[refs] {cruce.doi}: {cruce.detalle}")
        else:
            typer.echo(f"[refs] {cruce.doi}: OK")
    if fallo:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
