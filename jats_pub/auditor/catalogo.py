"""Catalogo de mensajes del auditor JATS.

El motor (reglas.py) solo emite CODIGOS y datos del hallazgo; el texto vive
aqui. Asi la redaccion se corrige sin tocar las reglas, y un informe guardado
en JSON se puede volver a emitir con mensajes mejorados sobre los mismos
hechos (la misma idea que el catalogo del auditor de gbpublisher, con
redaccion y reglas propias).

Destinatario: el equipo editorial de la revista, no un programador. Cada
mensaje dice que se encontro, por que importa y que hacer. A diferencia del
resto del codigo, los textos van con ortografia completa: el informe se
envia a la revista.

Impacto (los valores quedan en ASCII porque se guardan en el JSON):
- bloqueante: el archivo no se puede procesar o un indexador lo rechaza.
- indexacion: entra, pero con metadatos que los indexadores no aprovechan.
- reutilizacion: afecta conversiones, cosecha y preservacion a futuro.
- accesibilidad: lectores con discapacidad pierden contenido.
- informativo: no es un defecto, pero conviene revisarlo.
"""

from dataclasses import dataclass
from enum import StrEnum


class Impacto(StrEnum):
    BLOQUEANTE = "bloqueante"
    INDEXACION = "indexacion"
    REUTILIZACION = "reutilizacion"
    ACCESIBILIDAD = "accesibilidad"
    INFORMATIVO = "informativo"


ORDEN_IMPACTO = list(Impacto)

ROTULO_IMPACTO = {
    Impacto.BLOQUEANTE: "Bloqueante",
    Impacto.INDEXACION: "Indexación",
    Impacto.REUTILIZACION: "Reutilización",
    Impacto.ACCESIBILIDAD: "Accesibilidad",
    Impacto.INFORMATIVO: "Informativo",
}


@dataclass(frozen=True)
class Mensaje:
    capa: str
    impacto: Impacto
    corto: str
    consecuencia: str
    remedio: str


CAPAS = {
    "A": "Identificación del archivo",
    "B": "Buena formación",
    "C": "Validez contra la norma JATS",
    "D": "Recursos externos",
    "E": "Identificadores persistentes",
    "F": "Coherencia interna",
    "G": "Contenido y metadatos mínimos",
    "H": "Recomendaciones JATS4R y accesibilidad",
}

B, IX, RU, AC, INF = (
    Impacto.BLOQUEANTE,
    Impacto.INDEXACION,
    Impacto.REUTILIZACION,
    Impacto.ACCESIBILIDAD,
    Impacto.INFORMATIVO,
)

