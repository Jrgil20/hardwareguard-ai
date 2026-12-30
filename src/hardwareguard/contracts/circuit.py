"""Contrato de entrada: circuito en JSON, versión 1."""

from __future__ import annotations

import json
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from hardwareguard.domain.circuit import (
    Circuit,
    Component,
    ComponentKind,
    Net,
    Pin,
    PinMode,
    PinRole,
)

MAX_INPUT_BYTES = 1_000_000

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_+-]{1,64}$")]
PinRef = Annotated[str, Field(pattern=r"^[A-Za-z0-9_+-]{1,64}\.[A-Za-z0-9_+-]{1,64}$")]
PartNumber = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_+./-]{0,63}$")]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class InvalidCircuitError(ValueError):
    """La entrada no cumple el contrato."""


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class PinInput(_Contract):
    id: Identifier
    role: Literal["source", "ground", "gpio", "input", "passive", "anode", "cathode", "unknown"]
    voltage_v: Positive | None = None
    max_voltage_v: Positive | None = None
    mode: Literal["input", "output", "unknown"] | None = None

    @model_validator(mode="after")
    def _check_role_fields(self) -> Self:
        if self.role == "source" and self.voltage_v is None:
            raise ValueError("un pin source necesita voltage_v")
        if self.role not in {"source", "gpio"} and self.voltage_v is not None:
            raise ValueError("voltage_v solo se admite en pines source o gpio")
        if self.role != "gpio" and self.mode is not None:
            raise ValueError("mode solo se admite en pines gpio")
        return self


class ComponentInput(_Contract):
    id: Identifier
    kind: Literal["supply", "resistor", "led", "microcontroller", "npn", "diode", "coil", "other"]
    pins: Annotated[list[PinInput], Field(min_length=1)]
    resistance_ohm: Positive | None = None
    part: PartNumber | None = None

    @model_validator(mode="after")
    def _check_kind(self) -> Self:
        roles = sorted(pin.role for pin in self.pins)
        if self.kind == "resistor" and roles != ["passive", "passive"]:
            raise ValueError("una resistencia necesita exactamente dos pines passive")
        if self.kind == "led" and roles != ["anode", "cathode"]:
            raise ValueError("un LED necesita exactamente un pin anode y uno cathode")
        if self.kind == "diode" and roles != ["anode", "cathode"]:
            raise ValueError("un diodo necesita exactamente un pin anode y uno cathode")
        if self.kind == "coil" and roles != ["passive", "passive"]:
            raise ValueError("una bobina necesita exactamente dos pines passive")
        if self.kind == "npn" and (
            {pin.id for pin in self.pins} != {"B", "C", "E"} or set(roles) != {"passive"}
        ):
            raise ValueError("un transistor npn necesita los pines B, C y E, todos passive")
        if self.kind != "resistor" and self.resistance_ohm is not None:
            raise ValueError("resistance_ohm solo se admite en resistencias")
        return self


class NetInput(_Contract):
    id: Identifier
    pins: Annotated[list[PinRef], Field(min_length=1)]


class CircuitInput(_Contract):
    schema_version: Literal[1]
    components: list[ComponentInput]
    nets: list[NetInput]

    def to_domain(self) -> Circuit:
        return Circuit(
            components=tuple(_component(c) for c in self.components),
            nets=tuple(Net(id=n.id, pin_refs=tuple(n.pins)) for n in self.nets),
        )


def _component(component: ComponentInput) -> Component:
    return Component(
        id=component.id,
        kind=ComponentKind(component.kind),
        resistance_ohm=component.resistance_ohm,
        part=component.part,
        pins=tuple(
            Pin(
                ref=f"{component.id}.{pin.id}",
                role=PinRole(pin.role),
                voltage_v=pin.voltage_v,
                max_voltage_v=pin.max_voltage_v,
                mode=PinMode(pin.mode or "unknown"),
            )
            for pin in component.pins
        ),
    )


def parse_circuit(raw: bytes) -> Circuit:
    """Valida el JSON y lo convierte al dominio."""
    if len(raw) > MAX_INPUT_BYTES:
        raise InvalidCircuitError(f"el archivo supera {MAX_INPUT_BYTES} bytes")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_repeated_keys)
    except (ValueError, RecursionError) as error:
        raise InvalidCircuitError(f"JSON no válido: {error}") from error
    try:
        return CircuitInput.model_validate(data).to_domain()
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(str(part) for part in item['loc']) or 'raíz'}: {item['msg']}"
            for item in error.errors(include_input=False, include_url=False)
        )
        raise InvalidCircuitError(details) from error
    except ValueError as error:
        raise InvalidCircuitError(str(error)) from error


def _reject_repeated_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"clave repetida: {key}")
        result[key] = value
    return result


def dump_circuit(circuit: Circuit) -> dict[str, object]:
    """Circuito en el formato de entrada. Omite los datos desconocidos.

    Una fuente recién propuesta por la visión no tiene tensión: el resultado no
    será válido hasta que la persona la escriba.
    """
    return {
        "schema_version": 1,
        "components": [
            _without_none(
                id=c.id,
                kind=c.kind.value,
                part=c.part,
                resistance_ohm=c.resistance_ohm,
                pins=[
                    _without_none(
                        id=p.ref.partition(".")[2],
                        role=p.role.value,
                        voltage_v=p.voltage_v,
                        max_voltage_v=p.max_voltage_v,
                        mode=p.mode.value if p.role is PinRole.GPIO else None,
                    )
                    for p in c.pins
                ],
            )
            for c in circuit.components
        ],
        "nets": [{"id": n.id, "pins": list(n.pin_refs)} for n in circuit.nets],
    }


def _without_none(**values: object) -> dict[str, object]:
    return {key: value for key, value in values.items() if value is not None}
