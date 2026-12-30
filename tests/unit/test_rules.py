"""Reglas eléctricas y veredicto."""

from __future__ import annotations

import random

import pytest

from hardwareguard.domain.assessment import assess
from hardwareguard.domain.circuit import (
    Circuit,
    Component,
    ComponentKind,
    Net,
    Pin,
    PinMode,
    PinRole,
)
from hardwareguard.domain.findings import Assessment, Outcome, Verdict


def supply(name: str = "PS1", volts: float = 5.0) -> Component:
    return Component(
        name,
        ComponentKind.SUPPLY,
        (
            Pin(f"{name}.POS", PinRole.SOURCE, voltage_v=volts),
            Pin(f"{name}.GND", PinRole.GROUND),
        ),
    )


def resistor(name: str) -> Component:
    return Component(
        name,
        ComponentKind.RESISTOR,
        (Pin(f"{name}.1", PinRole.PASSIVE), Pin(f"{name}.2", PinRole.PASSIVE)),
        330.0,
    )


def led(name: str = "D1") -> Component:
    return Component(
        name,
        ComponentKind.LED,
        (Pin(f"{name}.A", PinRole.ANODE), Pin(f"{name}.K", PinRole.CATHODE)),
    )


def gpio(
    name: str,
    mode: PinMode = PinMode.UNKNOWN,
    volts: float | None = 5.0,
    maximum: float | None = 5.5,
) -> Component:
    pin = Pin(f"{name}.IO", PinRole.GPIO, voltage_v=volts, max_voltage_v=maximum, mode=mode)
    return Component(name, ComponentKind.MICROCONTROLLER, (pin,))


def input_pin(name: str = "U9", maximum: float | None = 3.6) -> Component:
    pin = Pin(f"{name}.IN", PinRole.INPUT, max_voltage_v=maximum)
    return Component(name, ComponentKind.OTHER, (pin,))


def button(name: str = "S1") -> Component:
    return Component(
        name,
        ComponentKind.OTHER,
        (Pin(f"{name}.1", PinRole.PASSIVE), Pin(f"{name}.2", PinRole.PASSIVE)),
    )


def relay_driver(emitter: str) -> Circuit:
    """Salida de 3,3 V que activa con un NPN una bobina alimentada a 5 V."""
    pins = tuple(Pin(f"Q1.{name}", PinRole.PASSIVE) for name in "BCE")
    return circuit(
        supply(),
        gpio("U1", PinMode.OUTPUT, volts=3.3, maximum=3.6),
        resistor("R1"),
        resistor("R9"),
        button("K1"),
        Component("Q1", ComponentKind.NPN, pins),
        nets=[
            ["U1.IO", "R1.1"],
            ["R1.2", "Q1.B"],
            ["PS1.POS", "K1.1"],
            ["K1.2", "Q1.C"],
            ["Q1.E", emitter],
        ],
    )


def circuit(*components: Component, nets: list[list[str]]) -> Circuit:
    return Circuit(
        components, tuple(Net(f"N{i}", tuple(pins)) for i, pins in enumerate(nets, start=1))
    )


def outcomes(assessment: Assessment) -> set[tuple[str, str]]:
    return {(f.rule_id, f.outcome.value) for f in assessment.findings}


FAULT = "fault"
UNSURE = "inconclusive"

