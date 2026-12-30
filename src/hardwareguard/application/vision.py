"""Puertos para enviar una imagen a un modelo de visión."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from hardwareguard.domain.circuit import Circuit

from .budget import Cost
from .observation import Frame
from .proposal import Proposal


class SanitizationError(RuntimeError):
    """No se pudo limpiar la imagen; no debe enviarse."""


class VisionError(RuntimeError):
    """El proveedor falló o devolvió una respuesta que no cumple el contrato."""


@dataclass(frozen=True, slots=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if min(self.x, self.y) < 0 or min(self.width, self.height) < 1:
            raise ValueError("rectángulo no válido")


@dataclass(frozen=True, slots=True)
class Framing:
    """Zona que la persona permite enviar y partes que deben taparse."""

    roi: Rect
    masks: tuple[Rect, ...] = ()


@dataclass(frozen=True, slots=True)
class SanitizedImage:
    data: bytes
    media_type: str
    sha256: str
    width: int
    height: int
    masked_words: int


@dataclass(frozen=True, slots=True)
class VisionResult:
    proposal: Proposal
    cost: Cost


class Sanitizer(Protocol):
    def prepare(self, frame: Frame, framing: Framing) -> SanitizedImage: ...


class VisionProvider(Protocol):
    @property
    def name(self) -> str: ...

    def max_cost(self, image: SanitizedImage) -> Cost:
        """Costo máximo posible, incluido el tope de tokens de la respuesta."""

    def propose(self, image: SanitizedImage, known: Circuit) -> VisionResult:
        """Interpreta la imagen. ``known`` permite conservar los identificadores."""


class AuditLog(Protocol):
    def record(
        self, *, time: datetime, session: str, provider: str, image: SanitizedImage
    ) -> None: ...
