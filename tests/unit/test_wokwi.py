"""Proyectos de Wokwi: conversión fiel y sin inventar datos."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from hardwareguard.adapters.wokwi import (
    ImportedProject,
    ImportProjectError,
    import_project,
    is_wokwi,
    read_pin_modes,
)
from hardwareguard.adapters.wokwi_boards import BOARDS
from hardwareguard.application.review import Review, review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.cli import main
from hardwareguard.contracts.circuit import parse_circuit
from hardwareguard.domain.findings import Verdict
from hardwareguard.web.demo import Demo

UNO = {"type": "wokwi-arduino-uno", "id": "uno"}
LED = {"type": "wokwi-led", "id": "led1"}
BLINK = "void setup() { pinMode(13, OUTPUT); }"


def diagram(parts: list[dict], wires: list[tuple[str, str]]) -> bytes:
    connections = [[*wire, "green", []] for wire in wires]
    return json.dumps({"version": 1, "parts": parts, "connections": connections}).encode()


def archive(files: dict[str, bytes | str]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as target:
        for name, content in files.items():
            target.writestr(name, content)
    return data.getvalue()


def review(project: ImportedProject) -> Review:
    return review_circuit(parse_circuit(json.dumps(project.circuit).encode()), load_catalog())


def nets(project: ImportedProject) -> dict[str, set[str]]:
    return {net["id"]: set(net["pins"]) for net in project.circuit["nets"]}


def pin(project: ImportedProject, ref: str) -> dict[str, Any]:
    name, _, pin_id = ref.partition(".")
    component = next(c for c in project.circuit["components"] if c["id"] == name)
    return next(p for p in component["pins"] if p["id"] == pin_id)


DIRECT_LED = diagram([UNO, LED], [("uno:13", "led1:A"), ("led1:C", "uno:GND.1")])


def test_led_without_resistor_is_a_fault_when_the_sketch_sets_the_output() -> None:
    project = import_project(archive({"diagram.json": DIRECT_LED, "sketch.ino": BLINK}))

    result = review(project)

    assert result.assessment.verdict is Verdict.FAULT
    assert {f.rule_id for f in result.assessment.findings} == {"HG003"}
    assert any("pinMode" in notice for notice in project.notices)


def test_without_the_sketch_the_mode_is_not_guessed() -> None:
    project = import_project(DIRECT_LED)

    assert pin(project, "uno.PB5")["mode"] == "unknown"
    assert review(project).assessment.verdict is Verdict.INCONCLUSIVE


def test_mega_output_into_esp32_cites_both_datasheets() -> None:
    parts = [
        {"type": "wokwi-arduino-mega", "id": "mega"},
        {"type": "wokwi-esp32-devkit-v1", "id": "esp"},
    ]
    raw = diagram(parts, [("mega:2", "esp:D4"), ("mega:GND.1", "esp:GND.2")])
    project = import_project(
        archive({"diagram.json": raw, "sketch.ino": "void setup(){pinMode(2, OUTPUT);}"})
    )

    result = review(project)

    assert result.assessment.verdict is Verdict.FAULT
    assert {"mega.PE4", "esp.IO4"} <= {c.pin for c in result.citations}
    assert nets(project)["mega_2"] == {"mega.PE4", "esp.IO4"}


def test_breadboard_joins_columns_and_rails_only() -> None:
    parts = [
        UNO,
        LED,
        {"type": "wokwi-resistor", "id": "r1", "attrs": {"value": "220"}},
        {"type": "wokwi-breadboard-half", "id": "bb"},
    ]
    project = import_project(
        diagram(
            parts,
            [
                ("uno:13", "bb:1t.a"),
                ("r1:1", "bb:1t.e"),
                ("r1:2", "bb:2t.a"),
                ("led1:A", "bb:2t.b"),
                ("led1:C", "bb:bn.1"),
                ("uno:GND.2", "bb:bn.20"),
                ("uno:12", "bb:1b.f"),
            ],
        )
    )

    assert nets(project)["uno_13"] == {"uno.PB5", "r1.1"}
    assert {"r1.2", "led1.A"} in nets(project).values()
    assert {"led1.C", "uno.GND", "uno_USB.GND"} == nets(project)["GND"]
    # El pin 12 está al otro lado del canal central y no toca nada.
    with pytest.raises(StopIteration):
        pin(project, "uno.PB4")


def test_button_sides_are_one_contact_and_do_not_close_it() -> None:
    parts = [UNO, {"type": "wokwi-pushbutton", "id": "b"}]
    project = import_project(
        diagram(parts, [("uno:5V", "b:1.l"), ("b:1.r", "uno:2"), ("b:2.l", "uno:GND.1")])
    )

    assert {"uno_USB.5V", "uno.VCC", "b.1", "uno.PD2"} in nets(project).values()
    assert "b.2" in nets(project)["GND"]


@pytest.mark.parametrize(("common", "role"), [(None, "A"), ("anode", "A"), ("cathode", "C")])
def test_rgb_led_becomes_three_leds(common: str | None, role: str) -> None:
    led = {"type": "wokwi-rgb-led", "id": "rgb", "attrs": {"common": common} if common else {}}
    project = import_project(diagram([UNO, led], [("uno:5V", "rgb:COM"), ("rgb:R", "uno:9")]))

    assert {f"rgb_{color}.{role}" for color in "RGB"} <= nets(project)["uno_5V"]


@pytest.mark.parametrize(
    ("value", "ohms"), [("220", 220), ("4.7k", 4700), ("1M", 1e6), (None, 1000), ("mucho", None)]
)
def test_resistor_values(value: str | None, ohms: float | None) -> None:
    attrs = {} if value is None else {"value": value}
    parts = [UNO, {"type": "wokwi-resistor", "id": "r1", "attrs": attrs}]
    project = import_project(diagram(parts, [("uno:2", "r1:1"), ("r1:2", "uno:GND.1")]))

    resistor = next(c for c in project.circuit["components"] if c["id"] == "r1")
    assert resistor.get("resistance_ohm") == ohms


def test_unknown_parts_are_kept_and_inconclusive() -> None:
    parts = [UNO, {"type": "wokwi-dht22", "id": "dht"}]
    project = import_project(
        diagram(parts, [("uno:5V", "dht:VCC"), ("dht:SDA", "uno:2"), ("dht:GND", "uno:GND.1")])
    )

    assert pin(project, "dht.SDA")["role"] == "unknown"
    assert review(project).assessment.verdict is Verdict.INCONCLUSIVE
    assert any("dht" in notice for notice in project.notices)


def test_real_project_with_esp32_s3_and_relay() -> None:
    # Diagrama de https://github.com/Jrgil20/watchdog-cadena-frio (MIT), del mismo autor.
    raw = (Path(__file__).parents[1] / "data" / "watchdog_cadena_frio.json").read_bytes()
    code = "#define PIN_RELE 45\nvoid setup() { pinMode(PIN_RELE, OUTPUT); }"
    project = import_project(archive({"diagram.json": raw, "sketch.ino": code}))

    result = review(project)

    assert result.assessment.verdict is Verdict.INCONCLUSIVE
    assert len(result.assessment.findings) <= 10
    assert pin(project, "esp.IO45")["mode"] == "output"
    assert {c.pin for c in result.citations} >= {"esp.3V3", "esp.IO45", "esp.IO46"}
    # Los 5 V del contacto no llegan a la señal que activa la bobina.
    contacts = {net for net, pins in nets(project).items() if "relay1_contacto.NC" in pins}
    assert not any(contacts & set(f.nets) for f in result.assessment.findings)


def test_supply_voltage_is_asked_not_invented(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = diagram([{"type": "wokwi-vcc", "id": "v"}, LED], [("v:VCC", "led1:A")])
    (tmp_path / "diagram.json").write_bytes(raw)

    assert "voltage_v" not in pin(import_project(raw), "v.VCC")
    assert main(["check", str(tmp_path / "diagram.json")]) == 2
    assert "falta la tensión de v" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("pinMode(LED_BUILTIN, OUTPUT);", {"13": "output"}),
        ("#define LED 8\npinMode(LED, OUTPUT);", {"8": "output"}),
        ("const int b = A0; pinMode(b, INPUT_PULLUP);", {"A0": "input"}),
        ("pinMode(14, INPUT);", {"A0": "input"}),
        ("// pinMode(3, OUTPUT);\n/* pinMode(4, OUTPUT); */", {}),
        ('Serial.println("pinMode(3, OUTPUT)");', {}),
        ("int p = 3; p = 4; pinMode(p, OUTPUT);", {}),
        ("for (int i = 2; i < 8; i++) pinMode(i, OUTPUT);", {}),
        ("int pin = 3; void f(int pin) { pinMode(pin, OUTPUT); }", {}),
        ("pinMode(3, INPUT); pinMode(3, OUTPUT);", {}),
        ("pinMode(3, INPUT); pinMode(5, OUTPUT); pinMode(pins[0], OUTPUT);", {"5": "output"}),
        ("pinMode(3, INPUT); pinMode(get(1), OUTPUT);", {}),
    ],
)
def test_only_unambiguous_modes_are_read(code: str, expected: dict[str, str]) -> None:
    assert read_pin_modes(code, BOARDS["wokwi-arduino-uno"])[0] == expected


def test_board_pins_exist_in_the_catalog() -> None:
    # El catálogo explica por qué estos pines no tienen límite.
    for board in BOARDS.values():
        entry = load_catalog().find(board.part)
        assert entry is not None
        missing = {name for name in board.pins.values() if entry.limit_for(name) is None}
        assert missing <= {"IO16", "IO17"} | {f"IO{n}" for n in (35, 36, 37, 47, 48)}


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"PK roto", "ZIP"),
        (b"[]", "formato"),
        (b"{", "JSON"),
        (b"[" * 100_000, "JSON"),
        (diagram([UNO, UNO], []), "mismo id"),
        (diagram([UNO], [("uno:2", "nadie:1")]), "no existe"),
        (diagram([{"type": "wokwi-breadboard", "id": "b"}, UNO], [("b:zz", "uno:2")]), "agujero"),
        (archive({"sketch.ino": BLINK}), "diagram.json"),
        (archive({"a/diagram.json": DIRECT_LED, "b/diagram.json": DIRECT_LED}), "varios"),
        (archive({"diagram.json": b" " * 1_000_001}), "grande"),
        (archive({"diagram.json": DIRECT_LED, "x.h": b" " * 1_000_001}), "grande"),
        (b"x" * 5_000_001, "5 MB"),
    ],
)
def test_bad_projects_are_rejected(raw: bytes, message: str) -> None:
    with pytest.raises(ImportProjectError, match=message):
        import_project(raw)


def test_strange_names_still_give_a_valid_circuit() -> None:
    parts = [UNO, {"type": "wokwi-led", "id": "<img> ñ"}, {"type": "wokwi-led", "id": "<img>_ñ"}]
    wires = [("uno:2", "<img> ñ:A"), ("uno:2", "<img>_ñ:A"), ("<img> ñ:C", "uno:GND.1")]

    review(import_project(diagram(parts, wires)))


def test_command_line_and_demo_accept_projects(tmp_path: Path) -> None:
    raw = archive({"blink/diagram.json": DIRECT_LED, "blink/sketch.ino": BLINK})
    (tmp_path / "blink.zip").write_bytes(raw)
    body = json.dumps({"file": base64.b64encode(raw).decode()})

    assert main(["check", str(tmp_path / "blink.zip")]) == 1
    assert "circuit" in json.loads(Demo().call("/api/import", body))["data"]
    assert "error" in json.loads(Demo().call("/api/import", '{"file": "%%"}'))


def test_own_format_is_not_mistaken_for_wokwi() -> None:
    assert is_wokwi(DIRECT_LED)
    assert not is_wokwi(b'{"schema_version": 1, "components": [], "nets": []}')
