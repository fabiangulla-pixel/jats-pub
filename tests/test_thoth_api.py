"""Envío a Thoth por la API, contra un Thoth falso que responde como el real
(respuestas copiadas de api.thoth.pub en diciembre de 2026)."""

import re
from pathlib import Path

import pytest

from jats_pub.identificadores import IdentificadorInvalido, isbn_con_guiones
from jats_pub.libros.cargar import cargar_libro
from jats_pub.libros.thoth import generar_thoth, revisar_thoth
from jats_pub.libros.thoth_api import ClienteThoth, ErrorThoth, ObraYaExiste, enviar_a_thoth

MUESTRA = Path(__file__).resolve().parent.parent / "samples" / "libro_demo" / "libro.yaml"
SELLO = "11111111-2222-4333-8444-555555555555"
UCC = "6044606b-3f3e-4137-b190-82e2a05afa69"


class ThothFalso:
    def __init__(self, obras_existentes=(), personas=(), fallar_en=None, token_valido="ok"):
        self.obras = set(obras_existentes)
        self.personas = dict(personas)  # orcid -> id
        self.fallar_en = fallar_en
        self.token_valido = token_valido
        self.mutaciones: list[tuple[str, dict]] = []

    def __call__(self, consulta: str, variables: dict, token: str | None) -> dict:
        if consulta.startswith("mutation"):
            if token != self.token_valido:
                return {"data": None, "errors": [{"message": "Invalid credentials."}]}
            mutacion = re.search(r"\{ (\w+)\(", consulta).group(1)
            if mutacion == self.fallar_en:
                return {"data": None, "errors": [{"message": "Database error"}]}
            if mutacion.startswith("init"):
                self.mutaciones.append((mutacion, variables["data"]))
                subida = f"subida-{len(self.mutaciones)}"
                return {
                    "data": {
                        mutacion: {
                            "fileUploadId": subida,
                            "uploadUrl": f"https://s3.example/{subida}",
                            "uploadHeaders": [{"name": "Content-Type", "value": "x"}],
                        }
                    }
                }
            if mutacion == "completeFileUpload":
                self.mutaciones.append((mutacion, variables["data"]))
                subida = variables["data"]["fileUploadId"]
                return {"data": {mutacion: {"cdnUrl": f"https://cdn.thoth.pub/{subida}"}}}
            campo = re.search(r"\{ (\w+Id) \}", consulta).group(1)
            self.mutaciones.append((mutacion, variables["data"]))
            return {"data": {mutacion: {campo: f"id-{len(self.mutaciones)}"}}}
        if "workByDoi" in consulta:
            if variables["doi"] in self.obras:
                return {"data": {"workByDoi": {"workId": "obra-existente"}}}
            return {"data": None, "errors": [{"message": "No record was found for the given ID."}]}
        if "contributors" in consulta:
            return {
                "data": {
                    "contributors": [
                        {"contributorId": i, "orcid": o}
                        for o, i in self.personas.items()
                        if variables["f"] in o
                    ]
                }
            }
        if "institutions" in consulta:
            ucc = {
                "institutionId": UCC,
                "institutionName": "Catholic University of Colombia",
                "ror": "https://ror.org/01scwqh06",
                "institutionDoi": None,
            }
            return {"data": {"institutions": [ucc] if variables["f"] == "01scwqh06" else []}}
        raise AssertionError(consulta)

    def de_tipo(self, mutacion: str) -> list[dict]:
        return [datos for nombre, datos in self.mutaciones if nombre == mutacion]


@pytest.fixture(scope="module")
def datos():
    return generar_thoth(cargar_libro(MUESTRA), MUESTRA.parent)


# -- ISBN con guiones -----------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("9789585123014", "978-958-5123-01-4"),  # Colombia, editorial de 4 dígitos
        ("9780306406157", "978-0-306-40615-7"),
        ("9783161484100", "978-3-16-148410-0"),
        ("0-306-40615-2", "978-0-306-40615-7"),  # ISBN-10
        ("979-10-90636-07-1", "979-10-90636-07-1"),
    ],
)
def test_isbn_con_guiones_segun_los_rangos_oficiales(entrada: str, esperado: str) -> None:
    assert isbn_con_guiones(entrada) == esperado


def test_isbn_en_un_tramo_sin_asignar() -> None:
    with pytest.raises(IdentificadorInvalido):
        isbn_con_guiones("9799999999995")


# -- Forma del JSON (esquema de Thoth de diciembre de 2026) ---------------------


