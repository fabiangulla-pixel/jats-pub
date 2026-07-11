"""CLI de jats-pub: procesamiento por archivo individual o por lote.

Uso:  jats-pub --help
"""

import shutil
import subprocess

import typer

from jats_pub import __version__

app = typer.Typer(add_completion=False)


@app.command()
def version() -> None:
    """Muestra la version instalada de jats-pub."""
    typer.echo(f"jats-pub {__version__}")


@app.command()
def doctor() -> None:
    """Verifica que las herramientas externas del pipeline esten disponibles."""
    quarto_path = shutil.which("quarto")
    if quarto_path is None:
        typer.echo("[FALTA] quarto: no se encontro en PATH")
    else:
        resultado = subprocess.run(
            [quarto_path, "--version"], capture_output=True, text=True, check=False
        )
        typer.echo(f"[OK] quarto {resultado.stdout.strip()} ({quarto_path})")


if __name__ == "__main__":
    app()
