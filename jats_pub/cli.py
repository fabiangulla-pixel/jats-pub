"""CLI de jats-pub: procesamiento por archivo individual o por lote.

Uso:  jats-pub --help
"""

import subprocess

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


if __name__ == "__main__":
    app()
