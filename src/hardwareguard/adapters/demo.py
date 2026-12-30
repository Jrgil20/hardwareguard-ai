"""Sesión simulada completa, compartida por la terminal y la web."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from hardwareguard.application.budget import BudgetLimits
from hardwareguard.application.session import ConsumptionMode, ReviewSession, SessionServices
from hardwareguard.catalog import load_catalog

from .audit import JsonlAuditLog
from .change_detection import OpenCvChangeDetector
from .ledger import SqliteLedger
from .sanitizer import ImageSanitizer, TesseractReader, TextReader, component_labels
from .simulation import SimulatedBench, SimulatedVisionProvider


def simulated_session(
    folder: Path, mode: ConsumptionMode, limits: BudgetLimits, reader: TextReader | None = None
) -> tuple[SimulatedBench, ReviewSession]:
    """El gasto y los envíos simulados se anotan en ``folder``, aparte de los reales."""
    bench = SimulatedBench()
    services = SessionServices(
        detector=OpenCvChangeDetector(),
        sanitizer=ImageSanitizer(reader or TesseractReader(), component_labels(load_catalog())),
        provider=SimulatedVisionProvider(bench),
        ledger=SqliteLedger(folder / "gasto.sqlite3"),
        audit=JsonlAuditLog(folder / "envios.jsonl"),
        clock=lambda: datetime.now().astimezone(),
    )
    return bench, ReviewSession(uuid.uuid4().hex, mode, limits, services)
