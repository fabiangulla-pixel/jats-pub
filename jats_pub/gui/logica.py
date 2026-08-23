"""Logica de la GUI que no depende de Qt: seleccion de formatos y validacion
de entradas. Separada de main_window.py para poder probarla sin levantar
QApplication ni simular clicks (ver feedback_probar_gui_offscreen_no_clicks_reales
en la memoria del proyecto: invocar la logica directo, no clicks reales).
"""

from pathlib import Path

from jats_pub.pipeline import FORMATOS_VALIDOS


def formatos_seleccionados(marcados: dict[str, bool]) -> tuple[str, ...]:
    """A partir de {formato: marcado}, devuelve los formatos activos en el
    mismo orden que FORMATOS_VALIDOS (para que el pipeline los procese en
    orden estable, sin depender del orden de iteracion del dict de la GUI).
    """
    return tuple(formato for formato in FORMATOS_VALIDOS if marcados.get(formato, False))


def validar_entradas(docx: str, metadatos: str) -> str | None:
    """Valida rutas antes de lanzar el pipeline. Devuelve el mensaje de error
    a mostrar, o None si todo esta en orden.
    """
    if not docx.strip():
        return "Selecciona el archivo .docx del articulo."
    if not Path(docx).exists():
        return f"No existe el archivo .docx: {docx}"
    if Path(docx).suffix.lower() != ".docx":
        return f"El articulo debe ser un .docx, se recibio: {Path(docx).suffix}"

    if not metadatos.strip():
        return "Selecciona el archivo .yaml de metadatos."
    if not Path(metadatos).exists():
        return f"No existe el archivo de metadatos: {metadatos}"

    return None
