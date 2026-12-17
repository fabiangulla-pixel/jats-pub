import json
from pathlib import Path

import pytest

from jats_pub.credenciales import CredencialFaltante, guardar, obtener, ruta_credenciales


def test_credenciales_fuera_del_proyecto_y_aisladas(tmp_path: Path, monkeypatch) -> None:
    destino = tmp_path / "sub" / "cred.json"
    monkeypatch.setenv("JATS_PUB_CREDENCIALES", str(destino))
    assert ruta_credenciales() == destino
    with pytest.raises(CredencialFaltante, match="jats-pub credenciales doaj"):
        obtener("doaj", "api_key")
    guardar("doaj", {"api_key": "k1"})
    guardar("crossref", {"usuario": "u", "clave": "c"})
    assert obtener("doaj", "api_key") == {"api_key": "k1"}
    assert json.loads(destino.read_text(encoding="utf-8"))["crossref"]["usuario"] == "u"


def test_ruta_por_defecto_es_el_home_del_usuario(monkeypatch) -> None:
    monkeypatch.delenv("JATS_PUB_CREDENCIALES", raising=False)
    assert ruta_credenciales() == Path.home() / ".jats-pub" / "credenciales.json"


def test_archivo_corrupto_no_revienta(tmp_path: Path, monkeypatch) -> None:
    destino = tmp_path / "cred.json"
    destino.write_text("{no es json", encoding="utf-8")
    monkeypatch.setenv("JATS_PUB_CREDENCIALES", str(destino))
    with pytest.raises(CredencialFaltante):
        obtener("crossref", "usuario")