def test_titulos_y_resumenes_van_aparte_y_el_isbn_con_guiones(datos) -> None:
    assert "title" not in datos["work"] and "longAbstract" not in datos["work"]
    assert datos["titles"][0]["localeCode"] == "ES" and datos["titles"][0]["canonical"]
    assert {(r["localeCode"], r["abstractType"]) for r in datos["abstracts"]} >= {
        ("ES", "LONG"),
        ("EN", "LONG"),
    }
    assert [(p["publicationType"], p.get("isbn")) for p in datos["publications"]] == [
        ("PAPERBACK", "978-958-5123-01-4"),
        ("PDF", None),  # comparte el ISBN del impreso: Thoth no lo admite dos veces
        ("EPUB", "978-958-5123-02-1"),
    ]
    autora = datos["contributions"][0]
    assert autora["contributor"]["orcid"] == "https://orcid.org/0000-0002-1825-0097"
    assert "orcid" not in autora
    assert datos["fundings"][0]["institution"]["institutionDoi"] == (
        "https://doi.org/10.13039/100022965"
    )


def test_capitulo_traducido_lleva_su_titulo_original(datos) -> None:
    traducido = datos["relations"][-1]["relatedWork"]
    assert [(t["localeCode"], t["canonical"]) for t in traducido["titles"]] == [
        ("ES", True),
        ("EN", False),
    ]


def test_revisar_avisa_el_pdf_sin_isbn_propio() -> None:
    revision = revisar_thoth(cargar_libro(MUESTRA))
    assert any("comparte el ISBN" in a for a in revision.avisos)


# -- Envío ----------------------------------------------------------------------


def test_envio_completo(datos) -> None:
    thoth = ThothFalso(personas={"https://orcid.org/0000-0001-9873-2725": "andres"})
    informe = enviar_a_thoth(datos, ClienteThoth("ok", thoth), SELLO)

    obras = thoth.de_tipo("createWork")
    assert obras[0]["workType"] == "MONOGRAPH" and obras[0]["imprintId"] == SELLO
    assert len(obras) == 1 + len(datos["relations"])
    assert informe.work_id == "id-1"
    assert informe.url_obra == "https://thoth.pub/books/id-1"
    # El sello y las relaciones apuntan a los ids que devolvió Thoth.
    relaciones = thoth.de_tipo("createWorkRelation")
    assert {r["relatorWorkId"] for r in relaciones} == {"id-1"}
    assert [r["relatedWorkId"] for r in relaciones] == informe.capitulos
    # Personas: el prologuista se reutiliza por ORCID; nadie se crea dos veces.
    creadas = [c["fullName"] for c in thoth.de_tipo("createContributor")]
    assert "Andrés Molina Rueda" not in creadas
    assert len(creadas) == len(set(creadas))
    assert any(c["contributorId"] == "andres" for c in thoth.de_tipo("createContribution"))
    # Instituciones: la UCC ya está en Thoth (por ROR); el financiador se crea una vez.
    assert all(a["institutionId"] == UCC for a in thoth.de_tipo("createAffiliation"))
    assert [i["institutionName"] for i in thoth.de_tipo("createInstitution")] == [
        "Ministerio de Ciencia, Tecnología e Innovación"
    ]
    assert any("no tiene ORCID" in a for a in informe.avisos)


def test_simular_no_escribe_nada(datos) -> None:
    thoth = ThothFalso()
    informe = enviar_a_thoth(datos, ClienteThoth(None, thoth), SELLO, simular=True)
    assert thoth.mutaciones == []
    assert informe.simulado and len(informe.pasos) > 50


def test_no_duplica_una_obra_que_ya_existe(datos) -> None:
    thoth = ThothFalso(obras_existentes={datos["work"]["doi"]})
    with pytest.raises(ObraYaExiste, match="obra-existente"):
        enviar_a_thoth(datos, ClienteThoth("ok", thoth), SELLO)
    assert thoth.mutaciones == []


def test_capitulo_ya_existente_se_salta(datos) -> None:
    doi_capitulo = datos["relations"][-1]["relatedWork"]["work"]["doi"]
    thoth = ThothFalso(obras_existentes={doi_capitulo})
    informe = enviar_a_thoth(datos, ClienteThoth("ok", thoth), SELLO)
    assert len(informe.capitulos) == len(datos["relations"]) - 1
    assert any("ya estaba en Thoth" in a for a in informe.avisos)


def test_token_invalido_explica_que_hacer(datos) -> None:
    with pytest.raises(ErrorThoth, match="jats-pub credenciales thoth"):
        enviar_a_thoth(datos, ClienteThoth("vencido", ThothFalso()), SELLO)


def test_falla_a_mitad_dice_que_quedo_creado(datos) -> None:
    thoth = ThothFalso(fallar_en="createSubject")
    with pytest.raises(ErrorThoth, match=r"Quedó creada la obra id-1"):
        enviar_a_thoth(datos, ClienteThoth("ok", thoth), SELLO)


