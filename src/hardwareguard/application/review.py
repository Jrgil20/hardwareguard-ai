"""Revisión de un circuito con los límites del catálogo."""

from __future__ import annotations

from dataclasses import dataclass, replace

from hardwareguard.catalog import Catalog, CatalogEntry
from hardwareguard.domain.assessment import assess
from hardwareguard.domain.circuit import Circuit, Component, Pin, PinRole
from hardwareguard.domain.findings import Assessment


@dataclass(frozen=True, slots=True)
class Citation:
    """Origen de un límite usado en la revisión."""

    pin: str
    max_voltage_v: float
    calculation: str
    rating: str
    condition: str
    document: str
    revision: str
    page: int
    section: str
    url: str


@dataclass(frozen=True, slots=True)
class Review:
    assessment: Assessment
    citations: tuple[Citation, ...]
    notices: tuple[str, ...]


def review_circuit(circuit: Circuit, catalog: Catalog) -> Review:
    citations: list[Citation] = []
    notices: list[str] = []
    components = tuple(
        _with_limits(circuit, component, catalog, citations, notices)
        for component in circuit.components
    )
    assessment = assess(Circuit(components, circuit.nets))
    return Review(
        assessment,
        tuple(sorted(citations, key=lambda c: c.pin)),
        tuple(dict.fromkeys(notices)),
    )


def _with_limits(
    circuit: Circuit,
    component: Component,
    catalog: Catalog,
    citations: list[Citation],
    notices: list[str],
) -> Component:
    if component.part is None:
        return component
    entry = catalog.find(component.part)
    if entry is None:
        notices.append(f"{component.id}: {component.part} no está en el catálogo.")
        return component
    notices.extend(f"{component.id} ({entry.part}): {note}" for note in entry.notes)

    pins = []
    for pin in component.pins:
        citation = _resolve(circuit, component, pin, entry, notices)
        if citation is None:
            pins.append(pin)
            continue
        citations.append(citation)
        pins.append(replace(pin, max_voltage_v=_strictest(pin, citation, notices)))
    return replace(component, pins=tuple(pins))


def _resolve(
    circuit: Circuit, component: Component, pin: Pin, entry: CatalogEntry, notices: list[str]
) -> Citation | None:
    if pin.role in {PinRole.GROUND, PinRole.SOURCE} or circuit.net_of(pin.ref) is None:
        return None
    limit = entry.limit_for(_pin_id(pin))
    if limit is None:
        notices.append(f"{pin.ref} no tiene límite en el catálogo de {entry.part}.")
        return None

    if limit.kind == "fixed":
        maximum = limit.max_v
        calculation = f"{maximum:g} V"
    else:
        supply_ref = f"{component.id}.{limit.supply_pin}"
        supply = _supply_voltage(circuit, supply_ref)
        if supply is None:
            notices.append(
                f"El máximo de {pin.ref} depende de {supply_ref}, cuya tensión no se conoce."
            )
            return None
        # Redondear evita que 3,3 + 0,3 quede por debajo de 3,6 en coma flotante.
        maximum = round(supply + limit.offset_v, 6)
        calculation = f"{supply_ref} ({supply:g} V) + {limit.offset_v:g} V = {maximum:g} V"

    return Citation(
        pin=pin.ref,
        max_voltage_v=maximum,
        calculation=calculation,
        rating=limit.rating,
        condition=limit.condition,
        document=entry.document.title,
        revision=entry.document.revision,
        page=limit.page,
        section=limit.section,
        url=entry.document.url,
    )


def _supply_voltage(circuit: Circuit, pin_ref: str) -> float | None:
    net = circuit.net_of(pin_ref)
    if net is None:
        return None
    pins = circuit.pins_in(net)
    voltages = {p.voltage_v for p in pins if p.role is PinRole.SOURCE}
    if len(voltages) != 1 or any(p.role in {PinRole.GROUND, PinRole.UNKNOWN} for p in pins):
        return None
    return voltages.pop()


def _strictest(pin: Pin, citation: Citation, notices: list[str]) -> float:
    if pin.max_voltage_v is None or pin.max_voltage_v == citation.max_voltage_v:
        return citation.max_voltage_v
    chosen = min(pin.max_voltage_v, citation.max_voltage_v)
    notices.append(
        f"{pin.ref}: el circuito declara {pin.max_voltage_v:g} V y el catálogo "
        f"{citation.max_voltage_v:g} V; se usa el menor, {chosen:g} V."
    )
    return chosen


def _pin_id(pin: Pin) -> str:
    return pin.ref.partition(".")[2]
