"""Interfaz de línea de comandos."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from hardwareguard.application.review import Review, review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import MAX_INPUT_BYTES, InvalidCircuitError, parse_circuit
from hardwareguard.contracts.report import ReportOutput
from hardwareguard.domain.findings import Outcome, Severity, Verdict

EXIT_CODES = {
    Verdict.NO_FAULTS_DETECTED: 0,
    Verdict.FAULT: 1,
    Verdict.INCONCLUSIVE: 3,
}
EXIT_INVALID_INPUT = 2

_VERDICTS = {
    Verdict.NO_FAULTS_DETECTED: "SIN FALLAS DETECTADAS",
    Verdict.FAULT: "FALLA",
    Verdict.INCONCLUSIVE: "NO CONCLUYENTE",
}
_OUTCOMES = {Outcome.FAULT: "Falla", Outcome.INCONCLUSIVE: "No concluyente"}
_SEVERITIES = {Severity.CRITICAL: "crítica", Severity.HIGH: "alta"}
_RATINGS = {"absolute_maximum": "máximo absoluto", "operating": "límite de operación"}
_QUANTITIES = {"voltage_v": "tensión", "max_voltage_v": "máximo"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="hardwareguard", description="Revisa circuitos de baja tensión."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="revisa un circuito en JSON")
    check.add_argument("circuit", type=Path, help="archivo JSON del circuito")
    check.add_argument("--json", action="store_true", help="muestra el informe en JSON")
    args = parser.parse_args(argv)

    try:
        with args.circuit.open("rb") as file:
            circuit = parse_circuit(file.read(MAX_INPUT_BYTES + 1))
    except (OSError, InvalidCircuitError) as error:
        reason = error.strerror if isinstance(error, OSError) and error.strerror else str(error)
        print(f"Entrada no válida: {_printable(reason)}", file=sys.stderr)
        return EXIT_INVALID_INPUT

    review = review_circuit(circuit, load_catalog())
    if args.json:
        print(ReportOutput.from_review(review).model_dump_json(indent=2))
    else:
        print(render(review))
    return EXIT_CODES[review.assessment.verdict]


def render(review: Review) -> str:
    assessment = review.assessment
    lines = [f"Resultado: {_VERDICTS[assessment.verdict]}"]
    for finding in assessment.findings:
        outcome = _OUTCOMES[finding.outcome]
        severity = _SEVERITIES[finding.severity]
        lines += [
            "",
            f"[{finding.rule_id}] {outcome}, gravedad {severity}",
            f"  {finding.message}",
            f"  Pines: {', '.join(finding.pins)}",
            f"  Redes: {', '.join(finding.nets)}",
        ]
        if finding.values:
            values = (
                f"{_QUANTITIES[v.quantity]} de {v.pin} = {v.volts:g} V" for v in finding.values
            )
            lines.append(f"  Valores: {'; '.join(values)}")
        if finding.missing:
            lines.append(f"  Falta: {'; '.join(finding.missing)}")
    if review.citations:
        lines += ["", "Límites consultados:"]
        for c in review.citations:
            lines += [
                f"  - {c.pin}: {c.calculation} ({_RATINGS[c.rating]}). {c.condition}",
                f"    {c.document}, {c.revision}, pág. {c.page}, {c.section}. {c.url}",
            ]
    warnings = [*assessment.warnings, *review.notices]
    if warnings:
        lines += ["", "Avisos:", *(f"  - {warning}" for warning in warnings)]
    lines += [
        "",
        f"Reglas aplicadas: {', '.join(assessment.rules_applied)}",
        "Límites de esta revisión:",
        *(f"  - {limitation}" for limitation in assessment.limitations),
        "  - Es una ayuda, no una garantía de que el circuito sea seguro.",
    ]
    return "\n".join(lines)


def _printable(text: str) -> str:
    """Evita que una entrada hostil envíe secuencias de control a la terminal."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)