def test_rechaza_sello_que_no_es_uuid_y_json_viejo(datos) -> None:
    with pytest.raises(ErrorThoth, match="UUID"):
        enviar_a_thoth(datos, ClienteThoth("ok", ThothFalso()), "Editorial UCC")
    with pytest.raises(ErrorThoth, match="versión 2"):
        enviar_a_thoth({**datos, "version": 1}, ClienteThoth("ok", ThothFalso()), SELLO)


# -- Subida de archivos ---------------------------------------------------------


class S3Falso:
    def __init__(self, codigo: int = 200) -> None:
        self.codigo = codigo
        self.subidas: list[tuple[str, bytes, dict]] = []

    def __call__(self, url: str, contenido: bytes, cabeceras: dict) -> int:
        self.subidas.append((url, contenido, cabeceras))
        return self.codigo


@pytest.fixture
def archivos(tmp_path: Path) -> dict[str, Path]:
    pdf = tmp_path / "libro.pdf"
    pdf.write_bytes(b"%PDF-1.7 contenido")
    epub = tmp_path / "libro.epub"
    epub.write_bytes(b"PK epub")
    tapa = tmp_path / "tapa.jpg"
    tapa.write_bytes(b"\xff\xd8\xff\xe0 jpeg")
    return {"PDF": pdf, "EPUB": epub, "tapa": tapa}


def test_sube_pdf_epub_y_tapa_en_tres_pasos(datos, archivos) -> None:
    import hashlib

    thoth, s3 = ThothFalso(), S3Falso()
    informe = enviar_a_thoth(datos, ClienteThoth("ok", thoth, s3), SELLO, archivos=archivos)

    inicios = {n: d for n, d in thoth.mutaciones if n.startswith("init")}
    pdf = next(d for n, d in thoth.mutaciones if n == "initPublicationFileUpload")
    assert pdf["publicationId"] == informe.publicaciones["PDF"]
    assert pdf["declaredMimeType"] == "application/pdf"
    assert pdf["declaredSha256"] == hashlib.sha256(archivos["PDF"].read_bytes()).hexdigest()
    assert inicios["initFrontcoverFileUpload"]["workId"] == informe.work_id
    assert inicios["initFrontcoverFileUpload"]["declaredMimeType"] == "image/jpeg"
    # El PUT lleva el contenido y las cabeceras que exigió Thoth, y luego se completa.
    assert [c for _, c, _ in s3.subidas] == [p.read_bytes() for p in archivos.values()]
    assert all(h == {"Content-Type": "x"} for _, _, h in s3.subidas)
    assert len([n for n, _ in thoth.mutaciones if n == "completeFileUpload"]) == 3
    assert set(informe.archivos) == {"PDF", "EPUB", "tapa"}
    assert informe.archivos["tapa"].startswith("https://cdn.thoth.pub/")


def test_simular_lista_la_subida_sin_subir(datos, archivos) -> None:
    thoth, s3 = ThothFalso(), S3Falso()
    informe = enviar_a_thoth(
        datos, ClienteThoth(None, thoth, s3), SELLO, simular=True, archivos=archivos
    )
    assert s3.subidas == [] and thoth.mutaciones == []
    assert any(p.startswith("subir tapa: tapa.jpg") for p in informe.pasos)


def test_tapa_que_no_es_jpeg_frena_antes_de_crear_nada(datos, archivos, tmp_path) -> None:
    falsa = tmp_path / "tapa.jpg"
    falsa.write_bytes(b"\x89PNG no es jpeg")
    thoth = ThothFalso()
    with pytest.raises(ErrorThoth, match="JPEG"):
        enviar_a_thoth(datos, ClienteThoth("ok", thoth), SELLO, archivos={"tapa": falsa})
    assert thoth.mutaciones == []


def test_archivo_que_no_existe_frena_antes_de_crear_nada(datos, tmp_path) -> None:
    thoth = ThothFalso()
    with pytest.raises(ErrorThoth, match="No existe"):
        enviar_a_thoth(
            datos, ClienteThoth("ok", thoth), SELLO, archivos={"PDF": tmp_path / "no.pdf"}
        )
    assert thoth.mutaciones == []


def test_si_s3_rechaza_la_obra_queda_y_se_avisa(datos, archivos) -> None:
    thoth = ThothFalso()
    informe = enviar_a_thoth(
        datos, ClienteThoth("ok", thoth, S3Falso(codigo=403)), SELLO, archivos=archivos
    )
    assert informe.work_id and informe.archivos == {}
    assert sum("No se pudo subir" in a and "HTTP 403" in a for a in informe.avisos) == 3
