"""Detección local de cambios con OpenCV."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from hardwareguard.application.observation import Frame, Observation

Image = np.ndarray


@dataclass(frozen=True, slots=True)
class DetectorSettings:
    """Valores iniciales. Falta ajustarlos con una cámara real."""

    width: int = 640
    pixel_delta: int = 25
    changed_area: float = 0.0008
    moving_area: float = 0.0008
    reframed_area: float = 0.06
    stable_frames: int = 2
    min_sharpness: float = 20.0


class OpenCvChangeDetector:
    def __init__(self, settings: DetectorSettings | None = None) -> None:
        self._settings = settings or DetectorSettings()
        self._reference: Image | None = None
        self._framing: Image | None = None
        self._previous: Image | None = None
        self._still = 0

    def observe(self, frame: Frame) -> Observation:
        settings = self._settings
        gray = self._gray(frame.pixels)
        smooth = _smooth(gray)

        moving = self._difference(smooth, self._previous) > settings.moving_area
        self._still = 1 if moving else self._still + 1
        self._previous = smooth

        difference = self._difference(smooth, self._reference)
        return Observation(
            changed=difference > settings.changed_area,
            stable=self._still >= settings.stable_frames,
            sharp=float(cv2.Laplacian(gray, cv2.CV_64F).var()) >= settings.min_sharpness,
            reframed=self._framing is not None
            and self._difference(smooth, self._framing) > settings.reframed_area,
        )

    def mark_reviewed(self, frame: Frame) -> None:
        self._reference = _smooth(self._gray(frame.pixels))

    def mark_framed(self, frame: Frame) -> None:
        self._framing = _smooth(self._gray(frame.pixels))

    def _gray(self, image: Image) -> Image:
        gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height = max(1, round(gray.shape[0] * self._settings.width / gray.shape[1]))
        return cv2.resize(gray, (self._settings.width, height), interpolation=cv2.INTER_AREA)

    def _difference(self, image: Image, other: Image | None) -> float:
        """Fracción de la imagen que cambió, descontando el cambio general de luz."""
        if other is None or other.shape != image.shape:
            return 1.0
        delta = image.astype(np.int16) - other.astype(np.int16)
        delta -= np.int16(np.median(delta))
        mask = (np.abs(delta) > self._settings.pixel_delta).astype(np.uint8)
        # Quita puntos aislados por ruido del sensor.
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        return float(mask.mean())


def _smooth(gray: Image) -> Image:
    return cv2.GaussianBlur(gray, (5, 5), 0)
