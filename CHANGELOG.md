# Cambios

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
