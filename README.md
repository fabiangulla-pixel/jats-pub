# jats-pub

Publicación académica *single-source* que corre entera en tu máquina, para
**revistas y libros**:

- **Revistas:** a partir de un `.docx` y sus metadatos se obtiene el artículo en
  **JATS canónico**, las salidas derivadas (PDF, PDF/A, HTML, EPUB, BibTeX) y
  los **depósitos listos para los indexadores**: Crossref, DOAJ, SciELO y
  Redalyc.
- **Libros:** a partir de una ficha YAML y una pieza por archivo (Markdown o
  Word) se obtiene el **canónico DocBook 5.2**, el libro compuesto en PDF, HTML
  y EPUB, el depósito **Crossref** por capítulo y el depósito **Thoth**.

Es un clon para Windows de [gbpublisher](https://github.com/albertomoyano/gbpublisher),
implementado por cuenta propia, que no sube el material a ningún servicio
externo. La comparación con gbpublisher, función por función, está en
[ROADMAP.md](ROADMAP.md).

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
| `_crossref.xml` | Depósito CrossRef, validado contra el esquema 5.5.0: resúmenes, ORCID, ROR, financiamiento, licencia y lista de referencias |
| `_doaj.json` | Artículo en el formato de la API de DOAJ |
| `_auditoria.html` | Informe del auditor JATS (formato `auditoria`) |

Los chequeos de SciELO y Redalyc se ejecutan sobre el JATS generado y reportan
los incumplimientos antes de que los descubra el indexador. El chequeo
`calidad` corre reglas de estilo deterministas (balance de comillas,
repetición de palabras en ventana de 80 caracteres) sobre el cuerpo del
artículo.

Hay un artículo de demostración completo, con todas sus salidas, en
[samples/](samples/) — sirve como referencia de qué esperar.

### Metadatos que entran al JATS y a Crossref

Además de título, autores, resúmenes y fechas, el `.yaml` admite (ver la
muestra en [samples/articulo_demo_metadatos.yaml](samples/articulo_demo_metadatos.yaml)):

- **Identificadores verificados**: ORCID, ISSN y ROR se comprueban con su
  dígito verificador al cargar el archivo; un número mal copiado se rechaza
  con un mensaje claro en lugar de llegar al depósito. DOI y Funder ID se
  normalizan (se aceptan pegados como URL).
- **Afiliación con ROR**, **autor de correspondencia** y **roles CRediT** de
  cada autor (`<role vocab="credit">`, como piden SciELO y JATS4R).
- **Financiamiento estructurado**: financiador con Funder ID o ROR y número de
  proyecto → `<funding-group>` en JATS y `fundref` en Crossref.
- **Título en inglés**, **declaración de conflicto de intereses**, abreviatura
  de la revista y catálogo de licencias con identificador SPDX.
- **Tipo de cada referencia** (revista, libro, tesis, web…) e ISSN de la fuente
  citada → `<element-citation publication-type>` y `citation_list` de Crossref.

El JATS final lleva siempre `pub-date`, volumen, número, páginas, historia
editorial y la lista **completa** de referencias (Quarto solo incluía las
citadas en el texto).

### Auditor JATS

```bash
jats-pub auditar articulo.xml --html informe.html
jats-pub auditar ./carpeta_con_xml --json informe.json
```

Audita **cualquier** XML JATS — el de jats-pub, el que exporta OJS o el de un
proveedor de marcación — por capas: codificación, buena formación, esquema
JATS 1.2, imágenes referenciadas, identificadores (dígitos verificadores de
ORCID, ISSN y ROR; DOI procesables), coherencia interna (licencia, fechas,
idiomas, restos de conversión de Word/Markdown, referencias cruzadas rotas),
metadatos mínimos y recomendaciones JATS4R de accesibilidad. Cada hallazgo
trae un código estable, su impacto (bloqueante, indexación, reutilización,
accesibilidad), por qué importa y qué hacer. El informe HTML se puede enviar
tal cual a la revista; el JSON guarda la huella SHA-256 del archivo y las
versiones usadas, para que la auditoría sea reproducible. Sale con código 1
si hay hallazgos bloqueantes.

### Envío a Crossref y DOAJ

```bash
jats-pub credenciales crossref          # se guardan en ~/.jats-pub/credenciales.json
jats-pub enviar-crossref salidas/articulo_crossref.xml            # servidor de PRUEBA
jats-pub enviar-crossref salidas/articulo_crossref.xml --produccion
jats-pub credenciales doaj
jats-pub enviar-doaj salidas/articulo_doaj.json
```

Antes de enviar se valida otra vez; un depósito inválido no sale. Las claves
viven en el directorio del usuario, nunca en el `.yaml` del proyecto (que se
comparte con autores y vive en carpetas sincronizadas). Por defecto Crossref
recibe en `test.crossref.org`; registrar DOI de verdad exige `--produccion` y
una confirmación.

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

### Libros

```bash
jats-pub libro samples/libro_demo/libro.yaml -s salidas -f docbook,pdf,html,epub,crossref,thoth
```

La ficha del libro (`libro.yaml`, ejemplo completo en `samples/libro_demo/`)
lleva:

- **Identificación:** título y subtítulo (y los originales si es traducción),
  idioma, tipo (monografía, obra colectiva, manual), edición, editorial, lugar
  y fecha.
- **ISBN por formato:** el impreso y el PDF comparten uno, el EPUB lleva el suyo
  y el PDF puede tener uno propio. Se verifica el dígito de control; un ISBN-10
  se convierte a 13.
- **Encuadernación**, DOI, licencia SPDX y titular de los derechos.
- **Clasificación:** resumen en dos idiomas, palabras clave, materias
  **Thema** y **BISAC**, y colección.
- **Financiamiento** del libro.
- **Siglas y glosario**, con remisiones «véase».
- **Índice analítico** (`indice:`): cada término con las formas en que
  aparece en el texto (sin forma, se busca el término) y sus remisiones
  «véase». Los términos se marcan solos donde aparecen, salvo en títulos,
  citas, enlaces, siglas, glosario y bibliografía. Lo que el texto no deja
  encontrar (un pronombre, una paráfrasis) se marca a mano con
  `[ella]{.indice termino="Ostrom, Elinor"}`. La revisión avisa de los
  términos que no aparecen en ninguna pieza.
- **Bibliografía** y **estilo de cita** (`estilo_cita`): `apa` (por defecto),
  `iso690`, `iso690-numerico`, `ieee`, `vancouver` o `chicago`. El mismo
  estilo vale para la ficha de una revista.
- **Piezas:** dedicatoria, prólogo, prefacio, introducción, capítulos (con su
  parte), epílogo, apéndices, siglas, glosario, bibliografía, índice
  analítico y colofón. Cada
  pieza puede tener autores, DOI, resumen, financiamiento e idioma y título
  originales propios.

Salidas:

- **`docbook`:** canónico DocBook 5.2 validado contra el RNG oficial de OASIS
  (con lxml, sin Java), con todos los enlaces internos comprobados.
- **`pdf`, `pdfa`, `html`, `epub`:** libro compuesto con Quarto (el PDF/A-2b se
  valida con veraPDF, y el EPUB y el HTML con los validadores del W3C; ver
  abajo). La página de créditos
  sale de la ficha, con el ISBN rotulado por formato, y en el PDF va al reverso
  de la portada. Partes numeradas, siglas y glosario en párrafo francés con
  raya, citas enlazadas a la bibliografía. El índice analítico del PDF lleva
  números de página (makeindex, orden alfabético español); en HTML y EPUB,
  que no tienen páginas, enlaza a los capítulos donde aparece cada término.
  En DocBook los términos van como `<indexterm>`.
- **`crossref`:** depósito 5.5.0 del libro más un `content_item` por capítulo
  con DOI. Cada capítulo lleva solo las obras que cita su texto.
- **`thoth`:** JSON con la forma de la API GraphQL de Thoth (obra, títulos y
  resúmenes por idioma, contribuciones, publicaciones por formato con el ISBN
  con guiones, materias, financiamiento, capítulos y referencias), con una
  revisión previa que frena lo que Thoth rechazaría.

### Enviar a Thoth

```bash
jats-pub credenciales thoth                               # token personal e id del sello
jats-pub enviar-thoth samples/libro_demo/libro.yaml --simular  # muestra los pasos, no escribe
jats-pub enviar-thoth samples/libro_demo/libro.yaml            # crea la obra y sus capítulos
```

Crea el libro como «de próxima aparición» con todos sus datos y cada capítulo
como obra hija. Antes de escribir revisa la ficha y frena si hay errores. Si
ya hay una obra con el DOI del libro, no crea nada. Reutiliza las personas por
ORCID y las instituciones por ROR o DOI de Funder, para no llenar Thoth de
duplicados. Si algo falla a mitad de camino, dice qué obra quedó creada.

Después de crear la obra sube los archivos: el PDF (prefiere
`salidas/libro_pdfa.pdf` sobre `salidas/libro.pdf`), el EPUB
(`salidas/libro.epub`) y, si se indica, la tapa en JPEG. Cada uno se puede
señalar a mano con `--pdf`, `--epub` y `--tapa`; `--sin-archivos` no sube
ninguno. Los archivos se revisan antes de crear nada. Si una subida falla, la
obra queda creada y el aviso dice qué subir en la web de Thoth. La
actualización de una obra que ya existe se hace por ahora en la web.

### Validar EPUB y HTML

```bash
jats-pub instalar          # EPUBCheck 5.4.0 y Nu Html Checker 26.12.22
```

Se instalan en `~/.jats-pub/herramientas`, en versiones fijas y con el hash
comprobado; necesitan Java. Desde entonces, todo EPUB y HTML que genera jats-pub
(artículos y libros) pasa por EPUBCheck o por el Nu Html Checker. Los avisos
que vienen de la plantilla de Quarto se cuentan aparte y no hacen fallar el
proceso. Si no están instalados, el informe dice «sin validar» y sigue.

### GUI

```bash
pip install -e .[gui]
jats-pub gui
```

Cuatro pestañas: **Metadatos**, un formulario real de revista/artículo/autores/
financiamiento/referencias (sin tocar YAML a mano, aunque el archivo resultante
se puede seguir editando a mano si se quiere — es el mismo formato de siempre)
con "Guardar y usar en Procesar" para pasar directo a la segunda pestaña;
**Procesar**, con selectores de `.docx`/salidas, checkboxes de formato y el
mismo reporte de validaciones que la CLI; y **Auditar JATS**, que audita uno o
varios XML y guarda el informe en HTML o JSON; y **Libro**, que abre o crea
la ficha de un libro y edita todo: datos, autores, siglas, glosario (con
remisiones «véase» que siguen al término si se renombra o se borra),
índice analítico (con las mismas remisiones), referencias (con la clave `@Clave` con que se citan), financiamiento y la lista
de piezas. «Revisar ficha» la valida en segundos sin componer, incluidas las
citas del texto que no tienen referencia; «Generar libro» produce los formatos
elegidos. El pipeline, la auditoría y la composición del libro corren en hilos
aparte para no congelar la interfaz.

Otros comandos: `jats-pub version`, `jats-pub doctor` (revisa Quarto, Pandoc,
Java, veraPDF y los validadores), `jats-pub instalar`. El historial de
cambios está en [CHANGELOG.md](CHANGELOG.md).

## Estructura

```
jats_pub/
├── cli.py                CLI (typer): version, doctor, procesar, procesar-numero, libro,
│                         verificar-refs, auditar, credenciales, enviar-crossref, enviar-doaj,
│                         enviar-thoth, instalar, gui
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
├── auditor/              auditor JATS: catalogo de mensajes, reglas por capas, informe HTML/JSON
├── libros/               libros: modelos (ficha y piezas), cargar, docbook, crossref_libro,
│                         thoth, thoth_api (envío por GraphQL), quarto_libro (PDF/HTML/EPUB),
│                         citas, pipeline_libro
├── estilos.py           estilos de cita (CSL oficiales en estilos_cita/)
├── validadores_web.py   EPUBCheck y Nu Html Checker: instalación verificada y lectura del informe
├── identificadores.py    ORCID/ISSN/ROR/ISBN con digito verificador; DOI y Funder ID normalizados
├── licencias.py          catalogo de licencias SPDX con su URL
├── credenciales.py       claves de Crossref/DOAJ en ~/.jats-pub (fuera del proyecto)
├── calidad/               comillas y repeticiones (estilo.py) + cruce con CrossRef (referencias_crossref.py)
├── gui/                  ventana PySide6: pestanias Metadatos (formulario_metadatos.py,
│                         dialogos.py, formulario_logica.py), Procesar (main_window.py,
│                         worker.py, logica.py, app.py), Auditar JATS (auditoria_widget.py)
│                         y Libro (libro_widget.py, libro_logica.py)
├── modelos/              articulo, autor, referencia, revista, financiador, credit (pydantic)
├── metadatos.py          lectura del .yaml de entrada
├── db.py                 registro local de lo procesado
└── entorno.py            localiza las herramientas externas
```

Los esquemas oficiales (JATS, MathML, Crossref, DocBook) viven versionados en
`jats_pub/canonico/esquemas/`, `jats_pub/indexadores/esquemas/` y
`jats_pub/libros/esquemas/`, para que la validación no dependa de tener red.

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

**Unas 340 pruebas.** La mayoría pasan en una máquina sin Quarto (el enriquecimiento del
JATS se prueba sobre una salida real de Quarto guardada en `tests/fixtures/` y
se valida contra el XSD oficial); los que renderizan PDF,
PDF/A, HTML y EPUB de verdad están marcados con `@requiere_quarto` (ver
[tests/conftest.py](tests/conftest.py)) y se saltan con el motivo explícito en
vez de fallar, porque un fallo diría «el código está roto» cuando lo que falta
es una herramienta externa. Los dos tests que cruzan referencias reales contra
CrossRef están marcados con `@requiere_red` por el mismo motivo. Con Quarto y
red disponibles se ejecuta la suite completa.
