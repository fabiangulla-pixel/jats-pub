"""Resultado de una auditoria: hallazgos con codigo + datos, y el informe que
los agrupa con lo necesario para que un tercero lo reproduzca (huella del
archivo, versiones de las herramientas, norma contra la que se verifico).
"""

from dataclasses import asdict, dataclass, field

from jats_pub.auditor.catalogo import CATALOGO, ORDEN_IMPACTO, Impacto, Mensaje

MAX_DETALLES = 12


@dataclass
class Hallazgo:
    codigo: str
    detalles: list[str] = field(default_factory=list)
    ocurrencias: int = 1

    @property
    def mensaje(self) -> Mensaje:
        return CATALOGO[self.codigo]

    @property
    def impacto(self) -> Impacto:
        return self.mensaje.impacto


@dataclass
class InformeAuditoria:
    archivo: str
    sha256: str
    bytes: int
    fecha: str
    version_jats_pub: str
    version_lxml: str
    norma_declarada: str | None
    norma_verificada: str | None
    hallazgos: list[Hallazgo] = field(default_factory=list)

    def agregar(self, codigo: str, detalles: list[str] | None = None, ocurrencias: int = 0) -> None:
        detalles = detalles or []
        self.hallazgos.append(
            Hallazgo(
                codigo=codigo,
                detalles=detalles[:MAX_DETALLES],
                ocurrencias=ocurrencias or max(len(detalles), 1),
            )
        )

    def ordenar(self) -> None:
        self.hallazgos.sort(key=lambda h: (ORDEN_IMPACTO.index(h.impacto), h.codigo))

    @property
    def bloqueantes(self) -> list[Hallazgo]:
        return [h for h in self.hallazgos if h.impacto == Impacto.BLOQUEANTE]

    @property
    def apto(self) -> bool:
        """Sin hallazgos bloqueantes: se puede depositar (con mejoras pendientes)."""
        return not self.bloqueantes

    def conteo_por_impacto(self) -> dict[str, int]:
        return {imp.value: sum(1 for h in self.hallazgos if h.impacto == imp) for imp in Impacto}

    def como_dict(self) -> dict:
        datos = asdict(self)
        for hallazgo, original in zip(datos["hallazgos"], self.hallazgos, strict=True):
            hallazgo["impacto"] = original.impacto.value
            hallazgo["capa"] = original.mensaje.capa
        datos["apto"] = self.apto
        return datos
