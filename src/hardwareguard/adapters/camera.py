"""Imágenes de una cámara, un video o una carpeta."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import cv2

from hardwareguard.application.observation import Frame

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}


class CameraError(RuntimeError):
    pass


class CameraSource:
    """Cámara conectada (número) o archivo de video (ruta)."""

    def __init__(self, source: int | Path) -> None:
        self._source = source

    def frames(self) -> Iterator[Frame]:
        live = isinstance(self._source, int)
        capture = cv2.VideoCapture(self._source if live else str(self._source))
        try:
            if not capture.isOpened():
                raise CameraError(f"no se pudo abrir la cámara o el video: {self._source}")
            index = 0
            while True:
                ok, pixels = capture.read()
                if not ok:
                    if live:
                        raise CameraError("la cámara dejó de enviar imágenes")
                    return
                yield Frame(index, pixels)
                index += 1
        finally:
            capture.release()


class FolderSource:
    """Imágenes de una carpeta en orden alfabético."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def frames(self) -> Iterator[Frame]:
        if not self._folder.is_dir():
            raise CameraError(f"no existe la carpeta: {self._folder}")
        files = sorted(p for p in self._folder.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES)
        if not files:
            raise CameraError(f"no hay imágenes PNG o JPEG en {self._folder}")
        for index, path in enumerate(files):
            pixels = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if pixels is None:
                raise CameraError(f"imagen dañada: {path.name}")
            yield Frame(index, pixels)
