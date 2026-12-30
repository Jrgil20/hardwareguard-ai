"""Pines de las placas de Wokwi que usan un chip del catálogo.

Arduino: variantes ``standard``, ``eightanaloginputs`` y ``mega`` de
https://github.com/arduino/ArduinoCore-avr (commit 11b9130). ESP32: ``board.json`` de
https://github.com/wokwi/wokwi-boards. Consultado el 2026-12-30.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Board:
    part: str
    supply_pin: str
    logic_v: float
    rails: Mapping[str, float]
    pins: Mapping[str, str]
    input_only: frozenset[str]
    # Nombre de cada pin en el programa, si no es el de la placa.
    code_names: Mapping[str, str]
    notice: str = ""

    def code_pin(self, name: str) -> str | None:
        pin = self.code_names.get(name, name)
        return pin if self.pins.get(pin, "") not in {"", *self.input_only} else None


def _numbered(ports: str) -> dict[str, str]:
    return {str(number): f"P{port}" for number, port in enumerate(ports.split())}


def _avr(part: str, digital: str, analog: str, analog_only: str = "") -> Board:
    pins = _numbered(digital)
    count = len(pins)
    names = [f"P{port}" for port in analog.split()]
    pins |= {f"A{number}": name for number, name in enumerate(names)}
    only = analog_only.split()
    pins |= {f"A{number}": name for number, name in enumerate(only, len(names))}
    codes = {str(count + number): f"A{number}" for number in range(len(names))}
    return Board(
        part=part,
        supply_pin="VCC",
        logic_v=5.0,
        rails={"5V": 5.0, "3.3V": 3.3},
        pins=pins | {"RESET": "RESET", "AREF": "AREF"},
        input_only=frozenset({"RESET", "AREF", *only}),
        code_names=codes | {"LED_BUILTIN": "13"},
    )


_UNO = "D0 D1 D2 D3 D4 D5 D6 D7 B0 B1 B2 B3 B4 B5"
_MEGA = _avr(
    "ATmega2560",
    "E0 E1 E4 E5 G5 E3 H3 H4 H5 H6 B4 B5 B6 B7 J1 J0 H1 H0 D3 D2 D1 D0 A0 A1 A2 A3 A4 A5 A6 A7 "
    "C7 C6 C5 C4 C3 C2 C1 C0 D7 G2 G1 G0 L7 L6 L5 L4 L3 L2 L1 L0 B3 B2 B1 B0",
    "F0 F1 F2 F3 F4 F5 F6 F7 K0 K1 K2 K3 K4 K5 K6 K7",
)

_ESP32_GPIO = (0, 2, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33, 34, 35)


def _esp32(prefix: str, rail: str, names: dict[str, str]) -> Board:
    pins = {f"{prefix}{number}": f"IO{number}" for number in _ESP32_GPIO}
    for name in names:
        # RX2 y TX2 son los GPIO 16 y 17 con otro nombre.
        for pin in [pin for pin, chip in pins.items() if chip == names[name]]:
            del pins[pin]
    pins |= names | {"VP": "SENSOR_VP", "VN": "SENSOR_VN", "EN": "EN"}
    codes = {chip.removeprefix("IO"): pin for pin, chip in pins.items() if chip.startswith("IO")}
    serial = {chip: pin for pin, chip in pins.items()}
    return Board(
        part="ESP32-WROOM-32",
        supply_pin="3V3",
        logic_v=3.3,
        rails={"3V3": 3.3, rail: 5.0},
        pins=pins,
        input_only=frozenset({"IO34", "IO35", "SENSOR_VP", "SENSOR_VN", "EN"}),
        code_names=codes | {"1": serial["TXD0"], "3": serial["RXD0"]},
        notice="Se supone que la placa ESP32 lleva el módulo ESP32-WROOM-32. Comprueba la tuya.",
    )


_S3_GPIO = (*range(22), *range(35, 43), 45, 46, 47, 48)


def _esp32_s3() -> Board:
    pins = {str(number): f"IO{number}" for number in _S3_GPIO}
    return Board(
        part="ESP32-S3-WROOM-1",
        supply_pin="3V3",
        logic_v=3.3,
        rails={"3V3": 3.3, "5V": 5.0},
        pins=pins | {"TX": "TXD0", "RX": "RXD0", "RST": "EN"},
        input_only=frozenset({"EN"}),
        code_names={"43": "TX", "44": "RX"},
        notice="Se supone que la placa ESP32-S3 lleva el módulo ESP32-S3-WROOM-1. "
        "Comprueba la tuya.",
    )


BOARDS: Mapping[str, Board] = {
    "wokwi-arduino-uno": _avr("ATmega328P", _UNO, "C0 C1 C2 C3 C4 C5"),
    "wokwi-arduino-nano": _avr("ATmega328P", _UNO, "C0 C1 C2 C3 C4 C5", "ADC6 ADC7"),
    "wokwi-arduino-mega": _MEGA,
    "wokwi-esp32-devkit-v1": _esp32(
        "D", "VIN", {"RX2": "IO16", "TX2": "IO17", "RX0": "RXD0", "TX0": "TXD0"}
    ),
    "board-esp32-s3-devkitc-1": _esp32_s3(),
    "board-esp32-devkit-c-v4": _esp32("", "5V", {"RX": "RXD0", "TX": "TXD0"}),
}
