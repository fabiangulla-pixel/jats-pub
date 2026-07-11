"""Genera un articulo de prueba sintetico (.docx) con estructura tipica de una
revista de psicologia (perfil similar a Acta Colombiana de Psicologia): titulo,
autoria con ORCID y afiliacion, resumen ES/EN, palabras clave, cuerpo con cita,
tabla de resultados y referencias APA.

No reemplaza un articulo real: sirve para validar el pipeline tecnico
(Word -> Markdown -> JATS -> PDF/HTML) mientras se consigue una muestra real de
alguna de las 3 revistas de la Universidad Catolica de Colombia.

Uso:  python scripts/generar_articulo_demo.py
"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

SALIDA = Path(__file__).resolve().parent.parent / "samples" / "articulo_demo_acta_psicologia.docx"


def construir_documento() -> Document:
    doc = Document()

    titulo = doc.add_heading(
        "Bienestar psicologico y uso de redes sociales en estudiantes "
        "universitarios: un estudio correlacional",
        level=1,
    )
    titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER

    autores = doc.add_paragraph()
    autores.alignment = WD_ALIGN_PARAGRAPH.CENTER
    autores.add_run(
        "Maria Fernanda Rojas Delgado (ORCID: 0000-0002-1825-0097)\n"
        "Universidad Catolica de Colombia, Bogota, Colombia\n\n"
        "Camilo Andres Suarez Pena (ORCID: 0000-0001-9873-2726)\n"
        "Universidad Catolica de Colombia, Bogota, Colombia"
    )

    doc.add_heading("Resumen", level=2)
    doc.add_paragraph(
        "Este estudio examino la relacion entre el bienestar psicologico y el "
        "tiempo de uso de redes sociales en una muestra de 214 estudiantes "
        "universitarios de Bogota, Colombia. Se aplico un diseno correlacional "
        "transversal utilizando la Escala de Bienestar Psicologico de Ryff y un "
        "cuestionario de habitos de uso de redes sociales. Los resultados "
        "muestran una correlacion negativa moderada entre el tiempo diario de "
        "uso y las dimensiones de autoaceptacion y relaciones positivas. Se "
        "discuten implicaciones para el diseno de intervenciones en bienestar "
        "universitario."
    )
    doc.add_paragraph("Palabras clave: bienestar psicologico, redes sociales, "
                       "estudiantes universitarios, Colombia, Escala de Ryff.")

    doc.add_heading("Abstract", level=2)
    doc.add_paragraph(
        "This study examined the relationship between psychological well-being "
        "and social media use time in a sample of 214 university students in "
        "Bogota, Colombia. A cross-sectional correlational design was applied "
        "using Ryff's Psychological Well-Being Scale and a social media habits "
        "questionnaire. Results show a moderate negative correlation between "
        "daily use time and the self-acceptance and positive relations "
        "dimensions. Implications for university well-being interventions are "
        "discussed."
    )
    doc.add_paragraph("Keywords: psychological well-being, social media, "
                       "university students, Colombia, Ryff Scale.")

    doc.add_heading("Introduccion", level=2)
    doc.add_paragraph(
        "El bienestar psicologico en poblacion universitaria ha sido objeto de "
        "creciente atencion en la literatura latinoamericana, particularmente "
        "en relacion con el uso intensivo de plataformas digitales."
    )
    cita = doc.add_paragraph()
    cita.paragraph_format.left_indent = Pt(36)
    cita.add_run(
        "“El bienestar no es la ausencia de malestar, sino el despliegue "
        "pleno de las potencialidades humanas en un contexto social dado.” "
        "(Ryff, 1989, p. 1071)"
    ).italic = True

    doc.add_heading("Metodo", level=2)
    doc.add_paragraph(
        "Participaron 214 estudiantes (68% mujeres, 32% hombres) de programas "
        "de pregrado de la Universidad Catolica de Colombia, con edades entre "
        "18 y 27 anios (M = 21.4, DE = 2.3)."
    )

    doc.add_heading("Resultados", level=2)
    doc.add_paragraph(
        "La Tabla 1 presenta los estadisticos descriptivos y las correlaciones "
        "entre el tiempo de uso de redes sociales y las dimensiones del "
        "bienestar psicologico evaluadas."
    )
    tabla = doc.add_table(rows=4, cols=3)
    tabla.style = "Light Grid Accent 1"
    encabezados = ["Dimension", "M (DE)", "r con tiempo de uso"]
    for i, texto in enumerate(encabezados):
        tabla.rows[0].cells[i].text = texto
    filas = [
        ("Autoaceptacion", "4.8 (0.9)", "-0.34**"),
        ("Relaciones positivas", "4.6 (1.1)", "-0.29**"),
        ("Crecimiento personal", "5.1 (0.8)", "-0.11"),
    ]
    for fila_idx, (dim, m, r) in enumerate(filas, start=1):
        tabla.rows[fila_idx].cells[0].text = dim
        tabla.rows[fila_idx].cells[1].text = m
        tabla.rows[fila_idx].cells[2].text = r
    doc.add_paragraph("Nota. ** p < .01.")

    doc.add_heading("Discusion", level=2)
    doc.add_paragraph(
        "Los hallazgos son consistentes con estudios previos en poblacion "
        "universitaria latinoamericana que reportan asociaciones negativas "
        "entre uso intensivo de redes sociales y bienestar subjetivo."
    )

    doc.add_heading("Conclusiones", level=2)
    doc.add_paragraph(
        "El uso prolongado de redes sociales se asocia con menores niveles de "
        "autoaceptacion y relaciones positivas, lo que sugiere la pertinencia "
        "de programas de bienestar universitario centrados en habitos "
        "digitales saludables."
    )

    doc.add_heading("Referencias", level=2)
    referencias = [
        "Diener, E., & Seligman, M. E. P. (2004). Beyond money: Toward an "
        "economy of well-being. Psychological Science in the Public Interest, "
        "5(1), 1-31. https://doi.org/10.1111/j.0963-7214.2004.00501001.x",
        "Kross, E., Verduyn, P., Demiralp, E., Park, J., Lee, D. S., Lin, N., "
        "Shablack, H., Jonides, J., & Ybarra, O. (2013). Facebook use "
        "predicts declines in subjective well-being in young adults. PLOS "
        "ONE, 8(8), e69841. https://doi.org/10.1371/journal.pone.0069841",
        "Ryff, C. D. (1989). Happiness is everything, or is it? Explorations "
        "on the meaning of psychological well-being. Journal of Personality "
        "and Social Psychology, 57(6), 1069-1081. "
        "https://doi.org/10.1037/0022-3514.57.6.1069",
        "Twenge, J. M. (2019). More time on technology, less happiness? "
        "Associations between digital-media use and psychological "
        "well-being. Current Directions in Psychological Science, 28(4), "
        "372-379. https://doi.org/10.1177/0963721419838244",
    ]
    for ref in referencias:
        p = doc.add_paragraph(ref)
        p.paragraph_format.left_indent = Pt(18)
        p.paragraph_format.first_line_indent = Pt(-18)

    return doc


def main() -> None:
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    documento = construir_documento()
    documento.save(SALIDA)
    print(f"[OK] Articulo de prueba generado en {SALIDA}")


if __name__ == "__main__":
    main()
