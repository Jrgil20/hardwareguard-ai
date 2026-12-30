"""Montaje de una sesión: la simulada y la real comparten el mismo flujo."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from hardwareguard.application.budget import BudgetLimits, Cost
from hardwareguard.application.session import (
    ConsumptionMode,
    ReviewSession,
    SessionServices,
    month_of,
)
from hardwareguard.application.vision import VisionProvider
from hardwareguard.catalog import load_catalog

from .audit import JsonlAuditLog
from .change_detection import OpenCvChangeDetector
from .ledger import SqliteLedger
from .sanitizer import ImageSanitizer, TesseractReader, TextReader, component_labels
from .simulation import SimulatedBench, SimulatedVisionProvider

SIMULATED_LEDGER = "gasto.sqlite3"


def open_session(
    *,
    ledger: Path,
    audit: Path,
    provider: VisionProvider,
    mode: ConsumptionMode,
    limits: BudgetLimits,
    reader: TextReader | None = None,
) -> ReviewSession:
    services = SessionServices(
        detector=OpenCvChangeDetector(),
        sanitizer=ImageSanitizer(reader or TesseractReader(), component_labels(load_catalog())),
        provider=provider,
        ledger=SqliteLedger(ledger),
        audit=JsonlAuditLog(audit),
        clock=lambda: datetime.now().astimezone(),
    )
    return ReviewSession(uuid.uuid4().hex, mode, limits, services)


def month_spending(ledger: Path) -> Cost:
    """Gasto del mes actual, también antes de empezar una sesión."""
    if not ledger.exists():
        return Cost(0, 0)
    return SqliteLedger(ledger).spending("", month_of(datetime.now().astimezone())).month


def simulated_session(
    folder: Path, mode: ConsumptionMode, limits: BudgetLimits, reader: TextReader | None = None
) -> tuple[SimulatedBench, ReviewSession]:
    """El gasto y los envíos simulados se anotan en ``folder``, aparte de los reales."""
    bench = SimulatedBench()
    session = open_session(
        ledger=folder / SIMULATED_LEDGER,
        audit=folder / "envios.jsonl",
        provider=SimulatedVisionProvider(bench),
        mode=mode,
        limits=limits,
        reader=reader,
    )
    return bench, session
