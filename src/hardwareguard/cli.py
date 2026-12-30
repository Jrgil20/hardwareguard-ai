"""Interfaz de línea de comandos."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from hardwareguard.application.profiles import AssistanceLevel, Presentation, present
from hardwareguard.application.review import review_circuit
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

_LEVELS = {
    "principiante": AssistanceLevel.BEGINNER,
    "intermedio": AssistanceLevel.INTERMEDIATE,
    "experto": AssistanceLevel.EXPERT,
}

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
    check.add_argument(
        "--nivel",
        choices=list(_LEVELS),
        default="intermedio",
        help="nivel de ayuda del informe en texto (por defecto: intermedio)",
    )
    serve = commands.add_parser("serve", help="abre la interfaz web en este equipo")
    serve.add_argument("--port", type=int, default=8765, help="puerto local (por defecto: 8765)")
    watch = commands.add_parser(
        "watch", help="detecta cambios con la cámara; no envía imágenes ni usa modelos"
    )
    source = watch.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera", type=int, help="número de cámara, normalmente 0")
    source.add_argument("--video", type=Path, help="archivo de video")
    source.add_argument("--images", type=Path, help="carpeta con imágenes PNG o JPEG")
    args = parser.parse_args(argv)

    if args.command == "serve":
        return _serve(args.port)
    if args.command == "watch":
        return _watch(args)
    return _check(args)


def _serve(port: int) -> int:
    try:
        from hardwareguard.web.server import serve
    except ModuleNotFoundError as error:
        print(f"Falta {error.name}. Instala la interfaz con: uv sync --extra web", file=sys.stderr)
        return EXIT_INVALID_INPUT
    serve(port)
    return 0


def _watch(args: argparse.Namespace) -> int:
    try:
        from hardwareguard.adapters.camera import CameraError, CameraSource, FolderSource
        from hardwareguard.adapters.change_detection import OpenCvChangeDetector
    except ModuleNotFoundError as error:
        print(f"Falta {error.name}. Instala la cámara con: uv sync --extra camera", file=sys.stderr)
        return EXIT_INVALID_INPUT

    if args.images is not None:
        source = FolderSource(args.images)
    else:
        source = CameraSource(args.camera if args.camera is not None else args.video)
    detector = OpenCvChangeDetector()
    previous = ""
    try:
        for frame in source.frames():
            seen = detector.observe(frame)
            if not seen.changed:
                state = "sin cambios"
            elif not seen.stable:
                state = "hay movimiento"
            elif not seen.sharp:
                state = "imagen borrosa"
            else:
                state = "cambio listo para revisar"
                detector.mark_reviewed(frame)
            if state != previous:
                print(f"Imagen {frame.index}: {state}", flush=True)
            previous = state
    except CameraError as error:
        print(_printable(str(error)), file=sys.stderr)
        return EXIT_INVALID_INPUT
    except KeyboardInterrupt:
        print("Detenido")
    return 0


def _check(args: argparse.Namespace) -> int:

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
        print(render(present(review, _LEVELS[args.nivel])))
    return EXIT_CODES[review.assessment.verdict]


def render(presentation: Presentation) -> str:
    review = presentation.review
    assessment = review.assessment
    lines = [f"Resultado: {_VERDICTS[assessment.verdict]}"]
    guidance = {g.rule_id: g for g in presentation.guidance}
    for finding in presentation.findings:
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
        if help_text := guidance.pop(finding.rule_id, None):
            lines += [f"  Por qué importa: {help_text.why}", f"  Qué hacer: {help_text.how_to_fix}"]
    if presentation.hidden_findings:
        lines += [
            "",
            f"Hallazgos no críticos ocultos en el nivel experto: {presentation.hidden_findings}.",
        ]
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