CATALOGO: dict[str, Mensaje] = {
    # -- A. Identificacion -------------------------------------------------------
    "JP-IO-01": Mensaje(
        "A",
        B,
        "El archivo no se pudo leer",
        "No hay resultado posible: el archivo no llegó a analizarse.",
        "Comprobar que exista, que no esté abierto en otro programa y que haya "
        "permisos de lectura.",
    ),
    "JP-ENC-01": Mensaje(
        "A",
        B,
        "La codificación declarada no coincide con la real",
        "Los programas leen el texto con la codificación equivocada: tildes, eñes y "
        "comillas aparecen como símbolos extraños en indexadores y cosechadores.",
        "Declarar en la primera línea la codificación real (casi siempre UTF-8) y "
        "volver a exportar.",
    ),
    "JP-ENC-02": Mensaje(
        "A",
        RU,
        "No se declara la codificación de caracteres",
        "Cada programa tiene que suponerla. Mientras sea UTF-8 suele acertar, pero "
        "basta un sistema intermedio que suponga otra para que se alteren los "
        "caracteres acentuados.",
        'Agregar <?xml version="1.0" encoding="utf-8"?> como primera línea.',
    ),
    "JP-DTD-01": Mensaje(
        "A",
        RU,
        "Se declara una versión preliminar de JATS",
        "Las versiones con «d» (borrador) nunca fueron norma y pueden tener erratas "
        "que las herramientas de validación no contemplan.",
        "Exportar con una versión definitiva (1.1, 1.2 o 1.3).",
    ),
    "JP-DTD-02": Mensaje(
        "A",
        RU,
        "El archivo declara dos versiones distintas de JATS",
        "El DOCTYPE y el atributo dtd-version no coinciden: cada programa elige uno y "
        "la validación deja de ser reproducible.",
        "Unificar ambos en la misma versión.",
    ),
    "JP-DTD-03": Mensaje(
        "A",
        RU,
        "El archivo no declara contra qué norma verificarlo",
        "Sin DOCTYPE ni dtd-version no se sabe qué versión de JATS cumple; los "
        "validadores tienen que suponerla.",
        'Agregar el atributo dtd-version (por ejemplo, dtd-version="1.2") al elemento <article>.',
    ),
    # -- B. Buena formacion ---------------------------------------------------------
    "JP-WF-01": Mensaje(
        "B",
        B,
        "El archivo no es XML bien formado",
        "Ningún programa puede abrirlo: no se indexa, no se cosecha y no se convierte. "
        "El resto de la auditoría no se puede hacer.",
        "Corregir el error en la línea indicada (etiqueta sin cerrar, cierre fuera de "
        "orden o carácter no permitido) y volver a exportar.",
    ),
    # -- C. Validez -------------------------------------------------------------------
    "JP-VAL-01": Mensaje(
        "C",
        B,
        "El archivo no cumple el esquema de JATS",
        "SciELO, PubMed Central y los repositorios que validan contra JATS rechazan el "
        "paquete o lo procesan de forma incompleta.",
        "Corregir los puntos del detalle. Si se repiten en varios artículos, el "
        "problema está en el proceso de exportación, no en cada artículo.",
    ),
    "JP-VAL-02": Mensaje(
        "C",
        INF,
        "No se pudo verificar contra la versión declarada",
        "El archivo declara una versión de JATS distinta de 1.1 o 1.2; se verificó con "
        "JATS 1.2 Archiving, así que algún elemento más nuevo puede figurar como error.",
        "Tomar los errores de esquema como indicativos, no como definitivos.",
    ),
    # -- D. Recursos --------------------------------------------------------------------
    "JP-RES-01": Mensaje(
        "D",
        B,
        "Faltan imágenes referenciadas por el artículo",
        "Las figuras no se verán en el visor del indexador y el paquete puede ser "
        "rechazado por incompleto.",
        "Incluir los archivos en el paquete con el mismo nombre que figura en el XML.",
    ),
    # -- E. Identificadores ------------------------------------------------------------
    "JP-ID-01": Mensaje(
        "E",
        IX,
        "Hay ORCID con el dígito verificador equivocado",
        "El ORCID tiene la forma correcta, pero no existe o es de otra persona: la "
        "obra no llega al perfil del autor.",
        "Copiar el ORCID directamente desde orcid.org.",
    ),
    "JP-ID-02": Mensaje(
        "E",
        B,
        "El ISSN de la revista no es válido",
        "Crossref, DOAJ y SciELO identifican la revista por su ISSN: con uno inválido "
        "el depósito se rechaza o se asocia a otra revista.",
        "Verificar el ISSN en el portal del ISSN (portal.issn.org).",
    ),
    "JP-ID-03": Mensaje(
        "E",
        B,
        "El DOI del artículo está mal formado",
        "El DOI no resuelve: los enlaces y las citas al artículo no funcionan.",
        "Escribirlo como 10.XXXX/sufijo, sin «https://doi.org/» ni espacios.",
    ),
    "JP-ID-04": Mensaje(
        "E",
        IX,
        "Hay identificadores ROR inválidos",
        "La afiliación o el financiador no se pueden desambiguar: la institución no "
        "ve la producción asociada.",
        "Copiar el ROR desde ror.org (9 caracteres que empiezan con 0).",
    ),
    "JP-ID-05": Mensaje(
        "E",
        IX,
        "Hay DOI de referencias que no se pueden procesar",
        "Crossref no puede enlazar esas citas: el artículo citado no recibe la cita.",
        "Dejar en <pub-id> solo el DOI (10.XXXX/...), sin prefijos de URL ni espacios.",
    ),
    "JP-ID-06": Mensaje(
        "E",
        RU,
        "El ORCID no está escrito como URL",
        "JATS4R recomienda la forma https://orcid.org/...; algunas herramientas no "
        "reconocen el número suelto.",
        "Escribir el contrib-id como https://orcid.org/0000-0000-0000-0000.",
    ),
    # -- F. Coherencia -----------------------------------------------------------------
    "JP-COH-01": Mensaje(
        "F",
        IX,
        "La licencia del enlace no coincide con la del texto",
        "Las máquinas leen el enlace y las personas el texto: cada una entiende una "
        "licencia distinta para la misma obra.",
        "Hacer coincidir el enlace (xlink:href) de <license> con el texto de <license-p>.",
    ),
    "JP-COH-02": Mensaje(
        "F",
        IX,
        "Posible inversión entre apellido y nombre",
        "Los indexadores registran al autor con el nombre como apellido: sus citas "
        "quedan repartidas entre dos personas distintas.",
        "Revisar que <surname> tenga el apellido y <given-names> el nombre.",
    ),
    "JP-COH-03": Mensaje(
        "F",
        INF,
        "Recepción y aceptación llevan la misma fecha",
        "Suele ser un dato de relleno: falsea los indicadores de tiempo de evaluación "
        "que calculan SciELO y Redalyc.",
        "Cargar las fechas reales del proceso editorial.",
    ),
    "JP-COH-04": Mensaje(
        "F",
        IX,
        "Las fechas del proceso editorial están en un orden imposible",
        "Aceptación antes que recepción, o publicación antes que aceptación: los "
        "indexadores descartan esas fechas.",
        "Revisar las fechas de <history> y <pub-date>.",
    ),
    "JP-COH-05": Mensaje(
        "F",
        IX,
        "El idioma se indica con su nombre y no con su código",
        "xml:lang espera un código (es, en, pt); con «español» o «English» los "
        "sistemas no reconocen el idioma.",
        "Usar el código ISO 639-1 del idioma.",
    ),
    "JP-COH-06": Mensaje(
        "F",
        RU,
        "Hay marcas de conversión sin resolver en el texto",
        "Restos de Word o de Markdown (campos rotos, atributos {…}, citas [@…]) "
        "quedan a la vista del lector en todas las salidas.",
        "Buscar las marcas indicadas en el documento de origen y volver a convertir.",
    ),
    "JP-COH-07": Mensaje(
        "F",
        B,
        "Hay referencias cruzadas que apuntan a elementos inexistentes",
        "Los enlaces a figuras, tablas, notas o referencias no llevan a ningún lado, y "
        "los validadores estrictos rechazan el archivo.",
        "Corregir los atributos rid indicados para que coincidan con un id existente.",
    ),
    "JP-COH-08": Mensaje(
        "F",
        IX,
        "Hay autores sin afiliación enlazada",
        'SciELO exige que cada autor apunte a su afiliación con <xref ref-type="aff">.',
        "Enlazar cada <contrib> con su <aff>.",
    ),
    # -- G. Contenido minimo ---------------------------------------------------------
    "JP-BODY-01": Mensaje(
        "G",
        IX,
        "El archivo no contiene el texto del artículo",
        "Solo hay metadatos: los indexadores de texto completo no pueden indexarlo y "
        "el visor muestra una página vacía.",
        "Exportar el XML de texto completo, no solo el de metadatos.",
    ),
    "JP-BODY-02": Mensaje(
        "G",
        INF,
        "El cuerpo del artículo es muy breve",
        "Puede ser un texto corto (editorial, reseña) o una exportación truncada.",
        "Comparar con el PDF que el cuerpo esté completo.",
    ),
    "JP-META-01": Mensaje(
        "G",
        IX,
        "Faltan metadatos que los indexadores piden",
        "Sin estos datos el artículo entra degradado o es rechazado por algunos indexadores.",
        "Completar los datos indicados en los metadatos del artículo.",
    ),
    "JP-META-02": Mensaje(
        "G",
        IX,
        "El artículo no tiene lista de referencias",
        "Las citas que hace el artículo no se registran: los autores citados no "
        "reciben la cita y el artículo pierde visibilidad.",
        "Incluir <ref-list> con las referencias estructuradas.",
    ),
    # -- H. JATS4R / accesibilidad -----------------------------------------------------
    "JP-J4R-01": Mensaje(
        "H",
        AC,
        "Hay figuras sin descripción alternativa",
        "Las personas que usan lector de pantalla no acceden al contenido de la figura.",
        "Agregar <alt-text> a cada <fig> describiendo lo que muestra.",
    ),
    "JP-J4R-02": Mensaje(
        "H",
        AC,
        "Hay tablas compuestas como imagen",
        "Una tabla en imagen no se puede leer en voz alta, buscar ni copiar.",
        "Componer la tabla con <table> en lugar de <graphic>.",
    ),
    "JP-J4R-03": Mensaje(
        "H",
        IX,
        "Las referencias no declaran qué tipo de publicación citan",
        "Sin publication-type el indexador tiene que adivinar si la fuente es una "
        "revista, un libro o una web, y a menudo no enlaza la cita.",
        "Agregar publication-type (journal, book, thesis, webpage…) a cada cita.",
    ),
    "JP-J4R-04": Mensaje(
        "H",
        RU,
        "No se distingue el rol de las personas en las referencias",
        "Sin person-group-type no se sabe si los nombres son de autores o de editores.",
        'Agregar person-group-type="author" (o "editor") a cada <person-group>.',
    ),
    "JP-J4R-05": Mensaje(
        "H",
        IX,
        "La información de financiamiento está incompleta",
        "Sin identificador del financiador (Funder ID o ROR), el financiamiento no "
        "aparece en los informes del propio financiador.",
        "Agregar <institution-id> al financiador y <award-id> con el número de proyecto.",
    ),
    "JP-J4R-06": Mensaje(
        "H",
        IX,
        "Las afiliaciones no llevan identificador de institución",
        "La institución queda como texto libre: no se puede desambiguar ni contar su producción.",
        'Agregar <institution-id institution-id-type="ror"> a cada afiliación.',
    ),
    "JP-J4R-07": Mensaje(
        "H",
        AC,
        "Hay tablas sin título",
        "Sin <caption> ni <label> la tabla no se puede citar ni identificar con "
        "lector de pantalla.",
        "Agregar <label> y <caption> a cada <table-wrap>.",
    ),
    "JP-J4R-08": Mensaje(
        "H",
        AC,
        "La descripción alternativa repite el epígrafe",
        "Quien usa lector de pantalla escucha dos veces lo mismo y no recibe la "
        "descripción de la imagen.",
        "Escribir en <alt-text> lo que la imagen muestra, no su título.",
    ),
}
