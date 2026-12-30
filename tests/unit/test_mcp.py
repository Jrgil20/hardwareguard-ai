"""Servidor MCP y archivos del plugin."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from hardwareguard.contracts.circuit import CircuitInput, parse_circuit
from hardwareguard.mcp_server import check_circuit, list_parts

ROOT = Path(__file__).parents[2]
PLUGIN = ROOT / "plugins/hardwareguard"
EXAMPLE = ROOT / "src/hardwareguard/examples/mega_a_esp32.json"


def test_without_confirmation_there_is_no_verdict() -> None:
    circuit = CircuitInput.model_validate_json(EXAMPLE.read_bytes())
    result = check_circuit(circuit, confirmed_by_user=False)
    assert set(result) == {"status", "ask_user"}
    assert "U1.PE4 entrega 5 V" in " ".join(result["ask_user"]["components"])


def test_confirmed_circuit_gets_the_rules_verdict() -> None:
    circuit = CircuitInput.model_validate_json(EXAMPLE.read_bytes())
    result = check_circuit(circuit, confirmed_by_user=True)
    assert result["report"]["verdict"] == "fault"


def test_parts_are_cited() -> None:
    assert {part["part"] for part in list_parts()} >= {"ESP32-WROOM-32", "ATmega2560"}
    assert all(part["datasheet"].startswith("https://") for part in list_parts())


def test_plugin_files_agree() -> None:
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    [entry] = market["plugins"]
    assert entry["name"] == manifest["name"]
    assert (ROOT / entry["source"]).resolve() == PLUGIN


def test_skill_example_is_a_valid_circuit() -> None:
    text = (PLUGIN / "skills/hardwareguard/SKILL.md").read_text()
    assert text.startswith("---\nname: hardwareguard\ndescription: ")
    [example] = re.findall(r"```json\n(.*?)```", text, re.S)
    assert len(parse_circuit(example.encode()).components) == 3
