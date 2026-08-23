from pathlib import Path

from typer.testing import CliRunner

from jats_pub import __version__
from jats_pub.cli import app

runner = CliRunner()


def test_version_command_prints_version() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_procesar_numero_sin_docx_falla_con_mensaje_claro(tmp_path: Path) -> None:
    result = runner.invoke(app, ["procesar-numero", str(tmp_path)])
    assert result.exit_code != 0


def test_verificar_refs_sin_referencias_con_doi(tmp_path: Path) -> None:
    yaml_sin_refs = tmp_path / "metadatos.yaml"
    yaml_sin_refs.write_text(
        "revista:\n"
        "  nombre: Revista X\n"
        "  institucion_editora: Universidad X\n"
        "articulo:\n"
        "  titulo: Articulo de prueba\n"
        "  autores: []\n"
        "  resumen_es: Resumen.\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["verificar-refs", str(yaml_sin_refs)])
    assert result.exit_code == 0
    assert "Ninguna referencia declara DOI" in result.stdout
