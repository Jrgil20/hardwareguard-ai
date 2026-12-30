"""Propuesta de la visión y su confirmación por la persona."""

from __future__ import annotations

from collections.abc import Iterable, Set
from dataclasses import dataclass, replace
from enum import StrEnum

from hardwareguard.domain.circuit import Circuit, Component, ComponentKind, Net, Pin

_KINDS = {
    ComponentKind.SUPPLY: "fuente",
    ComponentKind.RESISTOR: "resistencia",
    ComponentKind.LED: "LED",
    ComponentKind.MICROCONTROLLER: "microcontrolador",
    ComponentKind.NPN: "transistor NPN",
    ComponentKind.DIODE: "diodo",
    ComponentKind.COIL: "bobina",
    ComponentKind.OTHER: "otro",
}


@dataclass(frozen=True, slots=True)
class ProposedComponent:
    component: Component
    confidence: float


@dataclass(frozen=True, slots=True)
class ProposedConnection:
    a: str
    b: str
    confidence: float


@dataclass(frozen=True, slots=True)
class Proposal:
    """Lo que un modelo cree ver. No contiene tensiones ni límites."""

    components: tuple[ProposedComponent, ...]
    connections: tuple[ProposedConnection, ...]
    uncertain: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        pins: set[str] = set()
        ids: set[str] = set()
        for item in self.components:
            if item.component.id in ids:
                raise ValueError(f"componente repetido: {item.component.id}")
            ids.add(item.component.id)
            for pin in item.component.pins:
                if pin.ref in pins:
                    raise ValueError(f"pin repetido: {pin.ref}")
                pins.add(pin.ref)
        for connection in self.connections:
            if connection.a == connection.b or not {connection.a, connection.b} <= pins:
                raise ValueError(f"conexión no válida: {connection.a} - {connection.b}")


class ChangeKind(StrEnum):
    COMPONENT_ADDED = "component_added"
    COMPONENT_CHANGED = "component_changed"
    COMPONENT_REMOVED = "component_removed"
    CONNECTION_ADDED = "connection_added"
    CONNECTION_REMOVED = "connection_removed"


@dataclass(frozen=True, slots=True)
class Change:
    id: str
    kind: ChangeKind
    description: str
    confidence: float | None = None


def compare(proposal: Proposal, confirmed: Circuit) -> tuple[Change, ...]:
    """Diferencias que la persona debe aceptar o rechazar, una por una."""
    known = {c.id: c for c in confirmed.components}
    seen = {item.component.id: item for item in proposal.components}
    changes: list[Change] = []

    for id_ in sorted(known.keys() - seen.keys()):
        changes.append(
            Change(f"removed:{id_}", ChangeKind.COMPONENT_REMOVED, f"{id_} ya no aparece")
        )
    for net, groups in _splits(proposal, confirmed):
        text = " | ".join(", ".join(sorted(group)) for group in groups)
        changes.append(
            Change(
                f"split:{net.id}",
                ChangeKind.CONNECTION_REMOVED,
                f"La red {net.id} parece separada: {text}",
            )
        )
    for id_, item in sorted(seen.items()):
        pins = ", ".join(pin.ref.partition(".")[2] for pin in item.component.pins)
        if id_ not in known:
            kind, text = ChangeKind.COMPONENT_ADDED, f"Componente nuevo: {id_}"
        elif _differs(item.component, known[id_]):
            kind, text = ChangeKind.COMPONENT_CHANGED, f"{id_} parece distinto"
        else:
            continue
        description = f"{text} ({_KINDS[item.component.kind]}, pines {pins})"
        changes.append(Change(f"component:{id_}", kind, description, item.confidence))

    for connection in _unique(proposal.connections):
        nets = (confirmed.net_of(connection.a), confirmed.net_of(connection.b))
        if nets[0] is not None and nets[0] == nets[1]:
            continue
        changes.append(
            Change(
                _connection_id(connection),
                ChangeKind.CONNECTION_ADDED,
                f"Conexión nueva: {connection.a} con {connection.b}",
                connection.confidence,
            )
        )
    return tuple(changes)


