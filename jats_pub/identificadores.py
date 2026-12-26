"""Normalizacion y verificacion de identificadores persistentes: ISSN, ORCID,
ROR, DOI y Funder ID de Crossref.

Comprobar solo el FORMATO no alcanza: un ORCID con un digito cambiado tiene
forma perfecta y apunta a otra persona (o a nadie). ISSN, ORCID y ROR traen
digito verificador, asi que un error de tipeo se detecta en local, sin red y
antes de depositar. gbpublisher frena estos errores antes de enviar a Thoth;
aqui se frenan al cargar los metadatos, que es antes todavia.

Cada `normalizar_*` acepta las formas en que la gente pega el identificador
(URL completa, minusculas, espacios) y devuelve la forma canonica que usa el
resto del programa, o lanza `IdentificadorInvalido` con un mensaje que dice
que esta mal.
"""

import re
from functools import cache
from pathlib import Path

_ALFABETO_CROCKFORD = "0123456789abcdefghjkmnpqrstvwxyz"

_ORCID_RE = re.compile(r"^(\d{4})-?(\d{4})-?(\d{4})-?(\d{3}[\dX])$")
_ISSN_RE = re.compile(r"^(\d{4})-?(\d{3}[\dX])$")
_ROR_RE = re.compile(r"^0[0-9a-hjkmnp-tv-z]{6}\d{2}$")
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_PREFIJO_FUNDER = "10.13039/"


class IdentificadorInvalido(ValueError):
    """El identificador no tiene la forma esperada o falla su digito verificador."""


def _quitar_prefijos(valor: str, prefijos: tuple[str, ...]) -> str:
    limpio = valor.strip()
    for prefijo in prefijos:
        if limpio.lower().startswith(prefijo):
            return limpio[len(prefijo) :]
    return limpio


# -- ORCID: ISO 7064 MOD 11-2 ------------------------------------------------


def digito_orcid(base15: str) -> str:
    """Digito verificador de ORCID para los 15 primeros digitos."""
    total = 0
    for caracter in base15:
        total = (total + int(caracter)) * 2
    resultado = (12 - total % 11) % 11
    return "X" if resultado == 10 else str(resultado)


def normalizar_orcid(valor: str) -> str:
    """'https://orcid.org/0000-0002-1825-0097' -> '0000-0002-1825-0097'."""
    crudo = _quitar_prefijos(valor, ("https://orcid.org/", "http://orcid.org/", "orcid.org/"))
    coincidencia = _ORCID_RE.match(crudo.upper())
    if not coincidencia:
        raise IdentificadorInvalido(
            f"ORCID invalido: {valor!r} (formato esperado 0000-0000-0000-0000)"
        )
    canonico = "-".join(coincidencia.groups())
    digitos = canonico.replace("-", "")
    if digito_orcid(digitos[:15]) != digitos[15]:
        raise IdentificadorInvalido(
            f"ORCID invalido: {valor!r} (el digito verificador no coincide: "
            "hay un numero mal copiado)"
        )
    return canonico


# -- ISSN: modulo 11 -----------------------------------------------------------


def digito_issn(base7: str) -> str:
    """Digito verificador de ISSN para los 7 primeros digitos."""
    suma = sum(int(d) * peso for d, peso in zip(base7, range(8, 1, -1), strict=True))
    resto = (11 - suma % 11) % 11
    return "X" if resto == 10 else str(resto)


def normalizar_issn(valor: str) -> str:
    """'01239155' -> '0123-9155'."""
    crudo = valor.strip().upper()
    coincidencia = _ISSN_RE.match(crudo)
    if not coincidencia:
        raise IdentificadorInvalido(f"ISSN invalido: {valor!r} (formato esperado 0000-0000)")
    canonico = "-".join(coincidencia.groups())
    digitos = canonico.replace("-", "")
    if digito_issn(digitos[:7]) != digitos[7]:
        raise IdentificadorInvalido(
            f"ISSN invalido: {valor!r} (el digito verificador no coincide: "
            "hay un numero mal copiado)"
        )
    return canonico


# -- ROR: base32 de Crockford + checksum ISO 7064 MOD 97-10 --------------------


def digito_ror(cuerpo6: str) -> str:
    """Checksum de dos cifras de un ROR para sus 6 caracteres codificados."""
    numero = 0
    for caracter in cuerpo6:
        numero = numero * 32 + _ALFABETO_CROCKFORD.index(caracter)
    return str(98 - (numero * 100) % 97).zfill(2)


def normalizar_ror(valor: str) -> str:
    """'https://ror.org/052gg0110' o '052GG0110' -> '052gg0110'."""
    crudo = _quitar_prefijos(valor, ("https://ror.org/", "http://ror.org/", "ror.org/"))
    crudo = crudo.lower().strip("/")
    if not _ROR_RE.match(crudo):
        raise IdentificadorInvalido(
            f"ROR invalido: {valor!r} (9 caracteres, empieza con 0; ej. 052gg0110)"
        )
    if digito_ror(crudo[1:7]) != crudo[7:]:
        raise IdentificadorInvalido(
            f"ROR invalido: {valor!r} (las dos ultimas cifras de control no coinciden)"
        )
    return crudo


def url_ror(ror: str) -> str:
    return f"https://ror.org/{ror}"


# -- DOI ------------------------------------------------------------------------


