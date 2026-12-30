"""Detección local de cambios con OpenCV."""

from __future__ import annotations

from collections import deque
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
    max_pixel_delta: int = 60
    noise_factor: float = 6.0
    changed_area: float = 0.0008
    moving_area: float = 0.0008
    reframed_area: float = 0.06
    stable_frames: int = 2
    min_sharpness: float = 20.0
    framed_sharpness: float = 0.5
    """Parte de la nitidez del encuadre autorizado que se exige a una cámara poco nítida."""


class OpenCvChangeDetector:
    def __init__(self, settings: DetectorSettings | None = None) -> None:
        self._settings = settings or DetectorSettings()
        self._reference: Image | None = None
        self._framing: Image | None = None
        self._previous: Image | None = None
        self._still = 0
        self._framed_size: tuple[int, ...] | None = None
        self._framed_sharpness: float | None = None
        self._noises: deque[float] = deque(maxlen=10)
        self.sharpness = 0.0

    @property
    def noise(self) -> float:
        """Ruido del sensor. El mínimo reciente descarta los momentos con movimiento."""
        return min(self._noises, default=0.0)

    def observe(self, frame: Frame) -> Observation:
        settings = self._settings
        gray = self._gray(frame.pixels)
        smooth = _smooth(gray)

        self._measure_noise(smooth)
        self.sharpness = _sharpness(gray)
        moving = self._difference(smooth, self._previous) > settings.moving_area
        self._still = 1 if moving else self._still + 1
        self._previous = smooth

        difference = self._difference(smooth, self._reference)
        return Observation(
            changed=difference > settings.changed_area,
            stable=self._still >= settings.stable_frames,
            sharp=self.sharpness >= self._needed_sharpness(),
            reframed=self._reframed(frame, smooth),
        )

    def mark_reviewed(self, frame: Frame) -> None:
        self._reference = _smooth(self._gray(frame.pixels))

    def mark_framed(self, frame: Frame) -> None:
        gray = self._gray(frame.pixels)
        self._framing = _smooth(gray)
        self._framed_size = frame.pixels.shape[:2]
        self._framed_sharpness = _sharpness(gray)

    def _reframed(self, frame: Frame, smooth: Image) -> bool:
        if self._framing is None:
            return False
        # Con otra resolución, la zona y las partes tapadas caerían en otro sitio.
        if frame.pixels.shape[:2] != self._framed_size:
            return True
        return self._difference(smooth, self._framing) > self._settings.reframed_area

    def _needed_sharpness(self) -> float:
        """La persona ya aceptó la nitidez del encuadre; solo se exige que no empeore mucho."""
        usual = self._settings.min_sharpness
        if self._framed_sharpness is None:
            return usual
        return min(usual, self._framed_sharpness * self._settings.framed_sharpness)

    def _measure_noise(self, image: Image) -> None:
        if self._previous is None or self._previous.shape != image.shape:
            return
        delta = image.astype(np.int16) - self._previous.astype(np.int16)
        self._noises.append(1.2533 * float(np.abs(delta - np.median(delta)).mean()))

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
        settings = self._settings
        limit = max(settings.pixel_delta, settings.noise_factor * self.noise)
        mask = (np.abs(delta) > min(limit, settings.max_pixel_delta)).astype(np.uint8)
        # Quita puntos aislados por ruido del sensor.
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        return float(mask.mean())


def _sharpness(gray: Image) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _smooth(gray: Image) -> Image:
    return cv2.GaussianBlur(gray, (5, 5), 0)