CASES = {
    "led con resistencia": (
        circuit(
            supply(),
            resistor("R1"),
            led(),
            nets=[["PS1.POS", "R1.1"], ["R1.2", "D1.A"], ["D1.K", "PS1.GND"]],
        ),
        set(),
    ),
    "resistencia en el lado del cátodo": (
        circuit(
            supply(),
            resistor("R1"),
            led(),
            nets=[["PS1.POS", "D1.A"], ["D1.K", "R1.1"], ["R1.2", "PS1.GND"]],
        ),
        set(),
    ),
    "alimentación a tierra": (
        circuit(supply(), nets=[["PS1.POS", "PS1.GND"]]),
        {("HG001", FAULT)},
    ),
    "5 V y 3,3 V unidos": (
        circuit(
            supply(), supply("PS2", 3.3), nets=[["PS1.POS", "PS2.POS"], ["PS1.GND", "PS2.GND"]]
        ),
        {("HG001", FAULT)},
    ),
    "dos fuentes iguales": (
        circuit(supply(), supply("PS2"), nets=[["PS1.POS", "PS2.POS"], ["PS1.GND", "PS2.GND"]]),
        set(),
    ),
    "salida unida a tierra": (
        circuit(supply(), gpio("U1", PinMode.OUTPUT), nets=[["U1.IO", "PS1.GND"]]),
        {("HG001", UNSURE)},
    ),
    "gpio sin modo unido a tierra": (
        circuit(supply(), gpio("U1"), nets=[["U1.IO", "PS1.GND"]]),
        {("HG001", UNSURE)},
    ),
    "gpio de entrada unido a tierra": (
        circuit(supply(), gpio("U1", PinMode.INPUT), nets=[["U1.IO", "PS1.GND"]]),
        set(),
    ),
    "dos salidas unidas": (
        circuit(gpio("U1", PinMode.OUTPUT), gpio("U2", PinMode.OUTPUT), nets=[["U1.IO", "U2.IO"]]),
        {("HG001", UNSURE)},
    ),
    "salida de 5 V a pin de 3,6 V": (
        circuit(gpio("U1", PinMode.OUTPUT), input_pin(), nets=[["U1.IO", "U9.IN"]]),
        {("HG002", FAULT)},
    ),
    "gpio de 5 V sin modo a pin de 3,6 V": (
        circuit(gpio("U1"), input_pin(), nets=[["U1.IO", "U9.IN"]]),
        {("HG002", UNSURE)},
    ),
    "tensión igual al máximo": (
        circuit(supply(volts=3.6), input_pin(), nets=[["PS1.POS", "U9.IN"]]),
        set(),
    ),
    "5 V a entrada sin máximo": (
        circuit(supply(), input_pin(maximum=None), nets=[["PS1.POS", "U9.IN"]]),
        {("HG002", UNSURE)},
    ),
    "salida sin tensión conocida": (
        circuit(gpio("U1", PinMode.OUTPUT, volts=None), input_pin(), nets=[["U1.IO", "U9.IN"]]),
        {("HG002", UNSURE)},
    ),
    "pull-up a 5 V": (
        circuit(
            supply(), resistor("R1"), input_pin(), nets=[["PS1.POS", "R1.1"], ["R1.2", "U9.IN"]]
        ),
        {("HG002", FAULT)},
    ),
    "pull-up a 5 V con pulsador a tierra": (
        circuit(
            supply(),
            resistor("R1"),
            input_pin(),
            button(),
            nets=[["PS1.POS", "R1.1"], ["R1.2", "U9.IN", "S1.1"], ["S1.2", "PS1.GND"]],
        ),
        {("HG002", UNSURE)},
    ),
    "divisor desde 5 V": (
        circuit(
            supply(),
            resistor("R1"),
            resistor("R2"),
            input_pin(),
            nets=[["PS1.POS", "R1.1"], ["R1.2", "U9.IN", "R2.1"], ["R2.2", "PS1.GND"]],
        ),
        {("HG002", UNSURE)},
    ),
    "pull-up a 5 V en un gpio sin modo": (
        circuit(
            supply(),
            resistor("R1"),
            gpio("U1", volts=3.3, maximum=3.6),
            nets=[["PS1.POS", "R1.1"], ["R1.2", "U1.IO"]],
        ),
        {("HG002", UNSURE)},
    ),
    "relé con transistor npn": (relay_driver("PS1.GND"), set()),
    "npn con el emisor sin tierra": (relay_driver("R9.1"), {("HG002", UNSURE)}),
    "tierras sin unir": (
        circuit(
            supply(),
            supply("PS2"),
            resistor("R1"),
            nets=[["PS1.POS", "R1.1"], ["PS2.POS", "R1.2"]],
        ),
        {("HG004", UNSURE)},
    ),
    "pull-up a 3,3 V": (
        circuit(
            supply(volts=3.3),
            resistor("R1"),
            input_pin(),
            nets=[["PS1.POS", "R1.1"], ["R1.2", "U9.IN"]],
        ),
        set(),
    ),
    "entrada a tierra junto a otra rama de 5 V": (
        circuit(
            supply(),
            resistor("R1"),
            input_pin(),
            nets=[["PS1.POS", "R1.1"], ["R1.2", "U9.IN", "PS1.GND"]],
        ),
        set(),
    ),
    "led directo a tierra": (
        circuit(supply(), led(), nets=[["PS1.POS", "D1.A"], ["D1.K", "PS1.GND"]]),
        {("HG003", FAULT)},
    ),
    "led entre tensiones iguales": (
        circuit(
            supply(),
            supply("PS2"),
            led(),
            nets=[["PS1.POS", "D1.A"], ["D1.K", "PS2.POS"], ["PS1.GND", "PS2.GND"]],
        ),
        set(),
    ),
    "led con gpio sin modo": (
        circuit(supply(), gpio("U1"), led(), nets=[["U1.IO", "D1.A"], ["D1.K", "PS1.GND"]]),
        {("HG003", UNSURE)},
    ),
    "led con salida sin tensión conocida": (
        circuit(
            supply(),
            gpio("U1", PinMode.OUTPUT, volts=None),
            led(),
            nets=[["U1.IO", "D1.A"], ["D1.K", "PS1.GND"]],
        ),
        {("HG003", FAULT)},
    ),
    "salida que absorbe la corriente del led": (
        circuit(
            supply(),
            gpio("U1", PinMode.OUTPUT),
            led(),
            nets=[["PS1.POS", "D1.A"], ["D1.K", "U1.IO"]],
        ),
        {("HG003", FAULT)},
    ),
    "led con pulsador y sin resistencia": (
        circuit(
            supply(),
            button(),
            led(),
            nets=[["PS1.POS", "S1.1"], ["S1.2", "D1.A"], ["D1.K", "PS1.GND"]],
        ),
        {("HG003", UNSURE)},
    ),
    "led con pulsador y resistencia": (
        circuit(
            supply(),
            button(),
            resistor("R1"),
            led(),
            nets=[
                ["PS1.POS", "S1.1"],
                ["S1.2", "R1.1"],
                ["R1.2", "D1.A"],
                ["D1.K", "PS1.GND"],
            ],
        ),
        set(),
    ),
    "resistencia puenteada": (
        circuit(
            supply(),
            resistor("R1"),
            led(),
            nets=[["PS1.POS", "R1.1", "R1.2", "D1.A"], ["D1.K", "PS1.GND"]],
        ),
        {("HG003", FAULT)},
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_rule_outcomes(name: str) -> None:
    subject, expected = CASES[name]

    result = assess(subject)

    assert outcomes(result) == expected
    if any(outcome == FAULT for _, outcome in expected):
        assert result.verdict is Verdict.FAULT
    elif expected:
        assert result.verdict is Verdict.INCONCLUSIVE
    else:
        assert result.verdict is Verdict.NO_FAULTS_DETECTED


def test_unknown_pin_on_supply_is_inconclusive() -> None:
    chip = Component("U1", ComponentKind.OTHER, (Pin("U1.X", PinRole.UNKNOWN),))

    result = assess(circuit(supply(), chip, nets=[["PS1.POS", "U1.X"]]))

    assert result.verdict is Verdict.INCONCLUSIVE
    assert "función del pin U1.X" in result.findings[0].missing


def test_fault_wins_over_inconclusive() -> None:
    subject = circuit(
        supply(),
        led(),
        input_pin(maximum=None),
        nets=[["PS1.POS", "D1.A", "U9.IN"], ["D1.K", "PS1.GND"]],
    )

    result = assess(subject)

    assert outcomes(result) == {("HG003", FAULT), ("HG002", UNSURE)}
    assert result.verdict is Verdict.FAULT


def test_finding_explains_values_and_pins() -> None:
    subject = circuit(gpio("U1", PinMode.OUTPUT), input_pin(), nets=[["U1.IO", "U9.IN"]])

    finding = assess(subject).findings[0]

    assert finding.outcome is Outcome.FAULT
    assert finding.pins == ("U1.IO", "U9.IN")
    assert finding.nets == ("N1",)
    assert [(v.pin, v.quantity, v.volts) for v in finding.values] == [
        ("U1.IO", "voltage_v", 5.0),
        ("U9.IN", "max_voltage_v", 3.6),
    ]


@pytest.mark.parametrize(
    "subject",
    [
        Circuit((), ()),
        circuit(supply(), nets=[]),
        circuit(resistor("R1"), led(), nets=[["R1.2", "D1.A"]]),
    ],
    ids=["vacío", "sin redes", "sin alimentación"],
)
def test_nothing_to_evaluate_is_inconclusive(subject: Circuit) -> None:
    result = assess(subject)

    assert result.verdict is Verdict.INCONCLUSIVE
    assert result.warnings


def test_doubts_on_the_same_net_are_reported_once() -> None:
    subject = circuit(
        supply(),
        input_pin("U8", maximum=None),
        input_pin(maximum=None),
        nets=[["PS1.POS", "U8.IN", "U9.IN"]],
    )

    findings = assess(subject).findings

    assert len(findings) == 1
    assert "U8.IN y U9.IN" in findings[0].message
    assert findings[0].missing == ("tensión máxima de U8.IN", "tensión máxima de U9.IN")


def test_joining_the_grounds_clears_the_doubt() -> None:
    parts = (supply(), supply("PS2"), resistor("R1"))
    nets = [["PS1.POS", "R1.1"], ["PS2.POS", "R1.2"], ["PS1.GND", "PS2.GND"]]

    assert assess(circuit(*parts, nets=nets)).verdict is Verdict.NO_FAULTS_DETECTED


def test_unconnected_pin_only_warns() -> None:
    subject = circuit(supply(), resistor("R1"), nets=[["PS1.POS", "R1.1"], ["R1.2"]])

    result = assess(subject)

    assert result.verdict is Verdict.NO_FAULTS_DETECTED
    assert [w for w in result.warnings if "R1.2" in w]
    assert [w for w in result.warnings if "PS1.GND" in w]


@pytest.mark.parametrize("name", CASES)
def test_order_does_not_change_result(name: str) -> None:
    subject, _ = CASES[name]
    expected = assess(subject)
    rng = random.Random(7)

    for _ in range(10):
        components = [
            Component(c.id, c.kind, tuple(rng.sample(c.pins, len(c.pins))), c.resistance_ohm)
            for c in subject.components
        ]
        nets = [Net(n.id, tuple(rng.sample(n.pin_refs, len(n.pin_refs)))) for n in subject.nets]
        rng.shuffle(components)
        rng.shuffle(nets)

        assert assess(Circuit(tuple(components), tuple(nets))) == expected
