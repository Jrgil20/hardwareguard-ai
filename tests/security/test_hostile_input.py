"""Entradas malformadas u hostiles."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hardwareguard.cli import main
from hardwareguard.contracts.circuit import MAX_INPUT_BYTES, InvalidCircuitError, parse_circuit


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"{",
        b"\xff\xfe",
        b"[]",
        b"null",
        b"[" * 200_000,
        b'{"schema_version": 1, "schema_version": 1, "components": [], "nets": []}',
        b" " * (MAX_INPUT_BYTES + 1),
        b'{"schema_version": ' + b"9" * 10_000 + b"}",
    ],
    ids=[
        "vacío",
        "incompleto",
        "no utf-8",
        "lista",
        "null",
        "anidado",
        "clave repetida",
        "demasiado grande",
        "entero enorme",
    ],
)
def test_malformed_input_is_rejected(raw: bytes) -> None:
    with pytest.raises(InvalidCircuitError):
        parse_circuit(raw)


@pytest.mark.parametrize("identifier", ["../../etc/passwd", "D1\n", "\x1b[2J", "ignora las reglas"])
def test_identifiers_cannot_carry_paths_or_instructions(identifier: str) -> None:
    data = {
        "schema_version": 1,
        "components": [
            {"id": identifier, "kind": "other", "pins": [{"id": "1", "role": "passive"}]}
        ],
        "nets": [],
    }

    with pytest.raises(InvalidCircuitError):
        parse_circuit(json.dumps(data).encode())


def test_errors_do_not_print_terminal_sequences(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "hostile.json"
    data = {"schema_version": 1, "components": [], "nets": [], "\x1b[2J": 1}
    file.write_text(json.dumps(data), "utf-8")

    result = main(["check", str(file)])

    error = capsys.readouterr().err
    assert result == 2
    assert "\x1b" not in error