def normalizar_doi(valor: str) -> str:
    """'https://doi.org/10.1/ABC' o 'doi:10.1/ABC' -> '10.1/ABC'.

    El DOI no lleva digito verificador; se comprueba la forma (prefijo 10.,
    barra, sufijo sin espacios). La caja del sufijo se respeta: los DOI no
    distinguen mayusculas, pero reescribirlas cambia lo que ve el lector.
    """
    crudo = _quitar_prefijos(
        valor,
        (
            "https://doi.org/",
            "http://doi.org/",
            "https://dx.doi.org/",
            "http://dx.doi.org/",
            "doi.org/",
            "doi:",
        ),
    ).strip()
    if not _DOI_RE.match(crudo):
        raise IdentificadorInvalido(
            f"DOI invalido: {valor!r} (forma esperada 10.XXXX/sufijo, sin espacios)"
        )
    return crudo


def url_doi(doi: str) -> str:
    return f"https://doi.org/{doi}"


# -- Funder ID de Crossref (Open Funder Registry) -------------------------------


def normalizar_funder_id(valor: str) -> str:
    """'https://doi.org/10.13039/501100000780' o '501100000780' ->
    '10.13039/501100000780'.
    """
    crudo = valor.strip()
    if crudo.isdigit():
        crudo = _PREFIJO_FUNDER + crudo
    doi = normalizar_doi(crudo)
    if not doi.startswith(_PREFIJO_FUNDER):
        raise IdentificadorInvalido(
            f"Funder ID invalido: {valor!r} (los Funder ID de Crossref empiezan con 10.13039/)"
        )
    return doi


# -- ISBN -----------------------------------------------------------------------


def digito_isbn13(base12: str) -> str:
    """Digito de control del ISBN-13 (pesos alternados 1 y 3, modulo 10)."""
    suma = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base12))
    return str((10 - suma % 10) % 10)


def digito_isbn10(base9: str) -> str:
    """Digito de control del ISBN-10 (pesos 10..2, modulo 11; 10 se escribe X)."""
    suma = sum(int(c) * (10 - i) for i, c in enumerate(base9))
    resto = (11 - suma % 11) % 11
    return "X" if resto == 10 else str(resto)


def normalizar_isbn(valor: str) -> str:
    """'978-958-5123-45-1', 'ISBN 958-5123-45-X' -> ISBN-13 sin guiones.

    Un ISBN-10 valido se convierte a ISBN-13 (prefijo 978): es la forma que
    piden Crossref, Thoth y ONIX desde 2007. Se rechaza un digito de control
    equivocado, el error de tipeo mas comun al copiar el ISBN de la agencia.
    """
    crudo = valor.strip().upper()
    for prefijo in ("ISBN-13:", "ISBN-10:", "ISBN:", "ISBN"):
        if crudo.startswith(prefijo):
            crudo = crudo[len(prefijo) :].strip()
            break
    compacto = crudo.replace("-", "").replace(" ", "")
    if len(compacto) == 13 and compacto.isdigit():
        if compacto[:3] not in ("978", "979"):
            raise IdentificadorInvalido(f"ISBN invalido: {valor!r} (empieza con 978 o 979)")
        if digito_isbn13(compacto[:12]) != compacto[12]:
            raise IdentificadorInvalido(f"ISBN invalido: {valor!r} (digito de control erroneo)")
        return compacto
    if (
        len(compacto) == 10
        and compacto[:9].isdigit()
        and (compacto[9].isdigit() or compacto[9] == "X")
    ):
        if digito_isbn10(compacto[:9]) != compacto[9]:
            raise IdentificadorInvalido(f"ISBN invalido: {valor!r} (digito de control erroneo)")
        base = "978" + compacto[:9]
        return base + digito_isbn13(base)
    raise IdentificadorInvalido(f"ISBN invalido: {valor!r} (se esperan 10 o 13 digitos)")


_RANGOS_ISBN = Path(__file__).resolve().parent / "datos" / "isbn" / "RangeMessage.xml"


@cache
def _grupos_isbn() -> dict[str, list[tuple[int, int, int]]]:
    """{prefijo sin guion (p. ej. '978958'): [(desde, hasta, largo editorial)]}"""
    from lxml import etree

    analizador = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    raiz = etree.parse(str(_RANGOS_ISBN), analizador).getroot()
    grupos = {}
    for grupo in raiz.iter("Group"):
        reglas = []
        for regla in grupo.iter("Rule"):
            desde, hasta = regla.findtext("Range").split("-")
            reglas.append((int(desde), int(hasta), int(regla.findtext("Length"))))
        grupos[grupo.findtext("Prefix").replace("-", "")] = reglas
    return grupos


def isbn_con_guiones(valor: str) -> str:
    """ISBN-13 separado por guiones según los rangos oficiales de la Agencia
    Internacional del ISBN: '9789585123014' -> '978-958-5123-01-4'.

    Los guiones no se pueden deducir del número: dependen del grupo (país o
    idioma) y del tramo asignado a la editorial. Thoth los exige.
    """
    isbn = normalizar_isbn(valor)
    grupos = _grupos_isbn()
    for largo_grupo in range(1, 6):
        prefijo = isbn[: 3 + largo_grupo]
        if prefijo not in grupos:
            continue
        resto = isbn[3 + largo_grupo : 12]
        tramo = int(resto[:7].ljust(7, "0"))
        for desde, hasta, largo in grupos[prefijo]:
            if desde <= tramo <= hasta:
                if largo == 0:
                    break
                return "-".join(
                    (isbn[:3], isbn[3 : 3 + largo_grupo], resto[:largo], resto[largo:], isbn[12])
                )
        raise IdentificadorInvalido(
            f"El ISBN {isbn} cae en un tramo sin asignar del grupo {prefijo[3:]}: "
            "revisa el número o actualiza jats_pub/datos/isbn/RangeMessage.xml"
        )
    raise IdentificadorInvalido(f"El ISBN {isbn} no pertenece a ningún grupo registrado")
