"""Interfaz de línea de comandos."""

from __future__ import annotations

import argparse
import getpass
import importlib.util
import shutil
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from hardwareguard.adapters.settings import SettingsError, SettingsStore
from hardwareguard.application.profiles import AssistanceLevel, Presentation, present
from hardwareguard.application.review import review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import MAX_INPUT_BYTES, InvalidCircuitError, parse_circuit
from hardwareguard.contracts.report import ReportOutput
from hardwareguard.domain.circuit import Circuit, PinRole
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
_STATUSES = {
    "watching": "sin cambios",
    "moving": "hay movimiento",
    "blurry": "imagen borrosa",
    "pending": "hay un cambio sin revisar",
    "awaiting_confirmation": "falta confirmar la propuesta",
    "consent_required": "falta autorizar el encuadre",
    "budget_blocked": "sin presupuesto",
    "sanitization_failed": "no se pudo limpiar la imagen",
    "audit_failed": "no se pudo anotar el envío; no se envió",
    "provider_failed": "falló el proveedor",
    "reviewed": "revisada",
}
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
    serve.add_argument("--no-browser", action="store_true", help="no abre el navegador")
    watch = commands.add_parser(
        "watch", help="detecta cambios con la cámara; no envía imágenes ni usa modelos"
    )
    source = watch.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera", type=int, help="número de cámara, normalmente 0")
    source.add_argument("--video", type=Path, help="archivo de video")
    source.add_argument("--images", type=Path, help="carpeta con imágenes PNG o JPEG")
    commands.add_parser("demo", help="recorre una sesión de cámara simulada, sin red")
    commands.add_parser("mcp", help="servidor MCP para agentes de código")
    commands.add_parser("doctor", help="comprueba la instalación y los ajustes")
    key = commands.add_parser("key", help="guarda o borra la clave de API de este equipo")
    key.add_argument("action", choices=["set", "delete"])
    args = parser.parse_args(argv)

    if args.command == "serve":
        return _serve(args.port, not args.no_browser)
    if args.command == "watch":
        return _watch(args)
    if args.command == "demo":
        return _demo()
    if args.command == "mcp":
        return _mcp()
    if args.command == "doctor":
        return _doctor()
    if args.command == "key":
        return _key(args.action)
    return _check(args)


def _mcp() -> int:
    try:
        from hardwareguard.mcp_server import main as run_server
    except ModuleNotFoundError as error:
        print(f"Falta {error.name}. Instala MCP con: uv sync --extra mcp", file=sys.stderr)
        return EXIT_INVALID_INPUT
    run_server()
    return 0


def _doctor() -> int:
    store = SettingsStore()
    print("Revisar circuitos: listo")
    for name, module in (("Interfaz web", "uvicorn"), ("Cámara y fotos", "cv2"), ("MCP", "mcp")):
        found = importlib.util.find_spec(module) is not None
        print(f"{name}: {'listo' if found else 'falta; instala con uv sync --all-extras'}")
    print(
        f"Tesseract: {'listo' if shutil.which('tesseract') else 'falta; sin él no se envía nada'}"
    )
    try:
        print(f"Reconocer fotos: {store.vision_problem() or 'configurado, sin comprobar'}")
    except SettingsError as error:
        print(_printable(str(error)), file=sys.stderr)
        return EXIT_INVALID_INPUT
    print(f"Ajustes: {store.home}")
    return 0


def _key(action: str) -> int:
    store = SettingsStore()
    try:
        if action == "delete":
            store.delete_key()
            print("Clave borrada")
        else:
            # Nunca como argumento: quedaría en el historial de la terminal.
            store.set_key(getpass.getpass("Clave de API: ").strip())
            print("Clave guardada en este equipo")
    except SettingsError as error:
        print(_printable(str(error)), file=sys.stderr)
        return EXIT_INVALID_INPUT
    return 0


def _serve(port: int, open_browser: bool) -> int:
    try:
        from hardwareguard.web.server import serve
    except ModuleNotFoundError as error:
        print(f"Falta {error.name}. Instala la interfaz con: uv sync --extra web", file=sys.stderr)
        return EXIT_INVALID_INPUT
    serve(port, open_browser)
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


def _demo() -> int:
    try:
        from hardwareguard.adapters.sessions import simulated_session
    except ModuleNotFoundError as error:
        print(f"Falta {error.name}. Instala la cámara con: uv sync --extra camera", file=sys.stderr)
        return EXIT_INVALID_INPUT
    from hardwareguard.application.budget import BudgetLimits, BudgetUnit
    from hardwareguard.application.proposal import compare, confirm
    from hardwareguard.application.session import ConsumptionMode, SessionStatus
    from hardwareguard.application.vision import Framing, Rect, SanitizationError

    print("Simulación: imágenes y respuestas preparadas. Acepta todo y supone una fuente de 5 V.\n")
    circuit = Circuit((), ())
    limits = BudgetLimits(BudgetUnit.TOKENS, session=5000, month=5000)
    with tempfile.TemporaryDirectory(prefix="hardwareguard-") as folder:
        bench, session = simulated_session(Path(folder), ConsumptionMode.CONTINUOUS, limits)
        framing = Framing(Rect(0, 0, *bench.size))
        try:
            image = session.preview(bench.current, framing)
        except SanitizationError as error:
            print(f"No se puede preparar la imagen: {error}. ¿Está instalado?", file=sys.stderr)
            return EXIT_INVALID_INPUT
        print(f"Encuadre autorizado; textos tapados: {image.masked_words}")
        session.authorize(bench.current, framing)
        for number in range(1, bench.total + 1):
            status = session.step(bench.current, circuit)
            print(f"\nImagen {number}, {bench.description}: {_STATUSES[status.value]}")
            if status is SessionStatus.REVIEWED and session.pending is not None:
                changes = compare(session.pending, circuit)
                print(*(f"  - {change.description}" for change in changes), sep="\n")
                accepted = {change.id for change in changes}
                circuit = confirm(session.pending, circuit, accepted=accepted, rejected=set())
                circuit = _with_supply_voltage(circuit, 5.0)
                session.resolve_pending()
                verdict = review_circuit(circuit, load_catalog()).assessment.verdict
                print(f"  Resultado de las reglas: {_VERDICTS[verdict]}")
            bench.advance()
        print(f"\nGasto simulado: {session.spending.session.tokens} de {limits.session} tokens")
    return 0


def _with_supply_voltage(circuit: Circuit, volts: float) -> Circuit:
    return replace(
        circuit,
        components=tuple(
            replace(
                component,
                pins=tuple(
                    replace(pin, voltage_v=volts) if pin.role is PinRole.SOURCE else pin
                    for pin in component.pins
                ),
            )
            for component in circuit.components
        ),
    )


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
