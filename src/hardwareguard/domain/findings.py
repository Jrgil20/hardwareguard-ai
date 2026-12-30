"""Resultado de aplicar las reglas."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Verdict(StrEnum):
    FAULT = "fault"
    INCONCLUSIVE = "inconclusive"
    NO_FAULTS_DETECTED = "no_faults_detected"


class Outcome(StrEnum):
    FAULT = "fault"
    INCONCLUSIVE = "inconclusive"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"


@dataclass(frozen=True, slots=True, order=True)
class Measurement:
    """Valor declarado en el circuito que se usó en una regla."""

    pin: str
    quantity: str
    volts: float


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    outcome: Outcome
    severity: Severity
    message: str
    pins: tuple[str, ...]
    nets: tuple[str, ...]
    values: tuple[Measurement, ...] = ()
    missing: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Assessment:
    verdict: Verdict
    rules_applied: tuple[str, ...]
    findings: tuple[Finding, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
