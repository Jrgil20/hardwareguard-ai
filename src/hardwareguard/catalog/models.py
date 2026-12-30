"""Contrato de los archivos del catálogo. Sin cita completa, el archivo no carga."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]
Volts = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Rating = Literal["absolute_maximum", "operating"]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceDocument(_Contract):
    title: Text
    revision: Text
    url: Annotated[str, Field(pattern=r"^https://")]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    retrieved: date


class _Limit(_Contract):
    pins: Annotated[tuple[Text, ...], Field(min_length=1)]
    rating: Rating
    condition: Text
    page: Annotated[int, Field(ge=1)]
    section: Text
    quote: Text


class FixedLimit(_Limit):
    kind: Literal["fixed"]
    max_v: Volts


class RelativeLimit(_Limit):
    """Máximo que depende de la alimentación, como VCC + 0,5 V."""

    kind: Literal["relative"]
    supply_pin: Text
    offset_v: Annotated[float, Field(ge=0, allow_inf_nan=False)]


Limit = Annotated[FixedLimit | RelativeLimit, Field(discriminator="kind")]


class CatalogEntry(_Contract):
    schema_version: Literal[1]
    part: Text
    manufacturer: Text
    document: SourceDocument
    notes: tuple[Text, ...] = ()
    limits: Annotated[tuple[Limit, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _check_pins(self) -> Self:
        pins = [pin for limit in self.limits for pin in limit.pins]
        if len(pins) != len(set(pins)):
            raise ValueError("un pin tiene más de un límite")
        for limit in self.limits:
            if limit.kind == "relative" and limit.supply_pin not in pins:
                raise ValueError(f"supply_pin sin límite propio: {limit.supply_pin}")
        return self

    def limit_for(self, pin_id: str) -> FixedLimit | RelativeLimit | None:
        return next((limit for limit in self.limits if pin_id in limit.pins), None)