def confirm(
    proposal: Proposal, confirmed: Circuit, *, accepted: Set[str], rejected: Set[str]
) -> Circuit:
    """Aplica solo lo aceptado. Exige una decisión sobre cada cambio."""
    changes = {change.id for change in compare(proposal, confirmed)}
    if accepted & rejected:
        raise ValueError("un cambio no puede aceptarse y rechazarse a la vez")
    if accepted | rejected != changes:
        raise ValueError("falta decidir algún cambio, o la propuesta ya no corresponde al circuito")

    components = {c.id: c for c in confirmed.components}
    nets = {net.id: set(net.pin_refs) for net in confirmed.nets}

    for net, groups in _splits(proposal, confirmed):
        if f"split:{net.id}" not in accepted:
            continue
        for group in groups[1:]:
            nets[net.id] -= group
            nets[_free_id(nets)] = set(group)

    for id_ in list(components):
        if f"removed:{id_}" in accepted:
            refs = {pin.ref for pin in components.pop(id_).pins}
            for pins in nets.values():
                pins -= refs
    for item in proposal.components:
        id_ = item.component.id
        if f"component:{id_}" in accepted:
            previous = components.get(id_)
            components[id_] = _merge(item.component, previous)
            if previous is not None:
                gone = {p.ref for p in previous.pins} - {p.ref for p in components[id_].pins}
                for pins in nets.values():
                    pins -= gone

    available = {pin.ref for component in components.values() for pin in component.pins}
    for connection in _unique(proposal.connections):
        if _connection_id(connection) not in accepted:
            continue
        if not {connection.a, connection.b} <= available:
            raise ValueError(
                f"la conexión {connection.a} con {connection.b} necesita un componente rechazado"
            )
        _join(nets, connection.a, connection.b)

    return Circuit(
        tuple(components.values()),
        tuple(Net(id_, tuple(sorted(pins))) for id_, pins in nets.items() if pins),
    )


def _splits(proposal: Proposal, confirmed: Circuit) -> list[tuple[Net, list[set[str]]]]:
    """Redes confirmadas cuyos pines visibles ya no aparecen unidos."""
    visible = {pin.ref for item in proposal.components for pin in item.component.pins}
    groups: dict[str, set[str]] = {ref: {ref} for ref in visible}
    for connection in proposal.connections:
        merged = groups[connection.a] | groups[connection.b]
        for ref in merged:
            groups[ref] = merged

    result = []
    for net in confirmed.nets:
        # Un pin que la cámara no ve no demuestra que se haya desconectado.
        pins = visible.intersection(net.pin_refs)
        parts = {frozenset(groups[ref] & pins) for ref in pins}
        if len(parts) > 1:
            ordered = sorted(parts, key=lambda part: (-len(part), sorted(part)))
            result.append((net, [set(part) for part in ordered]))
    return result


def _differs(proposed: Component, known: Component) -> bool:
    roles = {pin.ref: pin.role for pin in known.pins}
    return (
        proposed.kind is not known.kind
        or (proposed.part is not None and proposed.part != known.part)
        or any(roles.get(pin.ref) is not pin.role for pin in proposed.pins)
    )


def _merge(proposed: Component, known: Component | None) -> Component:
    """Conserva los datos que escribió la persona y que una foto no muestra."""
    if known is None or known.kind is not proposed.kind:
        return proposed
    previous: dict[str, Pin] = {pin.ref: pin for pin in known.pins}
    pins = {
        pin.ref: previous[pin.ref]
        if pin.ref in previous and previous[pin.ref].role is pin.role
        else pin
        for pin in proposed.pins
    }
    return replace(
        known,
        part=proposed.part or known.part,
        pins=tuple({**previous, **pins}.values()),
    )


def _join(nets: dict[str, set[str]], a: str, b: str) -> None:
    owners = [id_ for id_, pins in nets.items() if a in pins or b in pins]
    target = owners[0] if owners else _free_id(nets)
    merged = {a, b}.union(*(nets[id_] for id_ in owners))
    for id_ in owners:
        del nets[id_]
    nets[target] = merged


def _free_id(nets: dict[str, set[str]]) -> str:
    number = 1
    while f"N{number}" in nets:
        number += 1
    return f"N{number}"


def _connection_id(connection: ProposedConnection) -> str:
    return "connection:" + "~".join(sorted((connection.a, connection.b)))


def _unique(connections: Iterable[ProposedConnection]) -> list[ProposedConnection]:
    found: dict[str, ProposedConnection] = {}
    for connection in connections:
        found.setdefault(_connection_id(connection), connection)
    return [found[key] for key in sorted(found)]
