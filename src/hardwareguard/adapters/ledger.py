"""Registro de gasto en SQLite."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from hardwareguard.application.budget import BudgetLimits, BudgetUnit, Cost, Spending

_SCHEMA = """
CREATE TABLE IF NOT EXISTS charges (
    id INTEGER PRIMARY KEY,
    session TEXT NOT NULL,
    month TEXT NOT NULL,
    tokens INTEGER NOT NULL CHECK (tokens >= 0),
    micro_usd INTEGER NOT NULL CHECK (micro_usd >= 0),
    settled INTEGER NOT NULL DEFAULT 0
) STRICT
"""


class SqliteLedger:
    """Una reserva que no llega a liquidarse sigue contando como gasto."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with self._transaction() as db:
            db.execute(_SCHEMA)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path, timeout=10, isolation_level=None)
        try:
            # IMMEDIATE impide que dos procesos comprueben el mismo saldo a la vez.
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def reserve(self, session: str, month: str, cost: Cost, limits: BudgetLimits) -> int | None:
        if limits.session == 0 or limits.month == 0:
            return None
        unit: BudgetUnit = limits.unit
        amount = cost.amount(unit)
        with self._transaction() as db:
            spent = _spending(db, session, month)
            if (
                spent.session.amount(unit) + amount > limits.session
                or spent.month.amount(unit) + amount > limits.month
            ):
                return None
            cursor = db.execute(
                "INSERT INTO charges (session, month, tokens, micro_usd) VALUES (?, ?, ?, ?)",
                (session, month, cost.tokens, cost.micro_usd),
            )
            return cursor.lastrowid

    def settle(self, reservation: int, actual: Cost) -> None:
        with self._transaction() as db:
            updated = db.execute(
                "UPDATE charges SET tokens = ?, micro_usd = ?, settled = 1 "
                "WHERE id = ? AND settled = 0",
                (actual.tokens, actual.micro_usd, reservation),
            ).rowcount
            if updated != 1:
                raise ValueError("la reserva no existe o ya se liquidó")

    def spending(self, session: str, month: str) -> Spending:
        with self._transaction() as db:
            return _spending(db, session, month)


def _spending(db: sqlite3.Connection, session: str, month: str) -> Spending:
    query = "SELECT COALESCE(SUM(tokens), 0), COALESCE(SUM(micro_usd), 0) FROM charges WHERE "
    in_session = db.execute(query + "session = ?", (session,)).fetchone()
    in_month = db.execute(query + "month = ?", (month,)).fetchone()
    return Spending(Cost(*in_session), Cost(*in_month))
