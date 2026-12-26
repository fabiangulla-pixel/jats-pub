"""CLI de jats-pub: procesamiento por archivo individual o por lote.

Uso:  jats-pub --help
"""

import subprocess
import sys
from pathlib import Path

import typer

from jats_pub import __version__
from jats_pub.entorno import (
    HerramientaNoEncontrada,
    localizar_java,
    localizar_pandoc,
    localizar_quarto,
    localizar_verapdf,
)

app = typer.Typer(add_completion=False)


@app.callback()
def _configurar_salida() -> None:
    """Single-source publishing: Word -> JATS + PDF/HTML/EPUB + depositos a indexadores."""
    # Con la salida redirigida (tuberia, archivo, GUI), Windows usa cp1252 y
    # las tildes del informe de auditoria salen como simbolos raros.
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure") and (flujo.encoding or "").lower() != "utf-8":
            flujo.reconfigure(encoding="utf-8", errors="replace")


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
    for nombre, localizar in (("java", localizar_java), ("verapdf", localizar_verapdf)):
        try:
            typer.echo(f"[OK] {nombre}: {localizar()}")
        except HerramientaNoEncontrada as error:
            typer.echo(f"[FALTA] {error}")

    from jats_pub.validadores_web import HERRAMIENTAS
    from jats_pub.validadores_web import localizar as localizar_validador

    for herramienta in HERRAMIENTAS.values():
        jar = localizar_validador(herramienta.nombre)
        if jar:
            typer.echo(f"[OK] {herramienta.nombre} {herramienta.version}: {jar}")
        else:
            typer.echo(
                f"[OPCIONAL] {herramienta.descripcion}: jats-pub instalar {herramienta.nombre}"
            )


@app.command()
def instalar(
    herramientas: list[str] = typer.Argument(
        None, help="epubcheck, vnu (o nada para instalar las dos)"
    ),
) -> None:
    """Instala los validadores de EPUB y HTML (versiones fijas, hash comprobado)."""
    from jats_pub.validadores_web import (
        HERRAMIENTAS,
        DescargaCorrupta,
        HerramientaDesconocida,
    )
    from jats_pub.validadores_web import instalar as instalar_herramienta

    fallo = False
    for nombre in herramientas or list(HERRAMIENTAS):
        try:
            instalar_herramienta(nombre, progreso=typer.echo)
        except HerramientaDesconocida as error:
            typer.echo(str(error))
            raise typer.Exit(code=2) from None
        except (DescargaCorrupta, OSError) as error:
            typer.echo(f"[ERROR] {nombre}: {error}")
            fallo = True
    if fallo:
        raise typer.Exit(code=1)


