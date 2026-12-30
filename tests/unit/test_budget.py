"""Ninguna llamada sin presupuesto."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from hardwareguard.adapters.ledger import SqliteLedger
from hardwareguard.application.budget import BudgetLimits, BudgetUnit, Cost

COST = Cost(tokens=1000, micro_usd=500)


@pytest.fixture
def ledger(tmp_path: Path) -> SqliteLedger:
    return SqliteLedger(tmp_path / "data" / "budget.db")


@pytest.mark.parametrize(
    "limits",
    [BudgetLimits(), BudgetLimits(session=10_000), BudgetLimits(month=10_000)],
    ids=["sin topes", "sin tope mensual", "sin tope de sesión"],
)
def test_undefined_limit_blocks_even_free_calls(ledger: SqliteLedger, limits: BudgetLimits) -> None:
    assert ledger.reserve("s", "2026-12", COST, limits) is None
    assert ledger.reserve("s", "2026-12", Cost(0, 0), limits) is None


def test_exact_limit_fits_and_next_call_does_not(ledger: SqliteLedger) -> None:
    limits = BudgetLimits(session=2000, month=9000)

    results = [ledger.reserve("s", "2026-12", COST, limits) for _ in range(3)]

    assert [r is not None for r in results] == [True, True, False]
    assert ledger.spending("s", "2026-12").session.tokens == 2000


def test_month_limit_covers_all_sessions(ledger: SqliteLedger) -> None:
    limits = BudgetLimits(session=5000, month=1500)

    assert ledger.reserve("a", "2026-12", COST, limits) is not None
    assert ledger.reserve("b", "2026-12", COST, limits) is None
    assert ledger.reserve("b", "2027-01", COST, limits) is not None


def test_money_limit(ledger: SqliteLedger) -> None:
    limits = BudgetLimits(BudgetUnit.MICRO_USD, session=500, month=500)

    assert ledger.reserve("s", "2026-12", COST, limits) is not None
    assert ledger.reserve("s", "2026-12", COST, limits) is None


def test_settling_returns_unused_budget(ledger: SqliteLedger) -> None:
    limits = BudgetLimits(session=1200, month=1200)
    reservation = ledger.reserve("s", "2026-12", COST, limits)
    assert reservation is not None

    ledger.settle(reservation, Cost(tokens=200, micro_usd=100))

    assert ledger.reserve("s", "2026-12", COST, limits) is not None
    with pytest.raises(ValueError, match="liquidó"):
        ledger.settle(reservation, COST)


def test_unsettled_reservation_survives_restart(ledger: SqliteLedger, tmp_path: Path) -> None:
    ledger.reserve("s", "2026-12", COST, BudgetLimits(session=1000, month=1000))

    reopened = SqliteLedger(tmp_path / "data" / "budget.db")

    assert reopened.spending("s", "2026-12").month.tokens == 1000


def test_concurrent_reservations_never_exceed_the_limit(ledger: SqliteLedger) -> None:
    limits = BudgetLimits(session=5000, month=5000)

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: ledger.reserve("s", "2026-12", COST, limits), range(20)))

    assert sum(r is not None for r in results) == 5


def test_negative_values_are_rejected() -> None:
    with pytest.raises(ValueError):
        Cost(-1, 0)
    with pytest.raises(ValueError):
        BudgetLimits(session=-1)
