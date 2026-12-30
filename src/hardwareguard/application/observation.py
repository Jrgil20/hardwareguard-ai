"""Lo que la cámara permite saber sin usar un modelo."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True, slots=True, eq=False)
class Frame:
    """Imagen de la cámara. ``pixels`` solo lo interpretan los adaptadores."""

    index: int
    pixels: Any


@dataclass(frozen=True, slots=True)
class Observation:
    changed: bool
    """Difiere de la última imagen revisada."""
    stable: bool
    """No hay movimiento respecto a las imágenes anteriores."""
    sharp: bool
    reframed: bool
    """Cambió buena parte del encuadre: quizá se movió la cámara."""

    @property
    def ready(self) -> bool:
        return self.stable and self.sharp


class FrameSource(Protocol):
    def frames(self) -> Iterator[Frame]: ...


class ChangeDetector(Protocol):
    def observe(self, frame: Frame) -> Observation: ...

    def mark_reviewed(self, frame: Frame) -> None:
        """Toma esta imagen como referencia para los próximos cambios."""

    def mark_framed(self, frame: Frame) -> None:
        """Toma esta imagen como el encuadre autorizado."""
