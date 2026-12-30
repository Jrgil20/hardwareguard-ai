"""Sesión de cámara: decide cuándo revisar y cuánto gastar."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from hardwareguard.domain.circuit import Circuit

from .budget import BudgetLimits, Cost, Ledger, Spending
from .observation import ChangeDetector, Frame
from .proposal import Proposal
from .vision import (
    AuditLog,
    Framing,
    SanitizationError,
    SanitizedImage,
    Sanitizer,
    VisionError,
    VisionProvider,
)


class ConsumptionMode(StrEnum):
    MANUAL = "manual"
    STAGED = "staged"
    CONTINUOUS = "continuous"


class SessionStatus(StrEnum):
    WATCHING = "watching"
    MOVING = "moving"
    BLURRY = "blurry"
    PENDING = "pending"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONSENT_REQUIRED = "consent_required"
    BUDGET_BLOCKED = "budget_blocked"
    SANITIZATION_FAILED = "sanitization_failed"
    AUDIT_FAILED = "audit_failed"
    PROVIDER_FAILED = "provider_failed"
    REVIEWED = "reviewed"


@dataclass(frozen=True, slots=True)
class SessionServices:
    detector: ChangeDetector
    sanitizer: Sanitizer
    provider: VisionProvider
    ledger: Ledger
    audit: AuditLog
    clock: Callable[[], datetime]


def month_of(moment: datetime) -> str:
    return moment.strftime("%Y-%m")


class ReviewSession:
    def __init__(
        self, id_: str, mode: ConsumptionMode, limits: BudgetLimits, services: SessionServices
    ) -> None:
        self.id = id_
        self.mode = mode
        self.limits = limits
        self.pending: Proposal | None = None
        self.last_review: datetime | None = None
        self.changed_since_review = True
        self.last_error: str | None = None
        self._services = services
        self._framing: Framing | None = None
        self._requested = False
        # Tras un fallo no se reintenta solo: cada intento puede costar dinero.
        self._paused = False

    @property
    def authorized(self) -> bool:
        return self._framing is not None

    @property
    def spending(self) -> Spending:
        return self._services.ledger.spending(self.id, self._month())

    def preview(self, frame: Frame, framing: Framing) -> SanitizedImage:
        """Imagen exacta que se enviaría. No sale del equipo."""
        return self._services.sanitizer.prepare(frame, framing)

    def authorize(self, frame: Frame, framing: Framing) -> None:
        """La persona vio la imagen sanitizada y permite este encuadre."""
        self._services.detector.mark_framed(frame)
        self._framing = framing
        self._paused = False

    def revoke(self) -> None:
        """La imagen puede venir de otra cámara: hay que volver a autorizarla."""
        self._framing = None

    def request_review(self) -> None:
        """Pedido expreso: botón, fin de una etapa o antes de energizar."""
        self._requested = True
        self._paused = False

    def resolve_pending(self) -> None:
        self.pending = None

    def step(self, frame: Frame, known: Circuit) -> SessionStatus:
        seen = self._services.detector.observe(frame)
        self.changed_since_review = seen.changed
        if not (seen.changed or self._requested):
            return self._idle(SessionStatus.WATCHING)
        if not seen.stable:
            return self._idle(SessionStatus.MOVING)
        if not seen.sharp:
            return self._idle(SessionStatus.BLURRY)
        if seen.reframed:
            self._framing = None
        if self.pending is not None:
            return SessionStatus.AWAITING_CONFIRMATION
        automatic = self.mode is ConsumptionMode.CONTINUOUS and not self._paused
        if not (self._requested or automatic):
            return SessionStatus.PENDING
        if self._framing is None:
            return SessionStatus.CONSENT_REQUIRED
        return self._review(frame, self._framing, known)

    def _idle(self, status: SessionStatus) -> SessionStatus:
        return status if self.pending is None else SessionStatus.AWAITING_CONFIRMATION

    def _review(self, frame: Frame, framing: Framing, known: Circuit) -> SessionStatus:
        services = self._services
        self._requested = False
        self._paused = True
        self.last_error = None
        try:
            image = services.sanitizer.prepare(frame, framing)
        except SanitizationError as error:
            self.last_error = str(error)
            return SessionStatus.SANITIZATION_FAILED

        reserved = services.provider.max_cost(image)
        reservation = services.ledger.reserve(self.id, self._month(), reserved, self.limits)
        if reservation is None:
            return SessionStatus.BUDGET_BLOCKED
        try:
            services.audit.record(
                time=services.clock(), session=self.id, provider=services.provider.name, image=image
            )
        except OSError:
            # Sin registro no hay envío, así que tampoco hay gasto.
            services.ledger.settle(reservation, Cost(0, 0))
            return SessionStatus.AUDIT_FAILED
        try:
            result = services.provider.propose(image, known)
        except VisionError as error:
            self.last_error = str(error)
            # El proveedor pudo cobrar aunque fallara: se cuenta el máximo.
            services.ledger.settle(reservation, reserved)
            return SessionStatus.PROVIDER_FAILED

        services.ledger.settle(reservation, result.cost)
        services.detector.mark_reviewed(frame)
        self.pending = result.proposal
        self.last_review = services.clock()
        self.changed_since_review = False
        self._paused = False
        return SessionStatus.REVIEWED

    def _month(self) -> str:
        return month_of(self._services.clock())
