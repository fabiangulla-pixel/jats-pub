# Cambios

## 0.6.0 — 26 de diciembre de 2026

### Nuevo

- **Índice analítico del libro.** Los términos van en la ficha (`indice:`)
  con las formas en que aparecen en el texto y sus remisiones «véase», y una
  pieza `tipo: indice` dice dónde va. Un filtro Lua de Pandoc los marca solos
  donde aparecen (no en títulos, citas, enlaces, siglas, glosario ni
  bibliografía); lo que el texto no deja encontrar se marca a mano con
  `[texto]{.indice termino="…"}`.
  - PDF y PDF/A: índice a dos columnas con números de página, ordenado como
    en español (sin tildes, la ñ después de la n). Quarto corre makeindex.
  - HTML y EPUB: cada término enlaza a los capítulos donde aparece.
  - DocBook: los términos van como `<indexterm>` y la pieza como `<index>`.
  - La revisión de la ficha avisa de los términos que no aparecen en el
    texto, y la pestaña Libro tiene una lista «Índice» para editarlos.
- **`enviar-thoth` sube el PDF, el EPUB y la tapa** tras crear la obra, por el
  flujo de subida de la API de Thoth (pedir la subida con el SHA-256, subir el
  archivo a la URL firmada y cerrarla). Por defecto toma el PDF/A o el PDF y el
  EPUB de `salidas/`; `--pdf`, `--epub` y `--tapa` los señalan a mano y
  `--sin-archivos` no sube nada.
  - Los archivos se revisan antes de escribir nada en Thoth: que existan, que
    la extensión cuadre y que la tapa sea de verdad un JPEG.
  - Si una subida falla, la obra ya está creada: se avisa qué subir en la web
    en vez de abortar.

### Cambios

- El informe de validación lleva tildes (VÁLIDO, INVÁLIDO, «según»…).
- Se regeneraron las salidas del artículo de ejemplo; el HTML declara ahora
  `lang="es"`.

## 0.5.0 — 26 de diciembre de 2026

### Nuevo

- **Envío a Thoth por la API** (`jats-pub enviar-thoth libro.yaml`). Crea en
  Thoth el libro como «de próxima aparición» con sus títulos y resúmenes por
  idioma, idiomas, publicaciones, materias, referencias, financiamiento y
  autoría, y cada capítulo como obra hija.
  - `--simular` muestra todos los pasos sin escribir nada.
  - Revisa la ficha antes y frena si hay errores.
  - No duplica: si el DOI del libro ya está en Thoth no crea nada, y
    reutiliza personas por ORCID e instituciones por ROR o DOI de Funder.
  - Si falla a mitad de camino, dice qué obra quedó creada.
  - El token personal y el id del sello se guardan con
    `jats-pub credenciales thoth`, fuera del proyecto.
- **Pestaña «Libro» completa**: autores, siglas, glosario, referencias y
  financiamiento se editan con diálogos que validan al aceptar.
  - Las remisiones «véase» del glosario solo apuntan a términos que existen;
    si un término se renombra, las remisiones lo siguen, y si se borra,
    desaparecen.
  - Cada referencia muestra la clave con que se cita (`@FalsBorda1979`).
- **«Revisar ficha» detecta citas sin referencia** en el texto de las piezas,
  sin confundirlas con correos ni con referencias cruzadas (`@fig-…`).
- **ISBN con guiones** según los rangos oficiales de la Agencia Internacional
  del ISBN (incluidos en `jats_pub/datos/isbn/`). Thoth los exige, y los
  guiones no se pueden deducir sin esa tabla.

### Cambios

- **El JSON de Thoth sigue el esquema actual de la API** (versión 2 del
  formato): el título y los resúmenes son entidades aparte con su idioma, el
  ORCID va en la persona, las afiliaciones y el financiamiento apuntan a una
  institución, y el ISBN va con guiones. La forma de 0.3.0 seguía un esquema
  que Thoth ya no acepta.
- El PDF que comparte el ISBN del impreso va a Thoth sin ISBN propio, porque
  Thoth no admite el mismo ISBN en dos publicaciones. La revisión lo avisa.

## 0.4.0 — 25 de diciembre de 2026

Fase 2 de libros: la pestaña «Libro» en la interfaz, estilos de cita, PDF/A
del libro y validación oficial de EPUB y HTML.

### Nuevo

- **Pestaña «Libro» en la interfaz.** Abre o crea la ficha, edita los datos
  de uso diario (ISBN, Thema, BISAC, licencia, estilo de cita…) y la lista de
  piezas (agregar, quitar, reordenar, elegir archivo).
  - «Revisar ficha» valida en segundos, sin componer nada: ISBN, códigos,
    archivos que faltan y aptitud para Thoth, todo en lenguaje llano.
  - «Generar libro» corre en segundo plano y muestra el mismo informe que la
    CLI.
  - Lo que el formulario no muestra (autores, siglas, glosario, referencias,
    datos ocultos de cada pieza) se conserva al guardar, aunque se reordenen
    las piezas.
  - Nunca se guarda una ficha que la CLI rechazaría, y al cerrar avisa si
    quedaron cambios sin guardar.
