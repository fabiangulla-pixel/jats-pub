"""Persistencia SQLite de metadatos (reemplaza el MySQL de gbpublisher: nada de
servidor que instalar, un solo archivo por proyecto/revista).

Los autores se guardan una vez y se reutilizan entre articulos/numeros de la
misma revista, igual que en gbpublisher: desvincular un autor de un articulo
no lo borra de la base, solo quita la fila de articulo_autores.
"""

import sqlite3
from pathlib import Path

from jats_pub.modelos.articulo import Articulo, TipoArticulo
from jats_pub.modelos.autor import Autor, RolContribuyente
from jats_pub.modelos.referencia import Referencia
from jats_pub.modelos.revista import Revista

ESQUEMA = """
CREATE TABLE IF NOT EXISTS revistas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    issn_impreso TEXT,
    issn_electronico TEXT,
    editor_jefe TEXT,
    email TEXT,
    institucion_editora TEXT NOT NULL,
    licencia TEXT NOT NULL DEFAULT 'CC-BY-4.0',
    url TEXT
);

CREATE TABLE IF NOT EXISTS autores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    apellido TEXT NOT NULL,
    orcid TEXT,
    afiliacion TEXT,
    email TEXT,
    UNIQUE (nombre, apellido, orcid)
);

CREATE TABLE IF NOT EXISTS articulos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    revista_id INTEGER NOT NULL REFERENCES revistas (id),
    titulo TEXT NOT NULL,
    subtitulo TEXT,
    tipo_articulo TEXT NOT NULL,
    resumen_es TEXT NOT NULL,
    resumen_en TEXT,
    doi TEXT
);

CREATE TABLE IF NOT EXISTS articulo_autores (
    articulo_id INTEGER NOT NULL REFERENCES articulos (id),
    autor_id INTEGER NOT NULL REFERENCES autores (id),
    rol TEXT NOT NULL,
    orden INTEGER NOT NULL,
    PRIMARY KEY (articulo_id, autor_id)
);

CREATE TABLE IF NOT EXISTS palabras_clave (
    articulo_id INTEGER NOT NULL REFERENCES articulos (id),
    idioma TEXT NOT NULL,
    palabra TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS referencias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    articulo_id INTEGER NOT NULL REFERENCES articulos (id),
    autores TEXT NOT NULL,
    titulo TEXT NOT NULL,
    anio INTEGER NOT NULL,
    fuente TEXT NOT NULL,
    doi TEXT,
    url TEXT,
    volumen TEXT,
    numero TEXT,
    paginas TEXT
);
"""


def conectar(ruta_db: Path) -> sqlite3.Connection:
    conexion = sqlite3.connect(ruta_db)
    conexion.execute("PRAGMA foreign_keys = ON")
    conexion.executescript(ESQUEMA)
    return conexion


