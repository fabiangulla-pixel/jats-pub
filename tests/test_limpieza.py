from jats_pub.normalizador_word.limpieza import Regla, limpiar_markdown


def test_colapsa_espacios_multiples() -> None:
    texto, reporte = limpiar_markdown("hola   mundo")
    assert texto == "hola mundo"
    assert reporte.ocurrencias_por_regla["espacios_multiples"] == 1


def test_quita_espacio_antes_de_puntuacion() -> None:
    texto, reporte = limpiar_markdown("hola ,mundo")
    assert texto == "hola,mundo"
    assert reporte.ocurrencias_por_regla["espacio_antes_de_puntuacion"] == 1


def test_normaliza_comillas_rectas_a_tipograficas() -> None:
    texto, reporte = limpiar_markdown('dijo "hola mundo" ayer')
    assert texto == "dijo “hola mundo” ayer"
    assert reporte.ocurrencias_por_regla["comillas_tipograficas"] == 1


def test_no_toca_saltos_de_linea() -> None:
    texto, _ = limpiar_markdown("linea uno\nlinea dos")
    assert texto == "linea uno\nlinea dos"


def test_regla_desactivada_no_se_aplica() -> None:
    regla_desactivada = Regla(
        "espacios_multiples",
        "espaciado",
        lambda t: (t.replace("  ", " "), 1),
        activa=False,
    )
    texto, reporte = limpiar_markdown("hola   mundo", reglas=(regla_desactivada,))
    assert texto == "hola   mundo"
    assert reporte.total_cambios == 0


def test_total_cambios_suma_todas_las_reglas() -> None:
    _, reporte = limpiar_markdown('hola   ,"mundo"')
    assert reporte.total_cambios == sum(reporte.ocurrencias_por_regla.values())
