"""Niveles de ayuda: cambian qué se muestra, nunca el veredicto."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from hardwareguard.domain.findings import Finding, Severity

from .review import Review


class AssistanceLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    EXPERT = "expert"


@dataclass(frozen=True, slots=True)
class Guidance:
    rule_id: str
    why: str
    how_to_fix: str


@dataclass(frozen=True, slots=True)
class Presentation:
    review: Review
    level: AssistanceLevel
    findings: tuple[Finding, ...]
    hidden_findings: int
    guidance: tuple[Guidance, ...]


_GUIDANCE = {
    "HG001": Guidance(
        "HG001",
        "Una unión directa entre dos tensiones deja pasar una corriente muy alta. Puede "
        "calentar los cables y dañar la fuente o el puerto USB.",
        "Desconecta la alimentación. Separa los pines indicados y comprueba que el positivo y "
        "la tierra no comparten fila en la protoboard.",
    ),
    "HG002": Guidance(
        "HG002",
        "Un pin que recibe más tensión de la que admite puede dañarse, aunque parezca "
        "funcionar al principio.",
        "No unas los pines directamente. Usa un conversor de nivel adecuado o un componente que "
        "trabaje a la misma tensión. Si falta un dato, búscalo en el datasheet.",
    ),
    "HG003": Guidance(
        "HG003",
        "Un LED no limita la corriente por sí solo. Sin resistencia puede quemarse y "
        "sobrecargar el pin que lo alimenta.",
        "Coloca una resistencia en serie con el LED. Calcula su valor con la tensión de "
        "alimentación, la caída de tensión del LED y la corriente que indica su datasheet.",
    ),
    "HG004": Guidance(
        "HG004",
        "Una tensión se mide respecto a una tierra. Si dos equipos no la comparten, la señal "
        "entre ellos puede fallar o dañar un pin.",
        "Une con un cable el GND de cada placa y de cada fuente, salvo que el circuito use "
        "aislamiento a propósito.",
    ),
    "HG005": Guidance(
        "HG005",
        "Al apagar una bobina, como la de un relé o un motor, aparece un pico de tensión que "
        "puede destruir el transistor que la controla.",
        "Coloca un diodo, como el 1N4007, en paralelo con la bobina y con la banda (cátodo) hacia "
        "el positivo. Si el relé ya trae uno dentro, añádelo al circuito como componente.",
    ),
}


def present(review: Review, level: AssistanceLevel) -> Presentation:
    findings = review.assessment.findings
    shown = findings
    if level is AssistanceLevel.EXPERT:
        shown = tuple(f for f in findings if f.severity is Severity.CRITICAL)
    guidance: tuple[Guidance, ...] = ()
    if level is AssistanceLevel.BEGINNER:
        rules = sorted({f.rule_id for f in shown})
        guidance = tuple(_GUIDANCE[rule] for rule in rules)
    return Presentation(review, level, shown, len(findings) - len(shown), guidance)