- **Estilos de cita**: APA 7, ISO 690 (autor-fecha y numérico), IEEE,
  Vancouver y Chicago, con los CSL oficiales del proyecto Citation Style
  Language (`estilo_cita` en la ficha del libro o de la revista).
  gbpublisher usa paquetes de LaTeX, así que su estilo solo llega al PDF.
  Aquí el mismo estilo sale en PDF, HTML, EPUB, JATS y DocBook.
- **DocBook en una sola pasada de citeproc**: con un estilo numérico las
  citas siguen el orden de todo el libro en vez de reiniciar en [1] en cada
  capítulo, y la bibliografía del DocBook sale con el estilo elegido.
- **PDF/A-2b del libro** (`-f pdfa`), validado con veraPDF, con título,
  autor, DOI, licencia y palabras clave en los metadatos XMP.
- **Validación de EPUB con EPUBCheck y de HTML con el Nu Html Checker**,
  los validadores oficiales del W3C, en artículos y libros.
  - `jats-pub instalar` los descarga en versiones fijas (EPUBCheck 5.4.0,
    vnu 26.12.22) y comprueba el hash antes de descomprimir.
  - Los avisos que vienen de la plantilla de Quarto se separan y no hacen
    fallar el libro, porque el editor no puede corregirlos.
  - Si un validador no está instalado, el informe lo dice y sigue.
- `jats-pub doctor` revisa también Java, veraPDF, EPUBCheck y vnu.

### Errores corregidos

- **El HTML y el EPUB de los artículos declaraban `lang="en"`** aunque el
  texto estuviera en español. Lo detectó el Nu Html Checker. Lectores de
  pantalla, buscadores y la división de palabras usaban el idioma
  equivocado, y el PDF rotulaba «Table» y «Figure» en inglés. Ahora cada
  salida declara el idioma de la revista.
- **El PDF/A del libro salía sin título ni autor**, aunque veraPDF lo daba
  por válido. Quarto compila un libro como `index.tex`, así que pdfx buscaba
  `index.xmpdata` y no lo encontraba.
- Límite conocido: con varios autores, pdfx deja vacío el campo Autor de la
  información del documento. Los autores sí quedan, uno por uno, en los
  metadatos XMP, que son los que manda la norma PDF/A.

## 0.3.0 — 25 de diciembre de 2026

jats-pub deja de ser solo de revistas. El objetivo es clonar y superar a
gbpublisher entero, así que esta versión agrega **libros**: lo que
gbpublisher trae hasta su versión 0.0.488, y en varios puntos algo más.
La comparación completa está en el nuevo [ROADMAP.md](ROADMAP.md).

### Libros (nuevo)

- **Ficha de libro y de piezas** (`jats_pub/libros/`):
  - ISBN por formato, con dígito de control: el impreso y el PDF comparten
    uno, el EPUB lleva el suyo y el PDF puede tener uno propio. Un ISBN-10 se
    convierte a 13.
  - Encuadernación, materias Thema y BISAC, colección.
  - Financiamiento del libro y de cada pieza.
  - Piezas traducidas, con su idioma y título original.
  - Partes; siglas y glosario con remisiones «véase».
- **Canónico DocBook 5.2** validado contra el RNG oficial de OASIS con lxml.
  gbpublisher necesita jing, es decir, Java. Además se comprueba que cada
  enlace interno (cita, remisión) apunte a un id existente.
- **PDF, HTML y EPUB del libro** con Quarto:
  - página de créditos generada desde la ficha, con el ISBN rotulado por
    formato; en el PDF va al reverso de la portada;
  - siglas y glosario en párrafo francés con raya;
  - una sigla con desarrollo en otro idioma sale en cursiva y una en el mismo
    idioma en redonda (la misma regla que gbpublisher 0.0.487).
- **Depósito Crossref de libros**, con un `content_item` por capítulo con DOI.
  Cada capítulo lleva solo las referencias que cita su texto; gbpublisher
  manda la lista entera.
- **Depósito Thoth** en JSON, con la forma de la API de Thoth: obra
  «de próxima aparición», contribuciones, una publicación por formato,
  materias, financiamiento, capítulos y referencias. Una revisión previa frena
  lo que Thoth rechazaría. El envío por la API viene en la próxima versión.
- **Comando `jats-pub libro`** y libro de ejemplo completo en
  `samples/libro_demo/`.

### Errores corregidos

- **Los metadatos del PDF/A se rompían con algunos caracteres.** Una barra
  invertida salía como `\textbackslash\{\}`: el escape se aplicaba dos veces.
  `~` y `^` no se escapaban, y un título escrito en dos renglones podía
  cortar el `\Title` de pdfx. Es el mismo tipo de fallo que gbpublisher
  0.0.485 corrigió en sus metadatos del PDF/A («libroen»).
- **La GUI perdía los cambios sin avisar.** Cerrar la ventana o cargar otro
  YAML descartaba los metadatos editados. Ahora pregunta si guardar,
  descartar o cancelar, y también avisa si hay un proceso en curso. gbpublisher
  0.0.488 agregó el mismo aviso.
