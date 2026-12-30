"""Línea de comandos."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hardwareguard.cli import main

FIXTURES = Path(__file__).parents[2] / "src/hardwareguard/examples"


@pytest.mark.parametrize(
    ("fixture", "code", "title"),
    [
        ("led_con_resistencia", 0, "SIN FALLAS DETECTADAS"),
        ("cortocircuito", 1, "FALLA"),
        ("led_sin_resistencia", 1, "FALLA"),
        ("gpio_5v_a_pin_3v6", 1, "FALLA"),
        ("mega_a_esp32", 1, "FALLA"),
    ],
)
def test_text_report(
    fixture: str, code: int, title: str, capsys: pytest.CaptureFixture[str]
) -> None:
    result = main(["check", str(FIXTURES / f"{fixture}.json")])

    output = capsys.readouterr().out
    assert result == code
    assert output.startswith(f"Resultado: {title}\n")
    assert "no una garantía" in output


def test_json_report(capsys: pytest.CaptureFixture[str]) -> None:
    result = main(["check", "--json", str(FIXTURES / "gpio_5v_a_pin_3v6.json")])

    report = json.loads(capsys.readouterr().out)
    assert result == 1
    assert report["schema_version"] == 1
    assert report["verdict"] == "fault"
    assert report["findings"][0]["rule_id"] == "HG002"


def test_inconclusive_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "empty.json"
    file.write_text('{"schema_version": 1, "components": [], "nets": []}', "utf-8")

    result = main(["check", str(file)])

    assert result == 3
    assert "NO CONCLUYENTE" in capsys.readouterr().out


def test_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    result = main(["check", str(tmp_path / "missing.json")])

    captured = capsys.readouterr()
    assert result == 2
    assert captured.out == ""
    assert "Entrada no válida" in captured.err


def test_report_cites_catalog(capsys: pytest.CaptureFixture[str]) -> None:
    main(["check", str(FIXTURES / "mega_a_esp32.json")])

    output = capsys.readouterr().out
    assert "U2.IO4: U2.3V3 (3.3 V) + 0.3 V = 3.6 V (límite de operación)" in output
    assert "v3.8, pág. 26, Tabla 14" in output
