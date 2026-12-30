"""Lo que la interfaz pide y no depende de un servidor. También lo usa la demo."""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Annotated, Any

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field, ValidationError

from hardwareguard.adapters.wokwi import MAX_PROJECT_BYTES, ImportProjectError, import_project
from hardwareguard.application.profiles import AssistanceLevel, present
from hardwareguard.application.review import review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import parse_circuit
from hardwareguard.contracts.report import PresentationOutput

# En base64 ocupa un tercio más.
MAX_IMPORT_BYTES = MAX_PROJECT_BYTES * 4 // 3 + 1000

_EXAMPLES = {
    "mega_a_esp32": "Salida de 5 V hacia un ESP32",
    "led_sin_resistencia": "LED sin resistencia",
    "led_con_resistencia": "LED con resistencia",
    "cortocircuito": "Cortocircuito",
}


def part_pins() -> dict[str, list[str]]:
    catalog = load_catalog()
    entries = (catalog.find(part) for part in catalog.parts())
    return {
        entry.part: [pin for limit in entry.limits for pin in limit.pins]
        for entry in entries
        if entry is not None
    }


def example_circuits() -> list[dict[str, Any]]:
    folder = files("hardwareguard") / "examples"
    return [
        {"name": title, "circuit": json.loads((folder / f"{name}.json").read_text("utf-8"))}
        for name, title in _EXAMPLES.items()
    ]


def review_json(raw: bytes, level: AssistanceLevel) -> dict[str, Any]:
    presentation = present(review_circuit(parse_circuit(raw), load_catalog()), level)
    return PresentationOutput.from_presentation(presentation).model_dump(mode="json")


class _ImportInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    file: Annotated[Base64Bytes, Field(max_length=MAX_PROJECT_BYTES)]


def import_json(raw: bytes) -> dict[str, Any]:
    try:
        file = _ImportInput.model_validate_json(raw).file
    except ValidationError as error:
        raise ImportProjectError("no se pudo leer el archivo") from error
    project = import_project(file)
    return {"circuit": project.circuit, "notices": list(project.notices)}
