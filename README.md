# jats-pub

Publicación académica *single-source* que corre entera en tu máquina: partes de
un `.docx` con sus metadatos y obtienes el artículo en **JATS canónico** más las
salidas derivadas (PDF, PDF/A, HTML, BibTeX) y los **depósitos listos para los
indexadores**: CrossRef, DOAJ, SciELO y Redalyc.

Es un equivalente local para Windows de lo que hace `gbpublisher`, sin subir el
material a ningún servicio externo.

## Qué resuelve

Un artículo aceptado tiene que salir en varios formatos y depositarse en varios
sistemas, cada uno con su esquema. Hacerlo a mano significa reescribir los mismos
metadatos cinco veces y descubrir los errores cuando el indexador rechaza el
envío. Aquí el `.docx` y un `.yaml` de metadatos son la única fuente: todo lo
demás se genera y **se valida contra los esquemas oficiales** antes de salir.

## Instalación

Requiere **Python 3.12 o superior**.

```bash
pip install -e .
```

Para el renderizado de PDF y HTML hace falta además **[Quarto](https://quarto.org/docs/download/)**
en el `PATH`. Comprueba qué tienes disponible con:

```bash
jats-pub doctor
```

## Uso

```bash
jats-pub procesar articulo.docx --metadatos metadatos.yaml --salida ./salidas
```

Genera, a partir de esa única entrada:

| Salida | Descripción |
|---|---|
| `.xml` | JATS canónico, validado contra el esquema JATS Archiving 1.2 |
| `.pdf` / `_pdfa.pdf` | PDF de lectura y PDF/A para preservación |
| `.html` | Versión web del artículo |
| `.bib` | Referencias en BibTeX |
| `_crossref.xml` | Depósito CrossRef, validado contra el esquema 5.5.0 |
| `_doaj.json` | Artículo en el formato de la API de DOAJ |

Los chequeos de SciELO y Redalyc se ejecutan sobre el JATS generado y reportan
los incumplimientos antes de que los descubra el indexador.

Hay un artículo de demostración completo, con todas sus salidas, en
[samples/](samples/) — sirve como referencia de qué esperar.

Otros comandos: `jats-pub version`, `jats-pub doctor`.

## Estructura

```
jats_pub/
├── cli.py                CLI (typer): version, doctor, procesar
├── pipeline.py           orquesta el flujo docx -> JATS -> salidas -> depositos
├── normalizador_word/    docx -> markdown limpio (convertir, limpieza, secciones)
├── canonico/             JATS y derivados
│   ├── generar_qmd.py    markdown -> documento Quarto
│   ├── render.py         PDF y HTML via Quarto
│   ├── pdfa.py           PDF/A para preservacion
│   ├── bibliografia.py   referencias y BibTeX
│   ├── enriquecer.py     metadatos derivados
│   └── validar.py        validacion contra los esquemas oficiales
├── indexadores/          crossref.py, doaj.py, scielo.py, redalyc.py
├── modelos/              articulo, autor, referencia, revista (pydantic)
├── metadatos.py          lectura del .yaml de entrada
├── db.py                 registro local de lo procesado
└── entorno.py            localiza las herramientas externas
```

Los esquemas oficiales (JATS, MathML, CrossRef) viven versionados en
`jats_pub/canonico/esquemas/` e `jats_pub/indexadores/esquemas/`, para que la
validación no dependa de tener red.

## Desarrollo

```bash
check.bat          # ruff check + ruff format --check + pytest
```

**53 tests: 41 pasan y 12 se saltan** en una máquina sin Quarto. Esos 12 son los
que renderizan PDF, PDF/A y HTML de verdad; están marcados con `@requiere_quarto`
(ver [tests/conftest.py](tests/conftest.py)) y se saltan con el motivo explícito
en vez de fallar, porque un fallo diría «el código está roto» cuando lo que falta
es una herramienta externa. Con Quarto instalado se ejecutan los 53.