@app.command()
def procesar(
    docx: Path = typer.Argument(..., help="Articulo en Word (.docx)"),
    metadatos: Path = typer.Option(..., "--metadatos", "-m", help="YAML de revista+articulo"),
    salidas: Path = typer.Option(Path("salidas"), "--salidas", "-s", help="Carpeta de salidas"),
    formatos: str = typer.Option(
        "jats,pdf,html",
        "--formatos",
        "-f",
        help="ej: jats,pdf,pdfa,html,epub,crossref,doaj,scielo,redalyc,calidad,auditoria",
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
def libro(
    ficha: Path = typer.Argument(..., help="YAML del libro (clave 'libro' con ficha y piezas)"),
    salidas: Path = typer.Option(Path("salidas"), "--salidas", "-s", help="Carpeta de salidas"),
    formatos: str = typer.Option(
        "docbook,pdf,html,epub",
        "--formatos",
        "-f",
        help="ej: docbook,pdf,html,epub,crossref,thoth",
    ),
) -> None:
    """Libro completo: ficha + piezas -> DocBook/PDF/HTML/EPUB/Crossref/Thoth."""
    from jats_pub.libros.cargar import LibroInvalido
    from jats_pub.libros.pipeline_libro import (
        FormatoLibroDesconocido,
        hubo_fallo_libro,
        lineas_reporte_libro,
        procesar_libro,
    )

    tupla = tuple(f.strip() for f in formatos.split(",") if f.strip())
    try:
        resultado = procesar_libro(ficha, salidas, formatos=tupla)
    except (LibroInvalido, FormatoLibroDesconocido) as error:
        typer.echo(f"[error] {error}")
        raise typer.Exit(code=2) from error
    for linea in lineas_reporte_libro(resultado):
        typer.echo(linea)
    if hubo_fallo_libro(resultado):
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
        help="ej: jats,pdf,pdfa,html,epub,crossref,doaj,scielo,redalyc,calidad,auditoria",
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


@app.command()
def auditar(
    ruta: Path = typer.Argument(..., help="Archivo JATS (.xml) o carpeta con varios"),
    html: Path | None = typer.Option(None, "--html", help="Guardar el informe en HTML"),
    json_salida: Path | None = typer.Option(None, "--json", help="Guardar el informe en JSON"),
    sin_imagenes: bool = typer.Option(
        False, "--sin-imagenes", help="No comprobar que existan las imagenes referenciadas"
    ),
) -> None:
    """Audita cualquier XML JATS (propio o de otra herramienta) por capas:
    codificacion, buena formacion, esquema, identificadores, coherencia,
    contenido minimo y JATS4R. Sale con codigo 1 si hay hallazgos bloqueantes.
    """
    from jats_pub.auditor import auditar_archivo, informe_html, informe_json, lineas_informe

    if ruta.is_dir():
        archivos = sorted(ruta.glob("*.xml"))
        if not archivos:
            typer.echo(f"No hay archivos .xml en {ruta}")
            raise typer.Exit(code=2)
    elif ruta.exists():
        archivos = [ruta]
    else:
        typer.echo(f"No existe: {ruta}")
        raise typer.Exit(code=2)

    informes = [auditar_archivo(a, verificar_imagenes=not sin_imagenes) for a in archivos]
    for informe in informes:
        for linea in lineas_informe(informe):
            typer.echo(linea)
        typer.echo("")

    if html is not None:
        html.write_text(informe_html(informes), encoding="utf-8")
        typer.echo(f"Informe HTML: {html}")
    if json_salida is not None:
        json_salida.write_text(informe_json(informes), encoding="utf-8")
        typer.echo(f"Informe JSON: {json_salida}")

    if len(informes) > 1:
        aptos = sum(1 for i in informes if i.apto)
        typer.echo(f"{aptos}/{len(informes)} archivos aptos para deposito")
    if not all(i.apto for i in informes):
        raise typer.Exit(code=1)


@app.command()
def credenciales(
    servicio: str = typer.Argument(..., help="crossref, doaj o thoth"),
) -> None:
    """Guarda las credenciales de Crossref, DOAJ o Thoth en ~/.jats-pub/credenciales.json
    (nunca en el YAML del proyecto, que se comparte).
    """
    from jats_pub.credenciales import guardar

    if servicio == "crossref":
        usuario = typer.prompt("Usuario de Crossref (login_id)")
        clave = typer.prompt("Clave de Crossref", hide_input=True)
        ruta = guardar("crossref", {"usuario": usuario, "clave": clave})
    elif servicio == "doaj":
        api_key = typer.prompt("API key de DOAJ", hide_input=True)
        ruta = guardar("doaj", {"api_key": api_key})
    elif servicio == "thoth":
        token = typer.prompt("Token personal de Thoth", hide_input=True)
        imprint = typer.prompt("Id del sello (imprint) en Thoth (UUID)")
        ruta = guardar("thoth", {"token": token, "imprint_id": imprint.strip()})
    else:
        typer.echo("Servicio desconocido: usa 'crossref', 'doaj' o 'thoth'.")
        raise typer.Exit(code=2)
    typer.echo(f"Credenciales de {servicio} guardadas en {ruta}")


@app.command("enviar-crossref")
def enviar_crossref(
    deposito: Path = typer.Argument(..., help="XML de deposito (<articulo>_crossref.xml)"),
    produccion: bool = typer.Option(
        False,
        "--produccion",
        help="Registrar de verdad en doi.crossref.org (por defecto va al servidor de PRUEBA)",
    ),
) -> None:
    """Valida el deposito contra el esquema 5.5.0 y, si es valido, lo sube a Crossref."""
    from jats_pub.credenciales import CredencialFaltante, obtener
    from jats_pub.indexadores.crossref import enviar_deposito, validar_deposito

    xml = deposito.read_text(encoding="utf-8")
    validacion = validar_deposito(xml)
    if not validacion.valido:
        typer.echo("[crossref] El deposito NO es valido; no se envia:")
        for error in validacion.errores[:10]:
            typer.echo(f"  - {error}")
        raise typer.Exit(code=1)
    try:
        datos = obtener("crossref", "usuario", "clave")
    except CredencialFaltante as error:
        typer.echo(f"[crossref] {error}")
        raise typer.Exit(code=2) from error
    if produccion and not typer.confirm(
        "Esto registra los DOI de verdad en Crossref. Continuar?", default=False
    ):
        raise typer.Exit(code=1)
    respuesta = enviar_deposito(
        xml, datos["usuario"], datos["clave"], prueba=not produccion, nombre_archivo=deposito.name
    )
    typer.echo(f"[crossref] {respuesta.detalle}")
    if not respuesta.exito:
        raise typer.Exit(code=1)


@app.command("enviar-doaj")
def enviar_doaj(
    articulo_json: Path = typer.Argument(..., help="JSON de DOAJ (<articulo>_doaj.json)"),
) -> None:
    """Valida el JSON de DOAJ y, si no tiene errores criticos, lo envia por API."""
    import json

    from jats_pub.credenciales import CredencialFaltante, obtener
    from jats_pub.indexadores.doaj import enviar_articulo, validar_articulo_doaj

    payload = json.loads(articulo_json.read_text(encoding="utf-8"))
    validacion = validar_articulo_doaj(payload)
    if not validacion.valido:
        typer.echo("[doaj] El articulo tiene errores criticos; no se envia:")
        for error in validacion.errores:
            typer.echo(f"  - {error}")
        raise typer.Exit(code=1)
    try:
        datos = obtener("doaj", "api_key")
    except CredencialFaltante as error:
        typer.echo(f"[doaj] {error}")
        raise typer.Exit(code=2) from error
    respuesta = enviar_articulo(payload, datos["api_key"])
    sufijo = f" (id {respuesta.id_articulo})" if respuesta.id_articulo else ""
    typer.echo(f"[doaj] {respuesta.detalle}{sufijo}")
    if not respuesta.exito:
        raise typer.Exit(code=1)


@app.command("enviar-thoth")
def enviar_thoth(
    ficha: Path = typer.Argument(..., help="Ficha del libro (libro.yaml)"),
    simular: bool = typer.Option(
        False, "--simular", help="Recorre todo y muestra los pasos sin escribir nada en Thoth"
    ),
    imprint: str = typer.Option(
        None, "--imprint", help="Id del sello en Thoth (por defecto, el de las credenciales)"
    ),
    pdf: Path = typer.Option(None, "--pdf", help="PDF a subir (por defecto, el de salidas/)"),
    epub: Path = typer.Option(None, "--epub", help="EPUB a subir (por defecto, el de salidas/)"),
    tapa: Path = typer.Option(None, "--tapa", help="Tapa en JPEG"),
    sin_archivos: bool = typer.Option(
        False, "--sin-archivos", help="Crear la obra sin subir PDF, EPUB ni tapa"
    ),
) -> None:
    """Crea el libro y sus capítulos en Thoth por la API y sube PDF, EPUB y tapa."""
    from jats_pub.credenciales import CredencialFaltante, leer_todas, obtener
    from jats_pub.libros.cargar import LibroInvalido, cargar_libro
    from jats_pub.libros.thoth import generar_thoth, revisar_thoth
    from jats_pub.libros.thoth_api import ClienteThoth, ErrorThoth, enviar_a_thoth

    try:
        libro = cargar_libro(ficha)
    except LibroInvalido as error:
        typer.echo(str(error))
        raise typer.Exit(code=2) from error
    revision = revisar_thoth(libro)
    for aviso in revision.avisos:
        typer.echo(f"[thoth] aviso: {aviso}")
    if not revision.apto:
        typer.echo("[thoth] No se envía, hay errores:")
        for error in revision.errores:
            typer.echo(f"  - {error}")
        raise typer.Exit(code=1)

    token = None
    guardadas = leer_todas().get("thoth") or {}
    imprint = imprint or guardadas.get("imprint_id") or ""
    if not simular:
        try:
            token = obtener("thoth", "token")["token"]
        except CredencialFaltante as error:
            typer.echo(f"[thoth] {error}")
            raise typer.Exit(code=2) from error
        if not typer.confirm(
            f"Esto crea «{libro.titulo}» y sus capítulos en Thoth. ¿Continuar?", default=False
        ):
            raise typer.Exit(code=1)
    elif not imprint:
        imprint = "00000000-0000-4000-8000-000000000000"  # basta para simular

    archivos: dict[str, Path] = {}
    if not sin_archivos:
        # Lo que se indica se usa tal cual (si falta, lo frena la revisión);
        # si no, el primero que exista en salidas/, con el PDF/A primero.
        salidas = ficha.parent / "salidas"
        por_defecto = {
            "PDF": [salidas / f"{ficha.stem}_pdfa.pdf", salidas / f"{ficha.stem}.pdf"],
            "EPUB": [salidas / f"{ficha.stem}.epub"],
            "tapa": [],
        }
        for tipo, indicada in (("PDF", pdf), ("EPUB", epub), ("tapa", tapa)):
            elegida = indicada or next((r for r in por_defecto[tipo] if r.is_file()), None)
            if elegida is not None:
                archivos[tipo] = elegida
        for tipo, ruta in archivos.items():
            typer.echo(f"[thoth] {tipo} a subir: {ruta}")

    datos = generar_thoth(libro, ficha.parent)
    try:
        informe = enviar_a_thoth(
            datos, ClienteThoth(token), imprint, simular=simular, archivos=archivos
        )
    except ErrorThoth as error:
        typer.echo(f"[thoth] {error}")
        raise typer.Exit(code=1) from error
    for paso in informe.pasos:
        typer.echo(f"  {paso}")
    for aviso in informe.avisos:
        typer.echo(f"[thoth] aviso: {aviso}")
    if simular:
        typer.echo(f"[thoth] Simulación: {len(informe.pasos)} pasos, no se escribió nada.")
    else:
        typer.echo(
            f"[thoth] Creado: {informe.url_obra} ({len(informe.capitulos)} capítulos). "
            "Queda como «de próxima aparición»: el paso a publicado se hace en Thoth."
        )
        for tipo, url in informe.archivos.items():
            typer.echo(f"[thoth] {tipo} subido: {url}")


if __name__ == "__main__":
    app()
