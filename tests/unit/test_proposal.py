"""La propuesta de visión solo cambia el circuito con el permiso de la persona."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from hardwareguard.application.proposal import (
    Proposal,
    ProposedComponent,
    ProposedConnection,
    compare,
    confirm,
)
from hardwareguard.application.vision import VisionError
from hardwareguard.contracts.circuit import dump_circuit, parse_circuit
from hardwareguard.contracts.vision import parse_proposal
from hardwareguard.domain.circuit import Circuit, Component, ComponentKind, Net, Pin, PinRole

SUPPLY = Component(
    "PS1",
    ComponentKind.SUPPLY,
    (Pin("PS1.POS", PinRole.SOURCE), Pin("PS1.GND", PinRole.GROUND)),
)
LED = Component("D1", ComponentKind.LED, (Pin("D1.A", PinRole.ANODE), Pin("D1.K", PinRole.CATHODE)))
RESISTOR = Component(
    "R1",
    ComponentKind.RESISTOR,
    (Pin("R1.1", PinRole.PASSIVE), Pin("R1.2", PinRole.PASSIVE)),
)
EMPTY = Circuit((), ())


def proposal(components: list[Component], links: list[tuple[str, str]]) -> Proposal:
    return Proposal(
        tuple(ProposedComponent(c, 0.9) for c in components),
        tuple(ProposedConnection(a, b, 0.9) for a, b in links),
    )


def accept_all(seen: Proposal, known: Circuit) -> Circuit:
    accepted = {change.id for change in compare(seen, known)}
    return confirm(seen, known, accepted=accepted, rejected=set())


def nets(circuit: Circuit) -> set[frozenset[str]]:
    return {frozenset(net.pin_refs) for net in circuit.nets}


DIRECT = proposal([SUPPLY, LED], [("PS1.POS", "D1.A"), ("D1.K", "PS1.GND")])
WITH_RESISTOR = proposal(
    [SUPPLY, LED, RESISTOR], [("PS1.POS", "R1.1"), ("R1.2", "D1.A"), ("D1.K", "PS1.GND")]
)


def confirmed() -> Circuit:
    circuit = accept_all(DIRECT, EMPTY)
    source = replace(SUPPLY.pins[0], voltage_v=5.0)
    supply = replace(SUPPLY, pins=(source, SUPPLY.pins[1]))
    return replace(circuit, components=(supply, LED))


def test_same_proposal_has_no_changes() -> None:
    assert compare(DIRECT, confirmed()) == ()


def test_inserting_a_resistor_splits_the_net_and_keeps_the_voltage() -> None:
    circuit = accept_all(WITH_RESISTOR, confirmed())

    assert nets(circuit) == {
        frozenset({"PS1.POS", "R1.1"}),
        frozenset({"R1.2", "D1.A"}),
        frozenset({"D1.K", "PS1.GND"}),
    }
    assert parse_circuit(json.dumps(dump_circuit(circuit)).encode()) == circuit


def test_rejecting_everything_changes_nothing() -> None:
    known = confirmed()
    rejected = {change.id for change in compare(WITH_RESISTOR, known)}

    assert nets(confirm(WITH_RESISTOR, known, accepted=set(), rejected=rejected)) == nets(known)


def test_every_change_needs_one_decision() -> None:
    ids = {change.id for change in compare(DIRECT, EMPTY)}

    for accepted, rejected in [(set(), set()), (ids, ids), (ids | {"otro"}, set())]:
        with pytest.raises(ValueError):
            confirm(DIRECT, EMPTY, accepted=accepted, rejected=rejected)


def test_connection_to_a_rejected_component_is_refused() -> None:
    ids = {change.id for change in compare(DIRECT, EMPTY)}

    with pytest.raises(ValueError, match="rechazado"):
        confirm(DIRECT, EMPTY, accepted=ids - {"component:D1"}, rejected={"component:D1"})


def test_removed_component_leaves_no_loose_references() -> None:
    circuit = accept_all(proposal([SUPPLY], []), confirmed())

    assert [c.id for c in circuit.components] == ["PS1"]
    assert nets(circuit) == {frozenset({"PS1.POS"}), frozenset({"PS1.GND"})}


def test_unseen_pin_is_not_reported_as_disconnected() -> None:
    chip = Component("U1", ComponentKind.OTHER, (Pin("U1.A", PinRole.INPUT),))
    known = confirmed()
    first = known.net_of("PS1.POS")
    assert first is not None
    known = Circuit(
        (*known.components, chip),
        tuple(Net(n.id, (*n.pin_refs, "U1.A")) if n == first else n for n in known.nets),
    )

    assert [change.id for change in compare(DIRECT, known)] == ["removed:U1"]


def answer(**changes: object) -> bytes:
    pins = [{"id": "A", "role": "anode"}, {"id": "K", "role": "cathode"}]
    data = {
        "schema_version": 1,
        "components": [{"id": "D1", "kind": "led", "confidence": 0.9, "pins": pins}],
        "connections": [],
    }
    return json.dumps(data | changes).encode()


def test_valid_answer() -> None:
    assert parse_proposal(answer()).components[0].component == LED


@pytest.mark.parametrize(
    "raw",
    [
        b"no es json",
        answer(verdict="no_faults_detected"),
        answer(connections=[{"a": "D1.A", "b": "X9.1", "confidence": 1}]),
        answer(connections=[{"a": "D1.A", "b": "D1.A", "confidence": 1}]),
        answer(connections=[{"a": "D1.A", "b": "D1.K", "confidence": 1.5}]),
        answer(
            components=[
                {
                    "id": "PS1",
                    "kind": "supply",
                    "confidence": 1,
                    "pins": [{"id": "POS", "role": "source", "voltage_v": 5}],
                }
            ]
        ),
        answer(
            components=[
                {
                    "id": "D1",
                    "kind": "led",
                    "confidence": 1,
                    "pins": [{"id": "A", "role": "anode"}],
                }
            ]
        ),
    ],
    ids=["texto", "veredicto", "pin ajeno", "consigo mismo", "confianza", "tensión", "LED roto"],
)
def test_answers_outside_the_contract_are_rejected(raw: bytes) -> None:
    with pytest.raises(VisionError):
        parse_proposal(raw)
