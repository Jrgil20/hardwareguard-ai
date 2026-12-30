"""De dónde salen las imágenes de una sesión: una foto o una cámara."""

from __future__ import annotations

import threading
from typing import Protocol

import cv2
import numpy as np

from hardwareguard.application.observation import Frame

from .camera import CameraError

_MAX_SIDE = 1920


class ImageFeed(Protocol):
    @property
    def position(self) -> int: ...
    @property
    def total(self) -> int | None:
        """``None`` si la fuente no termina."""

    @property
    def current(self) -> Frame: ...
    @property
    def description(self) -> str: ...
    def advance(self) -> None: ...
    def close(self) -> None: ...


class PhotoFeed:
    """Una sola foto. Avanzar no la cambia."""

    position = 0
    total = 1
    description = "Tu foto"

    def __init__(self, data: bytes) -> None:
        try:
            pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            pixels = None
        if pixels is None:
            raise CameraError("no se pudo abrir la foto; usa JPEG, PNG o WebP")
        scale = _MAX_SIDE / max(pixels.shape[:2])
        if scale < 1:
            pixels = cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if min(pixels.shape[:2]) < 100:
            raise CameraError("la foto es demasiado pequeña")
        self.current = Frame(0, pixels)

    def advance(self) -> None:
        pass

    def close(self) -> None:
        pass


class CameraFeed:
    """Cámara conectada. Lee sin parar para que ``advance`` entregue la imagen actual."""

    total = None
    description = "Cámara en directo"

    def __init__(self, source: int | str, timeout: float = 10) -> None:
        self._timeout = timeout
        self._capture = cv2.VideoCapture(source)
        if not self._capture.isOpened():
            self._capture.release()
            raise CameraError("no se pudo abrir la cámara; comprueba que otra app no la use")
        self._ready = threading.Condition()
        self._latest: np.ndarray | None = None
        self._stopped = False
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()
        self.position = -1
        try:
            self.advance()
        except CameraError:
            self.close()
            raise

    def _read(self) -> None:
        while not self._stopped:
            ok, pixels = self._capture.read()
            with self._ready:
                self._latest = pixels if ok else None
                self._stopped = self._stopped or not ok
                self._ready.notify_all()
        self._capture.release()

    def advance(self) -> None:
        with self._ready:
            self._ready.wait_for(lambda: self._latest is not None or self._stopped, self._timeout)
            if self._latest is None:
                raise CameraError("la cámara dejó de enviar imágenes")
            self.position += 1
            self.current = Frame(self.position, self._latest)
            self._latest = None

    def close(self) -> None:
        self._stopped = True
        self._thread.join(timeout=2)