def guardar_revista(conexion: sqlite3.Connection, revista: Revista) -> int:
    cursor = conexion.execute(
        """
        INSERT INTO revistas
            (nombre, issn_impreso, issn_electronico, editor_jefe, email,
             institucion_editora, licencia, url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            revista.nombre,
            revista.issn_impreso,
            revista.issn_electronico,
            revista.editor_jefe,
            revista.email,
            revista.institucion_editora,
            revista.licencia,
            revista.url,
        ),
    )
    conexion.commit()
    return cursor.lastrowid  # type: ignore[return-value]


def _obtener_o_crear_autor(conexion: sqlite3.Connection, autor: Autor) -> int:
    fila = conexion.execute(
        "SELECT id FROM autores WHERE nombre = ? AND apellido = ? AND orcid IS ?",
        (autor.nombre, autor.apellido, autor.orcid),
    ).fetchone()
    if fila is not None:
        return fila[0]
    cursor = conexion.execute(
        "INSERT INTO autores (nombre, apellido, orcid, afiliacion, email) VALUES (?, ?, ?, ?, ?)",
        (autor.nombre, autor.apellido, autor.orcid, autor.afiliacion, autor.email),
    )
    return cursor.lastrowid  # type: ignore[return-value]


def guardar_articulo(conexion: sqlite3.Connection, revista_id: int, articulo: Articulo) -> int:
    cursor = conexion.execute(
        """
        INSERT INTO articulos
            (revista_id, titulo, subtitulo, tipo_articulo, resumen_es, resumen_en, doi)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            revista_id,
            articulo.titulo,
            articulo.subtitulo,
            articulo.tipo_articulo.value,
            articulo.resumen_es,
            articulo.resumen_en,
            articulo.doi,
        ),
    )
    articulo_id: int = cursor.lastrowid  # type: ignore[assignment]

    for orden, autor in enumerate(articulo.autores):
        autor_id = _obtener_o_crear_autor(conexion, autor)
        conexion.execute(
            "INSERT INTO articulo_autores (articulo_id, autor_id, rol, orden) VALUES (?, ?, ?, ?)",
            (articulo_id, autor_id, autor.rol.value, orden),
        )

    for palabra in articulo.palabras_clave_es:
        conexion.execute(
            "INSERT INTO palabras_clave (articulo_id, idioma, palabra) VALUES (?, 'es', ?)",
            (articulo_id, palabra),
        )
    for palabra in articulo.palabras_clave_en:
        conexion.execute(
            "INSERT INTO palabras_clave (articulo_id, idioma, palabra) VALUES (?, 'en', ?)",
            (articulo_id, palabra),
        )

    for referencia in articulo.referencias:
        conexion.execute(
            """
            INSERT INTO referencias
                (articulo_id, autores, titulo, anio, fuente, doi, url, volumen, numero, paginas)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                articulo_id,
                referencia.autores,
                referencia.titulo,
                referencia.anio,
                referencia.fuente,
                referencia.doi,
                referencia.url,
                referencia.volumen,
                referencia.numero,
                referencia.paginas,
            ),
        )

    conexion.commit()
    return articulo_id


def obtener_articulo(conexion: sqlite3.Connection, articulo_id: int) -> Articulo:
    fila = conexion.execute(
        "SELECT titulo, subtitulo, tipo_articulo, resumen_es, resumen_en, doi "
        "FROM articulos WHERE id = ?",
        (articulo_id,),
    ).fetchone()
    if fila is None:
        raise ValueError(f"No existe el articulo con id={articulo_id}")
    titulo, subtitulo, tipo_articulo, resumen_es, resumen_en, doi = fila

    filas_autores = conexion.execute(
        """
        SELECT a.nombre, a.apellido, a.orcid, a.afiliacion, a.email, aa.rol
        FROM articulo_autores aa
        JOIN autores a ON a.id = aa.autor_id
        WHERE aa.articulo_id = ?
        ORDER BY aa.orden
        """,
        (articulo_id,),
    ).fetchall()
    autores = [
        Autor(
            nombre=nombre,
            apellido=apellido,
            orcid=orcid,
            afiliacion=afiliacion,
            email=email,
            rol=RolContribuyente(rol),
        )
        for nombre, apellido, orcid, afiliacion, email, rol in filas_autores
    ]

    palabras_es = [
        fila[0]
        for fila in conexion.execute(
            "SELECT palabra FROM palabras_clave WHERE articulo_id = ? AND idioma = 'es'",
            (articulo_id,),
        ).fetchall()
    ]
    palabras_en = [
        fila[0]
        for fila in conexion.execute(
            "SELECT palabra FROM palabras_clave WHERE articulo_id = ? AND idioma = 'en'",
            (articulo_id,),
        ).fetchall()
    ]

    filas_referencias = conexion.execute(
        """
        SELECT autores, titulo, anio, fuente, doi, url, volumen, numero, paginas
        FROM referencias WHERE articulo_id = ?
        """,
        (articulo_id,),
    ).fetchall()
    columnas_referencia = (
        "autores",
        "titulo",
        "anio",
        "fuente",
        "doi",
        "url",
        "volumen",
        "numero",
        "paginas",
    )
    referencias = [
        Referencia(**dict(zip(columnas_referencia, fila, strict=True)))
        for fila in filas_referencias
    ]

    return Articulo(
        titulo=titulo,
        subtitulo=subtitulo,
        tipo_articulo=TipoArticulo(tipo_articulo),
        autores=autores,
        resumen_es=resumen_es,
        resumen_en=resumen_en,
        palabras_clave_es=palabras_es,
        palabras_clave_en=palabras_en,
        doi=doi,
        referencias=referencias,
    )
