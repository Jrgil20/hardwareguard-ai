"""Presupuesto de llamadas a modelos. Sin tope definido no hay llamadas."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class BudgetUnit(StrEnum):
    TOKENS = "tokens"
    MICRO_USD = "micro_usd"


@dataclass(frozen=True, slots=True)
class Cost:
    """Costo en enteros: el dinero se cuenta en millonésimas de dólar."""

    tokens: int
    micro_usd: int

    def __post_init__(self) -> None:
        if self.tokens < 0 or self.micro_usd < 0:
            raise ValueError("el costo no puede ser negativo")

    def amount(self, unit: BudgetUnit) -> int:
        return self.tokens if unit is BudgetUnit.TOKENS else self.micro_usd


@dataclass(frozen=True, slots=True)
class BudgetLimits:
    unit: BudgetUnit = BudgetUnit.TOKENS
    session: int = 0
    month: int = 0

    def __post_init__(self) -> None:
        if self.session < 0 or self.month < 0:
            raise ValueError("el tope no puede ser negativo")


@dataclass(frozen=True, slots=True)
class Spending:
    session: Cost
    month: Cost


class Ledger(Protocol):
    """Registro de gasto. ``reserve`` debe comprobar y anotar en un solo paso."""

    def reserve(self, session: str, month: str, cost: Cost, limits: BudgetLimits) -> int | None:
        """Aparta el costo máximo. Devuelve ``None`` si no cabe en algún tope."""

    def settle(self, reservation: int, actual: Cost) -> None:
        """Sustituye la reserva por el costo real."""

    def spending(self, session: str, month: str) -> Spending:
        """Gasto anotado, incluidas las reservas sin liquidar."""
