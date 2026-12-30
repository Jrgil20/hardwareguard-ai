"""De dónde salen las imágenes de una sesión: una foto o una cámara."""

from __future__ import annotations

from typing import Protocol

import cv2
import numpy as np

from hardwareguard.application.observation import Frame

from .camera import CameraError
from .live_camera import normalize


class ImageFeed(Protocol):
    @property
    def position(self) -> int: ...
    @property
    def total(self) -> int | None:
        """``None`` si la fuente no termina."""

    @property
    def connection(self) -> int:
        """Cambia si la fuente se perdió y volvió."""

    @property
    def current(self) -> Frame: ...
    @property
    def description(self) -> str: ...
    def advance(self) -> None: ...
    def close(self) -> None: ...


class PhotoFeed:
    """Una sola foto. Avanzar no la cambia."""

    position = 0
    connection = 0
    total = 1
    description = "Tu foto"

    def __init__(self, data: bytes) -> None:
        try:
            pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            pixels = None
        if pixels is None:
            raise CameraError("no se pudo abrir la foto; usa JPEG, PNG o WebP")
        pixels = normalize(pixels)
        if min(pixels.shape[:2]) < 100:
            raise CameraError("la foto es demasiado pequeña")
        self.current = Frame(0, pixels)

    def advance(self) -> None:
        pass

    def close(self) -> None:
        pass
