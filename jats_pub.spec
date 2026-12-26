# -*- mode: python ; coding: utf-8 -*-
"""Spec de PyInstaller para jats-pub: un .exe de consola (CLI, incluye el
subcomando `gui`) y un .exe sin consola para lanzar la GUI con doble clic.

Los esquemas XSD/JSON vendorizados (JATS Archiving, CrossRef 5.5.0, MathML3)
son datos, no codigo Python: PyInstaller no los detecta solo, hay que
declararlos en `datas` o entorno.py/crossref.py/etc fallan al buscar
Path(__file__).resolve().parent / "esquemas" / ... dentro del .exe empaquetado
(quedarian ausentes del bundle y romperia la validacion JATS/CrossRef en
produccion, no solo un detalle de build).

Quarto/Pandoc/veraPDF/Java NO se empaquetan (son herramientas externas
localizadas en PATH por entorno.py, igual que en el modo no-empaquetado):
quien use el .exe los sigue necesitando instalados aparte.

Build: `pyinstaller jats_pub.spec --clean` (o `python scripts/build_exe.py`).
"""

from pathlib import Path

RAIZ = Path(SPECPATH)

datas = [
    (str(RAIZ / "jats_pub" / "canonico" / "esquemas"), "jats_pub/canonico/esquemas"),
    (str(RAIZ / "jats_pub" / "indexadores" / "esquemas"), "jats_pub/indexadores/esquemas"),
    # RNG oficial de DocBook 5.2: sin el, el canonico de libros no se valida.
    (str(RAIZ / "jats_pub" / "libros" / "esquemas"), "jats_pub/libros/esquemas"),
    (str(RAIZ / "jats_pub" / "estilos_cita"), "jats_pub/estilos_cita"),
    # Rangos oficiales del ISBN (guiones que exige Thoth).
    (str(RAIZ / "jats_pub" / "datos"), "jats_pub/datos"),
]

hiddenimports = [
    "jats_pub.gui.app",
    "jats_pub.gui.main_window",
    "jats_pub.gui.worker",
    "jats_pub.gui.auditoria_widget",
    "jats_pub.gui.libro_widget",
    "jats_pub.gui.libro_logica",
    # La CLI importa estos modulos dentro de cada comando (arranque rapido);
    # se declaran para no depender de que PyInstaller los descubra.
    "jats_pub.auditor",
    "jats_pub.auditor.catalogo",
    "jats_pub.auditor.modelo",
    "jats_pub.auditor.reglas",
    "jats_pub.auditor.salida",
    "jats_pub.credenciales",
    "jats_pub.identificadores",
    "jats_pub.licencias",
    "jats_pub.pipeline",
    "jats_pub.lote",
    # Libros (la CLI los importa dentro del comando `libro`).
    "jats_pub.estilos",
    "jats_pub.libros",
    "jats_pub.libros.modelos",
    "jats_pub.libros.cargar",
    "jats_pub.libros.citas",
    "jats_pub.libros.docbook",
    "jats_pub.libros.crossref_libro",
    "jats_pub.libros.thoth",
    "jats_pub.libros.quarto_libro",
    "jats_pub.libros.pipeline_libro",
    "jats_pub.libros.thoth_api",
    # Validadores de EPUB/HTML (comando `instalar` y pipelines).
    "jats_pub.validadores_web",
]

excludes = [
    # No usamos numpy/pandas/torch/etc; si algun paquete transitivo los trae
    # solo por opcionalidad, no deben inflar el .exe (ver
    # feedback_pyinstaller_excluir_pila_ml en la memoria del proyecto).
    "numpy",
    "pandas",
    "matplotlib",
    "scipy",
]

analisis_cli = Analysis(
    ["jats_pub/cli.py"],
    pathex=[str(RAIZ)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz_cli = PYZ(analisis_cli.pure)
exe_cli = EXE(
    pyz_cli,
    analisis_cli.scripts,
    analisis_cli.binaries,
    analisis_cli.datas,
    name="jats-pub",
    console=True,
)

analisis_gui = Analysis(
    ["jats_pub/gui/app.py"],
    pathex=[str(RAIZ)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz_gui = PYZ(analisis_gui.pure)
exe_gui = EXE(
    pyz_gui,
    analisis_gui.scripts,
    analisis_gui.binaries,
    analisis_gui.datas,
    name="jats-pub-gui",
    console=False,
)
