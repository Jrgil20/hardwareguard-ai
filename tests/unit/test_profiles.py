"""Los niveles de ayuda cambian la presentación, no el resultado."""

from __future__ import annotations

from pathlib import Path

import pytest

from hardwareguard.application.profiles import AssistanceLevel, present
from hardwareguard.application.review import Review, review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.cli import main
from hardwareguard.contracts.circuit import parse_circuit
from hardwareguard.domain.findings import Verdict

EXAMPLES = Path(__file__).parents[2] / "src/hardwareguard/examples"


def review(name: str) -> Review:
    raw = (EXAMPLES / f"{name}.json").read_bytes()
    return review_circuit(parse_circuit(raw), load_catalog())


@pytest.mark.parametrize("name", ["led_sin_resistencia", "mega_a_esp32", "cortocircuito"])
@pytest.mark.parametrize("level", AssistanceLevel)
def test_level_never_changes_verdict_or_loses_findings(name: str, level: AssistanceLevel) -> None:
    subject = review(name)

    result = present(subject, level)

    assert result.review.assessment.verdict is Verdict.FAULT
    assert len(result.findings) + result.hidden_findings == len(subject.assessment.findings)


def test_beginner_gets_guidance() -> None:
    result = present(review("led_sin_resistencia"), AssistanceLevel.BEGINNER)

    assert [g.rule_id for g in result.guidance] == ["HG003"]


def test_expert_sees_only_critical_findings_and_is_told() -> None:
    result = present(review("led_sin_resistencia"), AssistanceLevel.EXPERT)

    assert result.findings == ()
    assert result.hidden_findings == 1


def test_cli_expert_still_reports_fault(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["check", "--nivel", "experto", str(EXAMPLES / "led_sin_resistencia.json")])

    output = capsys.readouterr().out
    assert code == 1
    assert output.startswith("Resultado: FALLA")
    assert "ocultos en el nivel experto: 1" in output
