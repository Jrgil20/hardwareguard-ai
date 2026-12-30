"""Catálogo de componentes y su uso en la revisión."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from hardwareguard.application.review import Review, review_circuit
from hardwareguard.catalog import CatalogEntry, load_catalog
from hardwareguard.contracts.circuit import parse_circuit
from hardwareguard.domain.findings import Verdict

ROOT = Path(__file__).parents[2] / "src/hardwareguard"
FIXTURE = json.loads((ROOT / "examples/mega_a_esp32.json").read_text("utf-8"))
DATA = ROOT / "catalog/data"


def review(data: dict[str, Any]) -> Review:
    return review_circuit(parse_circuit(json.dumps(data).encode()), load_catalog())


def fixture() -> dict[str, Any]:
    return copy.deepcopy(FIXTURE)


def maximum(result: Review, pin: str) -> float | None:
    return next((c.max_voltage_v for c in result.citations if c.pin == pin), None)


def test_catalog_contains_first_batch() -> None:
    assert load_catalog().parts() == (
        "ATmega2560",
        "ATmega328P",
        "ESP32-S3-WROOM-1",
        "ESP32-WROOM-32",
    )
    assert load_catalog().find("esp32-wroom-32") is load_catalog().find("ESP32-WROOM-32")
    assert load_catalog().find("ESP32") is None


def test_five_volt_output_into_esp32_is_a_fault() -> None:
    result = review(fixture())

    assert result.assessment.verdict is Verdict.FAULT
    assert {f.rule_id for f in result.assessment.findings} == {"HG002"}
    assert maximum(result, "U2.IO4") == 3.6
    assert maximum(result, "U1.PE4") == 5.5
    assert maximum(result, "U1.VCC") == 6.0


def test_limit_follows_the_supply() -> None:
    data = fixture()
    data["components"][1]["pins"][0]["voltage_v"] = 3.0

    assert maximum(review(data), "U2.IO4") == 3.3


@pytest.mark.parametrize("pins", [["PS2.V33"], ["U2.3V3"]], ids=["sin VCC", "sin fuente"])
def test_unknown_supply_leaves_limit_undefined(pins: list[str]) -> None:
    data = fixture()
    data["nets"][1]["pins"] = pins

    result = review(data)

    assert maximum(result, "U2.IO4") is None
    assert result.assessment.verdict is Verdict.INCONCLUSIVE
    assert any("U2.IO4 depende de U2.3V3" in notice for notice in result.notices)


def test_unknown_part_is_reported() -> None:
    data = fixture()
    data["components"][3]["part"] = "XYZ123"

    result = review(data)

    assert "U2: XYZ123 no está en el catálogo." in result.notices
    assert result.assessment.verdict is Verdict.INCONCLUSIVE


def test_pin_without_cited_limit_is_reported() -> None:
    data = fixture()
    data["components"][3]["pins"][2]["id"] = "IO16"
    data["nets"][3]["pins"][1] = "U2.IO16"

    result = review(data)

    assert any("U2.IO16 no tiene límite" in notice for notice in result.notices)
    assert result.assessment.verdict is Verdict.INCONCLUSIVE


@pytest.mark.parametrize(("declared", "used"), [(3.0, "3 V"), (12.0, "3.6 V")])
def test_strictest_limit_wins(declared: float, used: str) -> None:
    data = fixture()
    data["components"][3]["pins"][2]["max_voltage_v"] = declared

    result = review(data)

    assert result.assessment.verdict is Verdict.FAULT
    assert any(f"se usa el menor, {used}" in notice for notice in result.notices)


@pytest.mark.parametrize("field", ["page", "quote", "section", "condition", "rating"])
def test_limit_without_full_citation_is_rejected(field: str) -> None:
    data = json.loads((DATA / "esp32-wroom-32.json").read_text("utf-8"))
    del data["limits"][0][field]

    with pytest.raises(ValidationError):
        CatalogEntry.model_validate(data)


@pytest.mark.parametrize("field", ["revision", "url", "sha256", "retrieved"])
def test_document_without_full_reference_is_rejected(field: str) -> None:
    data = json.loads((DATA / "esp32-wroom-32.json").read_text("utf-8"))
    del data["document"][field]

    with pytest.raises(ValidationError):
        CatalogEntry.model_validate(data)
