"""Salidas del informe de auditoria: texto (CLI/GUI), HTML autocontenido
(para enviar a la revista) y JSON (para archivar y regenerar).
"""

import html
import json

from jats_pub.auditor.catalogo import CAPAS, ROTULO_IMPACTO, Impacto
from jats_pub.auditor.modelo import InformeAuditoria

_ROTULO = {imp: rotulo.upper() for imp, rotulo in ROTULO_IMPACTO.items()}

_COLOR = {
    Impacto.BLOQUEANTE: "#b42318",
    Impacto.INDEXACION: "#b54708",
    Impacto.REUTILIZACION: "#175cd3",
    Impacto.ACCESIBILIDAD: "#6941c6",
    Impacto.INFORMATIVO: "#475467",
}


def lineas_informe(informe: InformeAuditoria, con_remedios: bool = True) -> list[str]:
    estado = "APTO para depósito" if informe.apto else "NO APTO (hay hallazgos bloqueantes)"
    lineas = [f"[auditoría] {informe.archivo}: {estado}"]
    if not informe.hallazgos:
        lineas.append("  sin hallazgos")
        return lineas
    for hallazgo in informe.hallazgos:
        mensaje = hallazgo.mensaje
        cuenta = f" ({hallazgo.ocurrencias})" if hallazgo.ocurrencias > 1 else ""
        lineas.append(f"  [{_ROTULO[hallazgo.impacto]}] {hallazgo.codigo} {mensaje.corto}{cuenta}")
        lineas += [f"      - {detalle}" for detalle in hallazgo.detalles[:5]]
        if len(hallazgo.detalles) > 5:
            lineas.append(f"      ... y {len(hallazgo.detalles) - 5} más (ver informe HTML)")
        if con_remedios:
            lineas.append(f"      Qué hacer: {mensaje.remedio}")
    return lineas


def informe_json(informes: list[InformeAuditoria]) -> str:
    return json.dumps({"informes": [i.como_dict() for i in informes]}, ensure_ascii=False, indent=2)


def _e(texto: object) -> str:
    return html.escape(str(texto), quote=True)


def _seccion_archivo(informe: InformeAuditoria) -> str:
    conteo = informe.conteo_por_impacto()
    chips = "".join(
        f'<span class="chip" style="border-color:{_COLOR[imp]};color:{_COLOR[imp]}">'
        f"{_e(ROTULO_IMPACTO[imp])}: {conteo[imp.value]}</span>"
        for imp in Impacto
    )
    estado = (
        '<span class="estado ok">Apto para depósito</span>'
        if informe.apto
        else '<span class="estado no">No apto: hay hallazgos bloqueantes</span>'
    )
    filas = []
    for hallazgo in informe.hallazgos:
        mensaje = hallazgo.mensaje
        detalles = "".join(f"<li>{_e(d)}</li>" for d in hallazgo.detalles)
        if hallazgo.ocurrencias > len(hallazgo.detalles) and hallazgo.detalles:
            detalles += f"<li>... {hallazgo.ocurrencias - len(hallazgo.detalles)} casos más</li>"
        filas.append(
            f'<article class="hallazgo" style="border-left-color:{_COLOR[hallazgo.impacto]}">'
            f"<header><code>{_e(hallazgo.codigo)}</code> "
            f'<span class="impacto" style="color:{_COLOR[hallazgo.impacto]}">'
            f"{_e(_ROTULO[hallazgo.impacto])}</span> "
            f'<span class="capa">{_e(CAPAS[mensaje.capa])}</span></header>'
            f"<h3>{_e(mensaje.corto)}"
            + (f" <small>({hallazgo.ocurrencias})</small>" if hallazgo.ocurrencias > 1 else "")
            + "</h3>"
            f"<p><strong>Por qué importa:</strong> {_e(mensaje.consecuencia)}</p>"
            f"<p><strong>Qué hacer:</strong> {_e(mensaje.remedio)}</p>"
            + (
                f"<details><summary>Detalle</summary><ul>{detalles}</ul></details>"
                if detalles
                else ""
            )
            + "</article>"
        )
    cuerpo = "".join(filas) or "<p>Sin hallazgos.</p>"
    return (
        f'<section class="archivo"><h2>{_e(informe.archivo)}</h2>{estado}'
        f'<div class="chips">{chips}</div>{cuerpo}'
        '<details class="anexo"><summary>Datos para reproducir esta auditoría</summary><ul>'
        f"<li>SHA-256 del archivo: <code>{_e(informe.sha256)}</code> ({informe.bytes} bytes)</li>"
        f"<li>Norma declarada: {_e(informe.norma_declarada or 'ninguna')}</li>"
        f"<li>Verificado contra: {_e(informe.norma_verificada or 'no se llegó a verificar')}</li>"
        f"<li>Herramienta: jats-pub {_e(informe.version_jats_pub)}, "
        f"lxml {_e(informe.version_lxml)}</li>"
        f"<li>Fecha: {_e(informe.fecha)}</li>"
        "</ul></details></section>"
    )


def informe_html(informes: list[InformeAuditoria], titulo: str = "Auditoría JATS") -> str:
    aptos = sum(1 for i in informes if i.apto)
    resumen = (
        f"<p class='resumen'>{len(informes)} archivo(s) auditado(s): {aptos} apto(s), "
        f"{len(informes) - aptos} con hallazgos bloqueantes.</p>"
        if len(informes) > 1
        else ""
    )
    secciones = "".join(_seccion_archivo(i) for i in informes)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(titulo)}</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;max-width:920px;margin:2rem auto;
padding:0 1rem;color:#101828;line-height:1.5;background:#fcfcfd}}
h1{{font-size:1.6rem;margin-bottom:.25rem}} h2{{font-size:1.2rem;margin:0 0 .5rem}}
.sub{{color:#475467;margin-top:0}}
.archivo{{background:#fff;border:1px solid #eaecf0;border-radius:10px;
padding:1.25rem;margin:1.5rem 0}}
.estado{{display:inline-block;font-weight:600;padding:.15rem .6rem;
border-radius:999px;font-size:.9rem}}
.ok{{background:#ecfdf3;color:#067647}} .no{{background:#fef3f2;color:#b42318}}
.chips{{margin:.75rem 0 1rem;display:flex;gap:.4rem;flex-wrap:wrap}}
.chip{{border:1px solid;border-radius:999px;padding:.05rem .55rem;font-size:.8rem}}
.hallazgo{{border-left:4px solid;padding:.5rem .9rem;margin:.8rem 0;
background:#f9fafb;border-radius:0 8px 8px 0}}
.hallazgo h3{{font-size:1rem;margin:.2rem 0}} .hallazgo p{{margin:.3rem 0;font-size:.93rem}}
.impacto{{font-weight:700;font-size:.75rem;letter-spacing:.04em}}
.capa{{color:#667085;font-size:.8rem}} code{{font-size:.85rem}}
details{{font-size:.88rem;margin-top:.3rem}} .anexo{{margin-top:1rem;color:#475467}}
@media print{{details{{display:block}} details>*{{display:block}}}}
</style></head><body>
<h1>{_e(titulo)}</h1>
<p class="sub">Informe generado por jats-pub. Las comprobaciones son locales y reproducibles:
con el mismo archivo y la misma versión se obtiene el mismo resultado.</p>
{resumen}{secciones}
</body></html>
"""
