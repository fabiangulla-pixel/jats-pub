"""Envío del libro a Thoth por su API GraphQL (https://api.thoth.pub/graphql).

Recibe el JSON de `thoth.generar_thoth` y lo crea en Thoth, entidad por
entidad: la obra, sus títulos y resúmenes, idiomas, publicaciones con ISBN,
materias, referencias, financiamiento, contribuciones y cada capítulo como
obra hija.

Para no ensuciar el catálogo de Thoth:
- Si ya hay una obra con el DOI del libro, no se crea nada: actualizar una
  obra existente se hace en la web de Thoth.
- Las personas se reutilizan por ORCID y las instituciones por ROR o por su
  DOI de Funder (o por nombre exacto). Una persona sin ORCID se crea nueva:
  confundirla con un homónimo sería peor que un duplicado, que en Thoth se
  fusiona.
- `simular=True` recorre todo sin escribir nada y devuelve la lista de pasos.

Las mutaciones necesitan un token personal de Thoth, guardado con
`jats-pub credenciales thoth` (nunca en la ficha del libro).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import requests

URL_API = "https://api.thoth.pub/graphql"

Transporte = Callable[[str, dict, str | None], dict]
# (url, contenido, cabeceras) -> código HTTP
Subidor = Callable[[str, bytes, dict[str, str]], int]

# Qué se puede subir y cómo lo declara Thoth (mime, extensión).
TIPOS_ARCHIVO = {
    "PDF": ("application/pdf", "pdf"),
    "EPUB": ("application/epub+zip", "epub"),
    "tapa": ("image/jpeg", "jpg"),
}


class ErrorThoth(RuntimeError):
    """La API de Thoth respondió con un error."""


class ObraYaExiste(ErrorThoth):
    pass


@dataclass
class InformeEnvio:
    simulado: bool
    pasos: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    work_id: str | None = None
    capitulos: list[str] = field(default_factory=list)
    publicaciones: dict[str, str] = field(default_factory=dict)  # tipo -> id
    archivos: dict[str, str] = field(default_factory=dict)  # tipo -> URL pública

    @property
    def url_obra(self) -> str | None:
        return f"https://thoth.pub/books/{self.work_id}" if self.work_id else None


def _transporte_requests(consulta: str, variables: dict, token: str | None) -> dict:
    cabeceras = {"Content-Type": "application/json"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    respuesta = requests.post(
        URL_API, json={"query": consulta, "variables": variables}, headers=cabeceras, timeout=60
    )
    try:
        return respuesta.json()
    except ValueError as error:
        raise ErrorThoth(
            f"Thoth respondió HTTP {respuesta.status_code} sin JSON: {respuesta.text[:300]}"
        ) from error


def _subidor_requests(url: str, contenido: bytes, cabeceras: dict[str, str]) -> int:
    return requests.put(url, data=contenido, headers=cabeceras, timeout=600).status_code


class ClienteThoth:
    def __init__(
        self,
        token: str | None,
        transporte: Transporte | None = None,
        subidor: Subidor | None = None,
    ) -> None:
        self._token = token
        self._transporte = transporte or _transporte_requests
        self._subidor = subidor or _subidor_requests

    def subir_archivo(self, tipo: str, entidad_id: str, ruta: Path) -> str:
        """Sube un archivo en los tres pasos de Thoth (pedir URL firmada con el
        SHA-256, PUT a S3, completar). Devuelve la URL pública."""
        mime, extension = TIPOS_ARCHIVO[tipo]
        contenido = ruta.read_bytes()
        datos = {
            "declaredMimeType": mime,
            "declaredExtension": extension,
            "declaredSha256": hashlib.sha256(contenido).hexdigest(),
        }
        if tipo == "tapa":
            mutacion, datos["workId"] = "initFrontcoverFileUpload", entidad_id
            entrada = "NewFrontcoverFileUpload"
        else:
            mutacion, datos["publicationId"] = "initPublicationFileUpload", entidad_id
            entrada = "NewPublicationFileUpload"
        inicio = self.ejecutar(
            f"mutation($data: {entrada}!) {{ {mutacion}(data: $data) "
            "{ fileUploadId uploadUrl uploadHeaders { name value } } }",
            {"data": datos},
        )[mutacion]
        cabeceras = {c["name"]: c["value"] for c in inicio.get("uploadHeaders") or []}
        codigo = self._subidor(inicio["uploadUrl"], contenido, cabeceras)
        if not 200 <= codigo < 300:
            raise ErrorThoth(f"El almacenamiento de Thoth rechazó {ruta.name} (HTTP {codigo})")
        final = self.ejecutar(
            "mutation($data: CompleteFileUpload!) { completeFileUpload(data: $data) { cdnUrl } }",
            {"data": {"fileUploadId": inicio["fileUploadId"]}},
        )
        return final["completeFileUpload"]["cdnUrl"]

    def ejecutar(self, consulta: str, variables: dict | None = None) -> dict:
        respuesta = self._transporte(consulta, variables or {}, self._token)
        errores = respuesta.get("errors") or []
        if errores:
            mensajes = "; ".join(e.get("message", str(e)) for e in errores)
            if "Invalid credentials" in mensajes:
                mensajes += (
                    " — el token de Thoth no vale o venció: genera uno nuevo y guárdalo con "
                    "jats-pub credenciales thoth"
                )
            raise ErrorThoth(mensajes)
        return respuesta.get("data") or {}

    # -- Búsquedas (no necesitan token) -----------------------------------------

    def obra_por_doi(self, doi: str) -> str | None:
        try:
            datos = self.ejecutar(
                "query($doi: Doi!) { workByDoi(doi: $doi) { workId } }", {"doi": doi}
            )
        except ErrorThoth as error:
            if "No record was found" in str(error):
                return None
            raise
        return (datos.get("workByDoi") or {}).get("workId")

    def persona_por_orcid(self, orcid: str) -> str | None:
        datos = self.ejecutar(
            "query($f: String!) { contributors(filter: $f, limit: 20) { contributorId orcid } }",
            {"f": orcid.rsplit("/", 1)[-1]},
        )
        for persona in datos.get("contributors", []):
            if persona.get("orcid") == orcid:
                return persona["contributorId"]
        return None

    def institucion(self, datos: dict) -> str | None:
        """Busca por ROR, luego por DOI de Funder, luego por nombre exacto."""
        for clave, filtro in (
            ("ror", (datos.get("ror") or "").rsplit("/", 1)[-1]),
            ("institutionDoi", (datos.get("institutionDoi") or "").split("doi.org/")[-1]),
            ("institutionName", datos.get("institutionName") or ""),
        ):
            if not filtro or not datos.get(clave):
                continue
            encontradas = self.ejecutar(
                "query($f: String!) { institutions(filter: $f, limit: 20) "
                "{ institutionId institutionName ror institutionDoi } }",
                {"f": filtro},
            ).get("institutions", [])
            for institucion in encontradas:
                propio, ajeno = datos[clave], institucion.get(clave) or ""
                if clave == "institutionName":
                    propio, ajeno = propio.casefold(), ajeno.casefold()
                if propio == ajeno:
                    return institucion["institutionId"]
        return None


def _nombre_entidad(mutacion: str) -> str:
    """'createWork' -> 'Work'; 'createWorkRelation' -> 'WorkRelation'."""
    return mutacion.removeprefix("create")


def _campo_id(entidad: str) -> str:
    return entidad[0].lower() + entidad[1:] + "Id"


class _Envio:
    def __init__(self, cliente: ClienteThoth, simular: bool) -> None:
        self.cliente = cliente
        self.informe = InformeEnvio(simulado=simular)
        self._contador = 0
        self._personas: dict[str, str] = {}
        self._instituciones: dict[str, str] = {}

    def crear(self, mutacion: str, datos: dict, descripcion: str) -> str:
        entidad = _nombre_entidad(mutacion)
        datos = {k: v for k, v in datos.items() if v is not None}
        self.informe.pasos.append(f"{mutacion}: {descripcion}")
        if self.informe.simulado:
            self._contador += 1
            return f"simulado-{entidad.lower()}-{self._contador}"
        campo = _campo_id(entidad)
        respuesta = self.cliente.ejecutar(
            f"mutation($data: New{entidad}!) {{ {mutacion}(data: $data) {{ {campo} }} }}",
            {"data": datos},
        )
        return respuesta[mutacion][campo]

    def institucion(self, datos: dict) -> str:
        clave = datos.get("ror") or datos.get("institutionDoi") or datos["institutionName"]
        if clave not in self._instituciones:
            existente = self.cliente.institucion(datos)
            if existente:
                self.informe.pasos.append(f"institución existente: {datos['institutionName']}")
                self._instituciones[clave] = existente
            else:
                self._instituciones[clave] = self.crear(
                    "createInstitution", datos, datos["institutionName"]
                )
        return self._instituciones[clave]

    def persona(self, datos: dict) -> str:
        orcid = datos.get("orcid")
        clave = orcid or f"sin-orcid:{datos['fullName']}"
        if clave in self._personas:
            return self._personas[clave]
        existente = self.cliente.persona_por_orcid(orcid) if orcid else None
        if existente:
            self.informe.pasos.append(f"persona existente: {datos['fullName']} ({orcid})")
            self._personas[clave] = existente
        else:
            if not orcid:
                self.informe.avisos.append(
                    f"{datos['fullName']} no tiene ORCID: se creó como persona nueva. Si ya "
                    "estaba en Thoth, fusiónalas en la web."
                )
            self._personas[clave] = self.crear("createContributor", datos, datos["fullName"])
        return self._personas[clave]

    def obra(self, obra: dict, imprint_id: str, titulo: str) -> str:
        work_id = self.crear("createWork", {**obra["work"], "imprintId": imprint_id}, titulo)
        if self.informe.work_id is None:
            # Se anota ya: si algo falla después, el error dice qué obra quedó creada.
            self.informe.work_id = work_id
        for datos in obra.get("titles", []):
            self.crear("createTitle", {**datos, "workId": work_id}, datos["fullTitle"])
        for datos in obra.get("abstracts", []):
            self.crear(
                "createAbstract",
                {**datos, "workId": work_id},
                f"resumen {datos['abstractType']} {datos['localeCode']}",
            )
        for datos in obra.get("languages", []):
            self.crear(
                "createLanguage",
                {**datos, "workId": work_id},
                f"{datos['languageCode']} {datos['languageRelation']}",
            )
        for datos in obra.get("publications", []):
            publicacion = self.crear(
                "createPublication",
                {**datos, "workId": work_id},
                f"{datos['publicationType']} {datos.get('isbn', 'sin ISBN')}",
            )
            if work_id == self.informe.work_id:
                self.informe.publicaciones[datos["publicationType"]] = publicacion
        for datos in obra.get("subjects", []):
            self.crear(
                "createSubject",
                {**datos, "workId": work_id},
                f"{datos['subjectType']} {datos['subjectCode']}",
            )
        for datos in obra.get("references", []):
            self.crear(
                "createReference",
                {**datos, "workId": work_id},
                f"referencia {datos['referenceOrdinal']}",
            )
        for datos in obra.get("fundings", []):
            institucion = self.institucion(datos["institution"])
            resto = {k: v for k, v in datos.items() if k != "institution"}
            self.crear(
                "createFunding",
                {**resto, "workId": work_id, "institutionId": institucion},
                datos["institution"]["institutionName"],
            )
        for datos in obra.get("contributions", []):
            contributor = self.persona(datos["contributor"])
            campos = {k: v for k, v in datos.items() if k not in ("contributor", "affiliations")}
            contribucion = self.crear(
                "createContribution",
                {**campos, "workId": work_id, "contributorId": contributor},
                f"{datos['contributionType']} {datos['fullName']}",
            )
            for afiliacion in datos.get("affiliations", []):
                institucion = self.institucion(afiliacion["institution"])
                self.crear(
                    "createAffiliation",
                    {
                        "contributionId": contribucion,
                        "institutionId": institucion,
                        "affiliationOrdinal": afiliacion["affiliationOrdinal"],
                    },
                    afiliacion["institution"]["institutionName"],
                )
        return work_id


_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def revisar_archivos(archivos: dict[str, Path]) -> list[str]:
    """Errores de los archivos a subir, antes de tocar Thoth."""
    errores = []
    for tipo, ruta in archivos.items():
        if tipo not in TIPOS_ARCHIVO:
            errores.append(f"Tipo de archivo desconocido: {tipo}")
        elif not ruta.is_file():
            errores.append(f"No existe el archivo {tipo}: {ruta}")
        elif ruta.suffix.lower().lstrip(".") not in (
            ("jpg", "jpeg") if tipo == "tapa" else (TIPOS_ARCHIVO[tipo][1],)
        ):
            errores.append(f"El archivo {tipo} no tiene la extensión esperada: {ruta.name}")
        elif tipo == "tapa" and ruta.read_bytes()[:3] != b"\xff\xd8\xff":
            errores.append(f"La tapa debe ser una imagen JPEG (Thoth no acepta otra): {ruta.name}")
    return errores


def _subir(envio: _Envio, cliente: ClienteThoth, archivos: dict[str, Path], datos: dict) -> None:
    informe = envio.informe
    for tipo, ruta in archivos.items():
        if tipo == "tapa":
            destino = informe.work_id
        else:
            destino = informe.publicaciones.get(tipo)
            if destino is None:
                informe.avisos.append(
                    f"No se subió {ruta.name}: la ficha no tiene publicación {tipo}."
                )
                continue
        informe.pasos.append(f"subir {tipo}: {ruta.name} ({ruta.stat().st_size} bytes)")
        if informe.simulado:
            continue
        try:
            informe.archivos[tipo] = cliente.subir_archivo(tipo, destino, ruta)
        except ErrorThoth as error:
            informe.avisos.append(
                f"No se pudo subir {ruta.name}: {error}. La obra ya está creada: súbelo en la "
                "web de Thoth."
            )
    if archivos and not datos["work"].get("doi"):
        informe.avisos.append(
            "El libro no tiene DOI: Thoth ubica los archivos por DOI y podría rechazarlos."
        )


def enviar_a_thoth(
    datos: dict,
    cliente: ClienteThoth,
    imprint_id: str,
    simular: bool = False,
    archivos: dict[str, Path] | None = None,
) -> InformeEnvio:
    """Crea en Thoth el libro y sus capítulos descritos en `datos`.

    Si falla a mitad de camino, el error dice qué quedó creado (con su id),
    para terminarlo o borrarlo en la web de Thoth.
    """
    if datos.get("formato") != "jats-pub/thoth" or datos.get("version") != 2:
        raise ErrorThoth(
            "El JSON no es un depósito Thoth de jats-pub versión 2: vuelve a generarlo con "
            "jats-pub libro … -f thoth"
        )
    archivos = archivos or {}
    if errores := revisar_archivos(archivos):
        raise ErrorThoth("No se envía nada: " + "; ".join(errores))
    if not _UUID_RE.match(imprint_id or ""):
        raise ErrorThoth(
            f"El id del sello (imprint) no es un UUID: {imprint_id!r}. Está en la web de Thoth, "
            "en la página del sello."
        )
    doi = datos["work"].get("doi")
    if doi and (existente := cliente.obra_por_doi(doi)):
        raise ObraYaExiste(
            f"Ya hay una obra en Thoth con el DOI {doi} (id {existente}). No se creó nada: "
            "los cambios a una obra existente se hacen en la web de Thoth."
        )
    envio = _Envio(cliente, simular)
    titulo = datos["titles"][0]["fullTitle"] if datos.get("titles") else "libro"
    try:
        envio.obra(datos, imprint_id, titulo)
        for relacion in datos.get("relations", []):
            hija = relacion["relatedWork"]
            titulo_hija = hija["titles"][0]["fullTitle"] if hija.get("titles") else "capítulo"
            if hija["work"].get("doi") and cliente.obra_por_doi(hija["work"]["doi"]):
                envio.informe.avisos.append(
                    f"El capítulo «{titulo_hija}» ya estaba en Thoth (mismo DOI): no se creó."
                )
                continue
            hija_id = envio.obra(hija, imprint_id, titulo_hija)
            envio.informe.capitulos.append(hija_id)
            envio.crear(
                "createWorkRelation",
                {
                    "relatorWorkId": envio.informe.work_id,
                    "relatedWorkId": hija_id,
                    "relationType": relacion["relationType"],
                    "relationOrdinal": relacion["relationOrdinal"],
                },
                f"capítulo {relacion['relationOrdinal']}: {titulo_hija}",
            )
    except ErrorThoth as error:
        hecho = (
            f" Quedó creada la obra {envio.informe.work_id} con {len(envio.informe.pasos)} pasos "
            "hechos: termínala o bórrala en la web de Thoth."
            if envio.informe.work_id
            else " No llegó a crearse la obra."
        )
        raise ErrorThoth(f"{error}.{hecho}") from error
    _subir(envio, cliente, archivos, datos)
    return envio.informe
