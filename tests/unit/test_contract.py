"""Contrato JSON de entrada."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from hardwareguard.contracts.circuit import InvalidCircuitError, parse_circuit

ROOT = Path(__file__).parents[2]
VALID = json.loads(
    (ROOT / "src/hardwareguard/examples/led_con_resistencia.json").read_text("utf-8")
)


def encoded(data: Any) -> bytes:
    return json.dumps(data).encode()


def test_valid_circuit_is_converted() -> None:
    circuit = parse_circuit(encoded(VALID))

    assert [c.id for c in circuit.components] == ["D1", "PS1", "R1"]
    assert circuit.net_of("R1.2") == "N2"


def test_documented_example_matches_fixture() -> None:
    text = (ROOT / "docs/implementacion.md").read_text("utf-8")
    block = re.search(r"```json\n(.*?)```", text, re.DOTALL)

    assert block is not None
    assert json.loads(block[1]) == VALID


def _set(path: list[str | int], value: Any) -> dict[str, Any]:
    data = copy.deepcopy(VALID)
    target: Any = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return data


INVALID = {
    "campo desconocido": _set(["extra"], 1),
    "campo desconocido en pin": _set(["components", 0, "pins", 0, "extra"], 1),
    "versión no admitida": _set(["schema_version"], 2),
    "pin en dos redes": _set(["nets", 1, "pins"], ["R1.2", "D1.A", "PS1.POS"]),
    "pin repetido en una red": _set(["nets", 0, "pins"], ["PS1.POS", "PS1.POS", "R1.1"]),
    "pin inexistente": _set(["nets", 0, "pins"], ["PS1.POS", "R9.1"]),
    "componente repetido": _set(["components", 1, "id"], "PS1"),
    "red repetida": _set(["nets", 1, "id"], "N1"),
    "pin de componente repetido": _set(["components", 1, "pins", 1, "id"], "1"),
    "red vacía": _set(["nets", 0, "pins"], []),
    "fuente sin tensión": _set(["components", 0, "pins", 0, "voltage_v"], None),
    "tensión negativa": _set(["components", 0, "pins", 0, "voltage_v"], -5.0),
    "tensión como texto": _set(["components", 0, "pins", 0, "voltage_v"], "5"),
    "tensión booleana": _set(["components", 0, "pins", 0, "voltage_v"], True),
    "tensión NaN": _set(["components", 0, "pins", 0, "voltage_v"], float("nan")),
    "tensión infinita": _set(["components", 0, "pins", 0, "voltage_v"], float("inf")),
    "tensión en tierra": _set(["components", 0, "pins", 1, "voltage_v"], 1.0),
    "modo en pasivo": _set(["components", 1, "pins", 0, "mode"], "input"),
    "resistencia de cero ohmios": _set(["components", 1, "resistance_ohm"], 0),
    "ohmios en un led": _set(["components", 2, "resistance_ohm"], 10),
    "led sin cátodo": _set(["components", 2, "pins", 1, "role"], "anode"),
    "resistencia con un pin": _set(["components", 1, "pins"], [{"id": "1", "role": "passive"}]),
    "diodo sin cátodo": _set(["components", 1, "kind"], "diode"),
    "bobina con ánodo": _set(["components", 2, "kind"], "coil"),
    "npn sin emisor": _set(
        ["components", 1],
        {"id": "R1", "kind": "npn", "pins": [{"id": i, "role": "passive"} for i in "12"]},
    ),
    "identificador con punto": _set(["components", 0, "id"], "PS.1"),
}


@pytest.mark.parametrize("name", INVALID)
def test_invalid_circuit_is_rejected(name: str) -> None:
    with pytest.raises(InvalidCircuitError):
        parse_circuit(encoded(INVALID[name]))


def test_integer_voltage_is_accepted() -> None:
    data = _set(["components", 0, "pins", 0, "voltage_v"], 5)

    assert parse_circuit(encoded(data)) == parse_circuit(encoded(VALID))
