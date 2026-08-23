"""Chequeos deterministas de calidad editorial sobre el cuerpo del articulo:
balance de comillas y repeticion de palabras en una ventana corta de
caracteres. Son reglas clasicas de correccion de estilo (las mismas que un
corrector humano aplica a mano); se detectan aqui por regla, no por juicio de
un LLM -- ver feedback_deteccion_determinista_antes_que_llm en la memoria del
proyecto: primero deteccion determinista, un LLM (si se usa) solo para juzgar
casos ambiguos despues.
"""

import re
from dataclasses import dataclass

_COMILLAS_SIMETRICAS = ('"', "'")
_PARES_COMILLAS_ASIMETRICAS = {
    "«": "»",
    "“": "”",  # comillas tipograficas dobles “ ”
    "‘": "’",  # comillas tipograficas simples ' '
}

_STOPWORDS_ES = {
    "el",
    "la",
    "los",
    "las",
    "un",
    "una",
    "unos",
    "unas",
    "de",
    "del",
    "al",
    "a",
    "en",
    "y",
    "o",
    "u",
    "que",
    "se",
    "su",
    "sus",
    "por",
    "con",
    "para",
    "no",
    "es",
    "son",
    "como",
    "mas",
    "pero",
    "lo",
    "le",
    "les",
    "este",
    "esta",
    "estos",
    "estas",
    "ese",
    "esa",
    "esos",
    "esas",
    "sobre",
    "entre",
    "desde",
    "hasta",
    "cuando",
    "donde",
    "tambien",
    "cada",
    "otro",
    "otra",
}


@dataclass(frozen=True)
class ProblemaComillas:
    tipo: str
    detalle: str


@dataclass(frozen=True)
class RepeticionCercana:
    palabra: str
    posicion_primera: int
    posicion_segunda: int
    distancia: int


def chequear_balance_comillas(texto: str) -> list[ProblemaComillas]:
    """Cuenta pares de apertura/cierre de cada tipo de comilla usado en el texto.

    Las comillas rectas y simples son el mismo caracter para abrir y cerrar,
    asi que solo se puede chequear que su cantidad total sea par. Las
    comillas angulares y tipograficas usan caracteres distintos para abrir y
    cerrar, asi que se compara directamente apertura == cierre.
    """
    problemas: list[ProblemaComillas] = []

    for simbolo in _COMILLAS_SIMETRICAS:
        cantidad = texto.count(simbolo)
        if cantidad % 2 != 0:
            problemas.append(
                ProblemaComillas(
                    tipo=simbolo,
                    detalle=(
                        f"{cantidad} aparicion(es) de {simbolo!r}: numero impar, "
                        "falta cerrar o sobra una"
                    ),
                )
            )

    for abre, cierra in _PARES_COMILLAS_ASIMETRICAS.items():
        aperturas = texto.count(abre)
        cierres = texto.count(cierra)
        if aperturas != cierres:
            problemas.append(
                ProblemaComillas(
                    tipo=f"{abre}{cierra}",
                    detalle=f"{aperturas} apertura(s) {abre!r} vs {cierres} cierre(s) {cierra!r}",
                )
            )

    return problemas


_PATRON_PALABRA = re.compile(r"[a-zA-ZáéíóúñÁÉÍÓÚÑüÜ]{4,}")


def chequear_repeticiones_cercanas(
    texto: str, ventana: int = 80, longitud_minima: int = 4
) -> list[RepeticionCercana]:
    """Detecta la misma palabra repetida a menos de `ventana` caracteres de
    distancia (regla clasica de estilo: evitar repetir una palabra dentro de
    la misma frase/parrafo corto). Ignora stopwords y palabras cortas, que se
    repiten legitimamente por gramatica.
    """
    ultima_posicion: dict[str, int] = {}
    encontradas: list[RepeticionCercana] = []

    for match in _PATRON_PALABRA.finditer(texto):
        palabra = match.group(0).lower()
        if len(palabra) < longitud_minima or palabra in _STOPWORDS_ES:
            continue
        posicion = match.start()
        anterior = ultima_posicion.get(palabra)
        if anterior is not None and posicion - anterior <= ventana:
            encontradas.append(
                RepeticionCercana(
                    palabra=palabra,
                    posicion_primera=anterior,
                    posicion_segunda=posicion,
                    distancia=posicion - anterior,
                )
            )
        ultima_posicion[palabra] = posicion

    return encontradas