- **La clave de cita de un apellido compuesto se cortaba.** «Fals Borda,
  Orlando» daba `Fals1979`; ahora da `FalsBorda1979`. Las tildes se reducen a
  ASCII en la clave («Peña» da `Pena`).
- **Las licencias salían sin tildes** («Atribucion», «Dedicacion»).

## 0.2.0 — 17 de diciembre de 2026

Puesta al día frente a gbpublisher (versiones 0.0.312 a 0.0.485) y frente a lo
que piden hoy SciELO, Crossref, DOAJ y JATS4R. Se tomaron sus ideas
pertinentes para revistas (auditor JATS, financiamiento estructurado,
identificadores verificados, catálogo de licencias). Se dejó fuera lo que es
de libros (Thoth, Thema/BISAC, DocBook) o de gestión de proyecto (plazos,
trabajo compartido por GitHub).

### Errores corregidos

- **Las fechas de recepción y aceptación nunca llegaban al JATS.** Quarto
  escribe un `<history/>` vacío; el enriquecimiento veía que el elemento ya
  existía y no agregaba nada. Ahora lo completa (y lo quita si no hay fechas).
- **Las referencias no citadas en el texto desaparecían del JATS.** Quarto
  solo incluye las citadas; el `<back>` del artículo de muestra salía vacío. Ahora
  se arma la lista completa desde los metadatos, con `<element-citation>`
  estructurado, y se conservan los `id` que usan las citas del cuerpo.
- **Faltaban `pub-date`, volumen, número y páginas en el JATS**: SciELO no
  acepta un artículo sin `pub-date`.
- **Las palabras clave en inglés no salían en el JATS.**
- **Google Scholar asociaba mal las afiliaciones**: todas iban después de
  todos los autores, y Scholar asigna cada afiliación al autor que la precede.
- **En Crossref, si el primer contribuyente era un editor, ningún autor
  quedaba como `first`.** Editores y traductores ahora se depositan con su
  rol (antes se omitían).
- **Dos referencias del mismo autor y año producían la misma clave BibTeX**
  y pandoc descartaba una (ahora `Ryff1989a`, `Ryff1989b`).
- El ORCID del segundo autor de la muestra tenía mal el dígito verificador.

### Nuevo

- **Auditor JATS** (`jats-pub auditar`, formato `auditoria`, pestaña de la
  GUI): ocho capas de comprobación sobre cualquier XML JATS, con informe HTML
  para la revista y JSON reproducible (huella SHA-256 y versiones). Los
  mensajes viven en un catálogo aparte del motor, como en gbpublisher, para
  poder corregir la redacción sin tocar las reglas.
- **Identificadores verificados** (`identificadores.py`): ORCID (ISO 7064
  11,2), ISSN (módulo 11) y ROR (base32 de Crockford + ISO 7064 97-10) con
  dígito verificador; DOI y Funder ID normalizados. Se aplican en los modelos,
  de modo que un error de tipeo se frena al cargar el YAML o al aceptar el
  diálogo de la GUI.
- **Metadatos nuevos**: ROR de la afiliación, autor de correspondencia, roles
  CRediT, financiamiento (Funder ID o ROR + número de proyecto), título en
  inglés, conflicto de intereses, abreviatura de la revista, tipo de
  referencia, ISSN y editorial de la fuente citada, tres tipos de artículo más.
- **Crossref**: resúmenes `jats:abstract`, ROR en afiliaciones, `fundref`,
  licencia `AccessIndicators`, fecha de aceptación, `citation_list` (activa
  Cited-by) y envío real (`jats-pub enviar-crossref`, por defecto al servidor
  de prueba).
- **DOAJ**: envío real (`jats-pub enviar-doaj`).
- **Credenciales** en `~/.jats-pub/credenciales.json`, nunca en el proyecto.
- **Catálogo de licencias SPDX** con URL (antes solo tres licencias tenían
  enlace).
- **HTML**: `citation_author_orcid`, `citation_reference`, `citation_language`,
  `DC.rights`; JSON-LD con ORCID, ROR, licencia, financiadores y citas.
- **SciELO**: `pub-date` como regla crítica; título traducido, autor de
  correspondencia y lista de referencias como recomendaciones. **Redalyc**:
  título en inglés.

### Por dentro

- `enriquecer.py` inserta cada elemento según el modelo de contenido de JATS
  1.2 (`_insertar_en_orden`) en lugar de parches caso por caso, y solo
  reindenta `front` y `back`: los espacios entre etiquetas dentro de un
  párrafo son texto y no se tocan.
- El enriquecimiento se prueba sobre una salida real de Quarto
  (`tests/fixtures/quarto_jats_demo.xml`) validada contra el XSD oficial, así
  que esas pruebas corren sin Quarto instalado.
- La CLI fuerza UTF-8 en la salida: con la salida redirigida, Windows usa
  cp1252 y las tildes del informe salían rotas.

## 0.1.0 — 23 de agosto de 2026

Primera versión: docx + YAML → JATS validado, PDF, PDF/A, HTML, EPUB, depósitos
Crossref y DOAJ, chequeos SciELO y Redalyc, calidad editorial, lote por número,
GUI PySide6 y .exe.
