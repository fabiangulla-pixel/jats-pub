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
| `.html` | Versión web, con metadatos scholarly (Highwire/Dublin Core/JSON-LD) para Google Scholar |
| `.epub` | Libro electrónico |
| `.bib` | Referencias en BibTeX |
| `_crossref.xml` | Depósito CrossRef, validado contra el esquema 5.5.0 |
| `_doaj.json` | Artículo en el formato de la API de DOAJ |

Los chequeos de SciELO y Redalyc se ejecutan sobre el JATS generado y reportan
los incumplimientos antes de que los descubra el indexador. El chequeo
`calidad` corre reglas de estilo deterministas (balance de comillas,
repetición de palabras en ventana de 80 caracteres) sobre el cuerpo del
artículo.

Hay un artículo de demostración completo, con todas sus salidas, en
[samples/](samples/) — sirve como referencia de qué esperar.

### Un número completo de revista

```bash
jats-pub procesar-numero ./numero_29_1 --salida ./salidas
```

Procesa cada par `<articulo>.docx` + `<articulo>.yaml` (o `_metadatos.yaml`)
de la carpeta, uno por artículo. Un artículo que falla no detiene el resto del
número — se reporta al final (`--detener-en-primer-error` para lo contrario).

### Cruce de referencias contra CrossRef

```bash
jats-pub verificar-refs metadatos.yaml
```

Consulta `api.crossref.org` por cada referencia con DOI declarado y compara
autor/año/título contra el registro real — el mismo error de tipeo en la
bibliografía que un revisor humano tarda en encontrar a mano. Requiere red.

### GUI

```bash
pip install -e .[gui]
jats-pub gui
```

Dos pestañas: **Metadatos**, un formulario real de revista/artículo/autores/
referencias (sin tocar YAML a mano, aunque el archivo resultante se puede
seguir editando a mano si se quiere — es el mismo formato de siempre) con
"Guardar y usar en Procesar" para pasar directo a la segunda pestaña; y
**Procesar**, con selectores de `.docx`/salidas, checkboxes de formato y el
mismo reporte de validaciones que la CLI. El pipeline corre en un hilo
aparte para no congelar la interfaz.

Otros comandos: `jats-pub version`, `jats-pub doctor`.

## Estructura

```
jats_pub/
├── cli.py                CLI (typer): version, doctor, procesar, procesar-numero, verificar-refs, gui
├── pipeline.py           orquesta el flujo docx -> JATS -> salidas -> depositos
├── lote.py               procesa un numero completo (varios pares docx+yaml)
├── reporte.py            interpreta un ResultadoPipeline (lineas + fallo bloqueante), lo usan CLI y GUI
├── normalizador_word/    docx -> markdown limpio (convertir, limpieza, secciones)
├── canonico/             JATS y derivados
│   ├── generar_qmd.py    markdown -> documento Quarto
│   ├── render.py         PDF, HTML y EPUB via Quarto
│   ├── pdfa.py           PDF/A para preservacion
│   ├── bibliografia.py   referencias y BibTeX
│   ├── enriquecer.py     metadatos derivados (journal-meta, history, permissions...)
│   ├── metadatos_html.py Highwire/Dublin Core/JSON-LD inyectados en el HTML
│   └── validar.py        validacion contra los esquemas oficiales
├── indexadores/          crossref.py, doaj.py, scielo.py, redalyc.py
├── calidad/               comillas y repeticiones (estilo.py) + cruce con CrossRef (referencias_crossref.py)
├── gui/                  ventana PySide6: pestanias Metadatos (formulario_metadatos.py,
│                         dialogos.py, formulario_logica.py) y Procesar (main_window.py,
│                         worker.py, logica.py, app.py)
├── modelos/              articulo, autor, referencia, revista (pydantic)
├── metadatos.py          lectura del .yaml de entrada
├── db.py                 registro local de lo procesado
└── entorno.py            localiza las herramientas externas
```

Los esquemas oficiales (JATS, MathML, CrossRef) viven versionados en
`jats_pub/canonico/esquemas/` e `jats_pub/indexadores/esquemas/`, para que la
validación no dependa de tener red.

## Compilar el .exe

```bash
pip install -e .[build,gui]
python scripts/build_exe.py
```

Deja `dist/jats-pub.exe` (CLI, consola) y `dist/jats-pub-gui.exe` (GUI, sin
consola). Quarto/Pandoc/veraPDF/Java **no** se empaquetan — el `.exe` los
sigue buscando en el `PATH` en tiempo de ejecución, igual que en modo fuente.

## Desarrollo

```bash
check.bat          # ruff check + ruff format --check + pytest
```

**Sobre 80 tests** pasan en una máquina sin Quarto; los que renderizan PDF,
PDF/A, HTML y EPUB de verdad están marcados con `@requiere_quarto` (ver
[tests/conftest.py](tests/conftest.py)) y se saltan con el motivo explícito en
vez de fallar, porque un fallo diría «el código está roto» cuando lo que falta
es una herramienta externa. Los dos tests que cruzan referencias reales contra
CrossRef están marcados con `@requiere_red` por el mismo motivo. Con Quarto y
red disponibles se ejecuta la suite completa.
