"""Limpieza local de la imagen antes de enviarla."""

from __future__ import annotations

import csv
import hashlib
import io
import re
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np

from hardwareguard.application.observation import Frame
from hardwareguard.application.vision import (
    Framing,
    Rect,
    SanitizationError,
    SanitizedImage,
)
from hardwareguard.catalog import Catalog

_COMMON_LABELS = {"GND", "VCC", "VDD", "VIN", "3V3", "33V", "RESET", "USB", "AREF", "SDA", "SCL"}
_MIN_LETTERS = 3
_MARGIN = 6


@dataclass(frozen=True, slots=True)
class Word:
    text: str
    box: Rect
    confidence: float = 100


class TextReader(Protocol):
    def read(self, image: np.ndarray) -> list[Word]: ...


class TesseractReader:
    """OCR local con el programa ``tesseract``. Busca texto en las cuatro orientaciones."""

    def __init__(self, scale: int = 2, min_confidence: float = 30, timeout: float = 20) -> None:
        self._scale = scale
        self._min_confidence = min_confidence
        self._timeout = timeout

    def read(self, image: np.ndarray) -> list[Word]:
        words = []
        for turns in range(4):
            rotated = np.rot90(image, turns)
            words += [
                Word(word.text, _rotate_back(word.box, turns, image.shape), word.confidence)
                for word in self._read_upright(rotated)
            ]
        return words

    def _read_upright(self, image: np.ndarray) -> list[Word]:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        large = cv2.resize(
            gray, None, fx=self._scale, fy=self._scale, interpolation=cv2.INTER_CUBIC
        )
        command = ["tesseract", "stdin", "stdout", "--psm", "11", "tsv"]
        try:
            result = subprocess.run(
                command, input=_png(large), capture_output=True, timeout=self._timeout, check=True
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise SanitizationError("no se pudo buscar texto con Tesseract") from error

        rows = csv.DictReader(
            io.StringIO(result.stdout.decode("utf-8", "replace")),
            delimiter="\t",
            quoting=csv.QUOTE_NONE,
        )
        return [
            Word(
                row["text"],
                Rect(
                    int(row["left"]) // self._scale,
                    int(row["top"]) // self._scale,
                    int(row["width"]) // self._scale + 1,
                    int(row["height"]) // self._scale + 1,
                ),
                float(row["conf"]),
            )
            for row in rows
            if (row.get("text") or "").strip() and float(row["conf"]) >= self._min_confidence
        ]


class ImageSanitizer:
    """Recorta, tapa y vuelve a codificar. Los metadatos originales no se copian."""

    def __init__(self, reader: TextReader, allowed_text: Iterable[str], max_side: int = 1600):
        self._reader = reader
        self._allowed = {_normalize(text) for text in allowed_text}
        self._max_side = max_side

    def prepare(self, frame: Frame, framing: Framing) -> SanitizedImage:
        height, width = frame.pixels.shape[:2]
        roi = framing.roi
        if roi.x + roi.width > width or roi.y + roi.height > height:
            raise SanitizationError("la zona elegida no cabe en la imagen")

        image = frame.pixels.copy()
        for mask in framing.masks:
            _cover(image, mask, margin=0)
        image = image[roi.y : roi.y + roi.height, roi.x : roi.x + roi.width].copy()

        hidden = self._words_to_hide(self._reader.read(image))
        for word in hidden:
            _cover(image, word.box, margin=_MARGIN)

        scale = self._max_side / max(image.shape[:2])
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        data = _png(image)
        return SanitizedImage(
            data=data,
            media_type="image/png",
            sha256=hashlib.sha256(data).hexdigest(),
            width=image.shape[1],
            height=image.shape[0],
            masked_words=len(hidden),
        )

    def _words_to_hide(self, words: list[Word]) -> list[Word]:
        words = [word for word in words if len(_normalize(word.text)) >= _MIN_LETTERS]
        known = [word for word in words if _normalize(word.text) in self._allowed]
        # «GND» leído al revés parece otra palabra: vale la lectura más segura.
        return [
            word
            for word in words
            if _normalize(word.text) not in self._allowed
            and not any(
                label.confidence > word.confidence and _same_place(label.box, word.box)
                for label in known
            )
        ]


def component_labels(catalog: Catalog) -> set[str]:
    """Texto útil para reconocer el circuito: partes, pines y rótulos comunes."""
    labels = set(_COMMON_LABELS)
    for part in catalog.parts():
        entry = catalog.find(part)
        if entry is not None:
            labels.add(entry.part)
            labels.update(pin for limit in entry.limits for pin in limit.pins)
    return labels


def _normalize(text: str) -> str:
    return re.sub(r"[\W_]", "", text).upper()


def _same_place(a: Rect, b: Rect) -> bool:
    width = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    height = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    if width <= 0 or height <= 0:
        return False
    shared = width * height
    return shared / (a.width * a.height + b.width * b.height - shared) > 0.6


def _cover(image: np.ndarray, box: Rect, margin: int) -> None:
    left, top = max(0, box.x - margin), max(0, box.y - margin)
    image[top : box.y + box.height + margin, left : box.x + box.width + margin] = 0


def _rotate_back(box: Rect, turns: int, shape: tuple[int, ...]) -> Rect:
    """Convierte una caja de ``np.rot90(image, turns)`` a la imagen original."""
    height, width = shape[:2]
    if turns == 0:
        return box
    if turns == 1:
        return Rect(max(0, width - box.y - box.height), box.x, box.height, box.width)
    if turns == 2:
        return Rect(
            max(0, width - box.x - box.width),
            max(0, height - box.y - box.height),
            box.width,
            box.height,
        )
    return Rect(box.y, max(0, height - box.x - box.width), box.height, box.width)


def _png(image: np.ndarray) -> bytes:
    ok, data = cv2.imencode(".png", image)
    if not ok:
        raise SanitizationError("no se pudo codificar la imagen")
    return data.tobytes()
