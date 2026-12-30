"""Contrato de la respuesta de visión, versión 1.

No admite tensiones, límites ni modos de GPIO: una foto no los muestra y un
modelo no debe aportarlos.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from hardwareguard.application.proposal import Proposal, ProposedComponent, ProposedConnection
from hardwareguard.application.vision import VisionError
from hardwareguard.domain.circuit import Component, ComponentKind, Pin, PinRole

from .circuit import MAX_INPUT_BYTES, Identifier, PartNumber, PinRef

Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
_PINS = {"resistor": ["passive", "passive"], "led": ["anode", "cathode"]}


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _Pin(_Contract):
    id: Identifier
    role: Literal["source", "ground", "gpio", "input", "passive", "anode", "cathode", "unknown"]


class _Component(_Contract):
    id: Identifier
    kind: Literal["supply", "resistor", "led", "microcontroller", "other"]
    part: PartNumber | None = None
    pins: Annotated[list[_Pin], Field(min_length=1, max_length=200)]
    confidence: Confidence


class _Connection(_Contract):
    a: PinRef
    b: PinRef
    confidence: Confidence


class _Vision(_Contract):
    schema_version: Literal[1]
    components: Annotated[list[_Component], Field(max_length=200)]
    connections: Annotated[list[_Connection], Field(max_length=2000)]
    uncertain: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=50)] = []


def response_schema() -> dict[str, object]:
    """Esquema JSON que se pide al modelo."""
    return _Vision.model_json_schema()


def parse_proposal(raw: bytes) -> Proposal:
    if len(raw) > MAX_INPUT_BYTES:
        raise VisionError("la respuesta es demasiado grande")
    try:
        data = _Vision.model_validate_json(raw)
        for component in data.components:
            expected = _PINS.get(component.kind)
            if expected and sorted(pin.role for pin in component.pins) != expected:
                raise ValueError(f"pines no válidos en {component.id}")
        return Proposal(
            components=tuple(
                ProposedComponent(
                    Component(
                        id=c.id,
                        kind=ComponentKind(c.kind),
                        part=c.part,
                        pins=tuple(Pin(f"{c.id}.{p.id}", PinRole(p.role)) for p in c.pins),
                    ),
                    c.confidence,
                )
                for c in data.components
            ),
            connections=tuple(ProposedConnection(c.a, c.b, c.confidence) for c in data.connections),
            uncertain=tuple(data.uncertain),
        )
    except ValidationError as error:
        raise VisionError(f"respuesta no válida: {error.error_count()} errores") from error
    except ValueError as error:
        raise VisionError(f"respuesta no válida: {error}") from error
