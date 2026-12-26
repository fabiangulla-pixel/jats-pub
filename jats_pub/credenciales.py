"""Almacen de credenciales de Crossref, DOAJ y Thoth, fuera de todo archivo de proyecto.

Las claves NO van en el YAML de metadatos: ese archivo se copia, se comparte
con autores y vive en carpetas sincronizadas. Van a
~/.jats-pub/credenciales.json (o a la ruta de JATS_PUB_CREDENCIALES, que usan
las pruebas para no tocar el directorio real del usuario).

No es cifrado: protege de compartir la clave por accidente, no de alguien con
acceso a la cuenta del usuario.
"""

import json
import os
from pathlib import Path


class CredencialFaltante(LookupError):
    """No hay credenciales guardadas para el servicio pedido."""


def ruta_credenciales() -> Path:
    personalizada = os.environ.get("JATS_PUB_CREDENCIALES")
    if personalizada:
        return Path(personalizada)
    return Path.home() / ".jats-pub" / "credenciales.json"


def leer_todas() -> dict:
    ruta = ruta_credenciales()
    if not ruta.exists():
        return {}
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return contenido if isinstance(contenido, dict) else {}


def guardar(servicio: str, datos: dict[str, str]) -> Path:
    ruta = ruta_credenciales()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    todas = leer_todas()
    todas[servicio] = datos
    ruta.write_text(json.dumps(todas, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        ruta.chmod(0o600)
    except OSError:
        pass
    return ruta


def obtener(servicio: str, *campos: str) -> dict[str, str]:
    datos = leer_todas().get(servicio) or {}
    faltan = [c for c in campos if not datos.get(c)]
    if faltan:
        raise CredencialFaltante(
            f"Faltan credenciales de {servicio} ({', '.join(faltan)}). "
            f"Guárdalas con: jats-pub credenciales {servicio}"
        )
    return datos
