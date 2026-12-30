"""Contrato de salida: informe en JSON, versión 1."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict

from hardwareguard.domain.findings import Assessment, Outcome, Severity, Verdict


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)


class MeasurementOutput(_Contract):
    pin: str
    quantity: str
    volts: float


class FindingOutput(_Contract):
    rule_id: str
    outcome: Outcome
    severity: Severity
    message: str
    pins: tuple[str, ...]
    nets: tuple[str, ...]
    values: tuple[MeasurementOutput, ...]
    missing: tuple[str, ...]


class ReportOutput(_Contract):
    schema_version: Literal[1] = 1
    verdict: Verdict
    rules_applied: tuple[str, ...]
    findings: tuple[FindingOutput, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]

    @classmethod
    def from_domain(cls, assessment: Assessment) -> Self:
        return cls.model_validate(assessment)
