"""Modelo eléctrico del circuito: componentes, pines y redes."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum


class ComponentKind(StrEnum):
    SUPPLY = "supply"
    RESISTOR = "resistor"
    LED = "led"
    MICROCONTROLLER = "microcontroller"
    NPN = "npn"
    DIODE = "diode"
    COIL = "coil"
    OTHER = "other"


class PinRole(StrEnum):
    SOURCE = "source"
    GROUND = "ground"
    GPIO = "gpio"
    INPUT = "input"
    PASSIVE = "passive"
    ANODE = "anode"
    CATHODE = "cathode"
    UNKNOWN = "unknown"


class PinMode(StrEnum):
    INPUT = "input"
    OUTPUT = "output"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Pin:
    ref: str
    role: PinRole
    voltage_v: float | None = None
    max_voltage_v: float | None = None
    mode: PinMode = PinMode.UNKNOWN

    @property
    def is_output(self) -> bool:
        return self.role is PinRole.GPIO and self.mode is PinMode.OUTPUT

    @property
    def is_undefined_gpio(self) -> bool:
        return self.role is PinRole.GPIO and self.mode is PinMode.UNKNOWN


@dataclass(frozen=True, slots=True)
class Component:
    id: str
    kind: ComponentKind
    pins: tuple[Pin, ...]
    resistance_ohm: float | None = None
    part: str | None = None


@dataclass(frozen=True, slots=True)
class Net:
    id: str
    pin_refs: tuple[str, ...]


@dataclass(frozen=True)
class Circuit:
    """Circuito coherente. Rechaza referencias inexistentes o repetidas."""

    components: tuple[Component, ...]
    nets: tuple[Net, ...]
    _pins: dict[str, Pin] = field(init=False, repr=False, compare=False)
    _net_by_pin: dict[str, str] = field(init=False, repr=False, compare=False)
    _pins_by_net: dict[str, tuple[Pin, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Ordenar aquí hace que el resultado no dependa del orden de entrada.
        components = tuple(sorted(self.components, key=lambda c: c.id))
        nets = tuple(sorted(self.nets, key=lambda n: n.id))
        _reject_duplicates("componente", [c.id for c in components])
        _reject_duplicates("red", [n.id for n in nets])
        all_pins = [pin for component in components for pin in component.pins]
        _reject_duplicates("pin", [p.ref for p in all_pins])

        pins = {pin.ref: pin for pin in all_pins}
        net_by_pin: dict[str, str] = {}
        for net in nets:
            for ref in net.pin_refs:
                if ref not in pins:
                    raise ValueError(f"la red {net.id} usa un pin inexistente: {ref}")
                if ref in net_by_pin:
                    raise ValueError(f"el pin {ref} aparece más de una vez en las redes")
                net_by_pin[ref] = net.id

        object.__setattr__(self, "components", components)
        object.__setattr__(self, "nets", nets)
        object.__setattr__(self, "_pins", pins)
        object.__setattr__(self, "_net_by_pin", net_by_pin)
        object.__setattr__(
            self,
            "_pins_by_net",
            {net.id: tuple(pins[ref] for ref in sorted(net.pin_refs)) for net in nets},
        )

    def all_pins(self) -> Iterator[Pin]:
        return iter(self._pins.values())

    def pins_in(self, net_id: str) -> tuple[Pin, ...]:
        return self._pins_by_net[net_id]

    def net_of(self, pin_ref: str) -> str | None:
        return self._net_by_pin.get(pin_ref)


def _reject_duplicates(label: str, values: list[str]) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"identificador de {label} repetido: {value}")
        seen.add(value)
