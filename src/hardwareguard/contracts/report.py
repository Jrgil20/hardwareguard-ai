"""Contrato de salida: informe en JSON, versión 1."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict

from hardwareguard.application.profiles import AssistanceLevel, Presentation
from hardwareguard.application.review import Review
from hardwareguard.domain.findings import Outcome, Severity, Verdict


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


class CitationOutput(_Contract):
    pin: str
    max_voltage_v: float
    calculation: str
    rating: Literal["absolute_maximum", "operating"]
    condition: str
    document: str
    revision: str
    page: int
    section: str
    url: str


class ReportOutput(_Contract):
    schema_version: Literal[1] = 1
    verdict: Verdict
    rules_applied: tuple[str, ...]
    findings: tuple[FindingOutput, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    citations: tuple[CitationOutput, ...]
    notices: tuple[str, ...]

    @classmethod
    def from_review(cls, review: Review) -> Self:
        assessment = review.assessment
        return cls(
            verdict=assessment.verdict,
            rules_applied=assessment.rules_applied,
            findings=tuple(FindingOutput.model_validate(f) for f in assessment.findings),
            warnings=assessment.warnings,
            limitations=assessment.limitations,
            citations=tuple(CitationOutput.model_validate(c) for c in review.citations),
            notices=review.notices,
        )


class GuidanceOutput(_Contract):
    rule_id: str
    why: str
    how_to_fix: str


class PresentationOutput(_Contract):
    """Informe adaptado al nivel de ayuda elegido."""

    level: AssistanceLevel
    hidden_findings: int
    guidance: tuple[GuidanceOutput, ...]
    report: ReportOutput

    @classmethod
    def from_presentation(cls, presentation: Presentation) -> Self:
        report = ReportOutput.from_review(presentation.review)
        findings = tuple(FindingOutput.model_validate(f) for f in presentation.findings)
        return cls(
            level=presentation.level,
            hidden_findings=presentation.hidden_findings,
            guidance=tuple(GuidanceOutput.model_validate(g) for g in presentation.guidance),
            report=report.model_copy(update={"findings": findings}),
        )
