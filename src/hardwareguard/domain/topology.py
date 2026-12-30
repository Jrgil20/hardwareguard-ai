"""Recorrido de redes a través de componentes."""

from __future__ import annotations

from collections import deque
from collections.abc import Set

from .circuit import Circuit, Component, ComponentKind, PinRole

# Las entradas y los GPIO no se tratan como un camino entre pines de un chip.
_CONDUCTIVE_ROLES = {PinRole.PASSIVE, PinRole.ANODE, PinRole.CATHODE, PinRole.UNKNOWN}
_FIXED_ROLES = {PinRole.SOURCE, PinRole.GROUND}


def has_fixed_voltage(circuit: Circuit, net_id: str) -> bool:
    return any(pin.role in _FIXED_ROLES for pin in circuit.pins_in(net_id))


def _joined_nets(circuit: Circuit, component: Component) -> list[set[str]]:
    """Redes entre las que puede pasar corriente dentro del componente."""
    nets = {
        pin.ref.rpartition(".")[2]: net
        for pin in component.pins
        if pin.role in _CONDUCTIVE_ROLES and (net := circuit.net_of(pin.ref)) is not None
    }
    if component.kind is ComponentKind.NPN:
        # Base y colector solo se comunican a través del emisor.
        return [{nets[pin] for pin in pair if pin in nets} for pair in ("BE", "CE")]
    return [set(nets.values())]


def reachable_nets(
    circuit: Circuit,
    start: str,
    *,
    skip_kinds: Set[ComponentKind] = frozenset(),
    skip_components: Set[str] = frozenset(),
) -> frozenset[str]:
    """Redes alcanzables desde ``start`` cruzando al menos un componente.

    El recorrido no continúa más allá de una fuente o tierra, porque esas redes
    tienen una tensión fija.
    """
    neighbors: dict[str, set[str]] = {net.id: set() for net in circuit.nets}
    for component in circuit.components:
        if component.kind in skip_kinds or component.id in skip_components:
            continue
        for nets in _joined_nets(circuit, component):
            for net in nets:
                neighbors[net] |= nets - {net}

    visited = {start}
    queue = deque([start])
    while queue:
        net = queue.popleft()
        if has_fixed_voltage(circuit, net):
            continue
        for neighbor in neighbors[net] - visited:
            visited.add(neighbor)
            queue.append(neighbor)
    return frozenset(visited - {start})
