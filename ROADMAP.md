# Hoja de ruta: jats-pub frente a gbpublisher

jats-pub es un clon de [gbpublisher](https://github.com/albertomoyano/gbpublisher) (Alberto Moyano) para Windows, y se propone superarlo. Abarca **revistas y libros**, igual que el original.

gbpublisher se distribuye con licencia BSL 1.1. Por eso jats-pub se implementa por cuenta propia: aquí no se copia código, XSLT ni filtros Lua de gbpublisher.

Última comparación: gbpublisher **v0.0.488** (23-dic-2026).

Estados: ✅ hecho · 🟡 parcial · ⬜ falta · ➖ no aplica (atado a la arquitectura de gbpublisher; se indica el equivalente).

## Revistas

| Función de gbpublisher | jats-pub | Nota |
|---|---|---|
| Canónico JATS validado | 🟡 | JATS 1.2 Archiving; gbpublisher ya usa **JATS 1.4** → subir |
| Metadatos: autores, ORCID, ROR, CRediT, financiamiento | ✅ | Con dígito de control (gbpublisher no lo valida) |
| Depósito Crossref | ✅ | Esquema 5.5.0, más nuevo que su 5.4.0, y **envío por API** (gbpublisher se sube a mano) |
| DOAJ | ✅ | JSON y envío por API |
| SciELO | 🟡 | Reglas SPS propias; falta validar con packtools |
| Redalyc / Marcalyc | 🟡 | Comprobaciones de metadatos; falta generar el **XML Marcalyc** |
| PDF, PDF/A-2b, HTML, EPUB por artículo | ✅ | Quarto + XeLaTeX; PDF/A validado con veraPDF |
| PDF, HTML y EPUB del **número completo** | ⬜ | Hoy `procesar-numero` procesa artículo por artículo |
| Auditor de JATS externos | ✅ | Más reglas y remedios que su subconjunto de JATS4R |
| Schematron JATS4R oficial | 🟡 | Reglas propias en Python; evaluar el Schematron oficial |
| Verificar DOI contra Crossref | ✅ | `verificar-refs` |
| Consulta de ORCID (buscar por nombre) | ⬜ | API pública de ORCID |
| Validar HTML (vnu) y EPUB (epubcheck) | ✅ | 0.4.0: versiones fijas con hash; avisos de la plantilla de Quarto aparte |
| PubMed Central | ⬜ | Tampoco está en gbpublisher |

## Libros (gbpublisher: «en desarrollo activo»)

| Función de gbpublisher | jats-pub | Nota |
|---|---|---|
| Modelo de libro: piezas, partes, autores y editores | ✅ | 0.3.0 |
| ISBN por formato (impreso+PDF, EPUB, PDF propio opcional) y encuadernación | ✅ | 0.3.0, con dígito de control |
| Materias Thema y BISAC | 🟡 | 0.3.0 valida la forma del código; falta el buscador sobre el catálogo de EDItEUR |
| Financiamiento del libro y de cada pieza | ✅ | 0.3.0 |
| Pieza traducida: idioma y título original | ✅ | 0.3.0; acredita al traductor en Crossref y Thoth |
| Canónico **DocBook 5** validado | ✅ | 0.3.0, DocBook 5.2 con lxml (sin Java) y enlaces comprobados |
| PDF, HTML y EPUB del libro | ✅ | 0.3.0; créditos al reverso de la portada |
| Siglas y glosario en párrafo francés con raya; «véase» | ✅ | 0.3.0 |
| Depósito Crossref de libros (por capítulo) | ✅ | 0.3.0; cada capítulo con sus propias citas |
| Depósito **Thoth** (JSON, validar, enviar, subir archivos) | 🟡 | 0.5.0 envío por la API GraphQL (esquema dic-2026); 0.6.0 sube tapa, PDF y EPUB; falta actualizar obras existentes |
| PDF/A del libro | ✅ | 0.4.0, con metadatos XMP completos |
| Índices analíticos | ✅ | 0.6.0: marcado automático y manual; PDF con páginas (makeindex), HTML/EPUB con enlaces, DocBook con `<indexterm>` |
| Estilos de cita APA, ISO 690, IEEE, Vancouver | ✅ | 0.4.0 con CSL, también Chicago; libros y revistas, en todos los formatos |
| Ficha del libro en la GUI | ✅ | 0.5.0 completa: autores, siglas, glosario y referencias con diálogos |
| ONIX 3.0 | ⬜ | gbpublisher no lo tiene; código reutilizable de TDM Seal |

## Flujo de trabajo y aplicación

| Función de gbpublisher | jats-pub | Nota |
|---|---|---|
| Conversión .docx → Markdown con limpieza | ✅ | `normalizador_word` |
| Editor integrado de Markdown/XML | ⬜ | |
| Retocar imágenes / revisar PDF | ➖ | Hay herramientas hermanas: InspectorRecursosGraficos y RevisorEditorialPDF |
| Estado de cada pieza y **plazo de producción** | ⬜ | |
| Informes (autores, bibliografía, libros, revistas) | ⬜ | |
| Abrir proyecto: recientes, nuevo, traer de GitHub | ⬜ | |
| Avisar cambios sin guardar al salir | ✅ | 0.3.0 |
| Aviso de versión nueva | ⬜ | |
| Respaldos | ➖ | Equivalente: git + Drive |
| Base MySQL, servidor por VPN, trabajo compartido | ➖ | jats-pub es monousuario con YAML; el equivalente es git |
| Asistente con IA | ⬜ | En gbpublisher es solo una maqueta; aquí puede ser real, con costo estimado antes de ejecutar |
| Control de integridad de herramientas (versiones fijas) | 🟡 | `jats-pub doctor`; falta fijar versiones |

## Próximos pasos (fase 2)

Hechos en 0.4.0: pestaña Libro, PDF/A del libro, estilos de cita CSL y
validación de HTML (vnu) y EPUB (EPUBCheck). En 0.5.0: pestaña Libro completa
y envío a Thoth por la API. En 0.6.0: subida de tapa, PDF y EPUB a Thoth e índice analítico.

1. Thoth: actualizar una obra ya creada.
2. Subir el canónico de revistas a JATS 1.4.
3. Número completo de revista en PDF, HTML y EPUB; XML Marcalyc.

## Fallos que gbpublisher corrigió y jats-pub tiene que revisar

- [x] Metadatos del PDF/A: título con salto de línea y caracteres especiales de LaTeX (0.0.485). Corregido en 0.3.0.
- [x] Al salir, avisar si hay cambios sin guardar (0.0.488). Corregido en 0.3.0.
