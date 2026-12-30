"""Montaje y proveedor de visión simulados. No usan red.

Las respuestas están escritas de antemano: sirven para probar el flujo, no para
saber si un modelo interpreta bien una foto.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import cv2
import numpy as np

from hardwareguard.application.budget import Cost
from hardwareguard.application.observation import Frame
from hardwareguard.application.vision import Rect, SanitizedImage, VisionResult
from hardwareguard.contracts.vision import parse_proposal
from hardwareguard.domain.circuit import Circuit

from .sanitizer import Word

_SUPPLY = {
    "id": "PS1",
    "kind": "supply",
    "confidence": 0.97,
    "pins": [{"id": "POS", "role": "source"}, {"id": "GND", "role": "ground"}],
}
_LED = {
    "id": "D1",
    "kind": "led",
    "confidence": 0.94,
    "pins": [{"id": "A", "role": "anode"}, {"id": "K", "role": "cathode"}],
}
_RESISTOR = {
    "id": "R1",
    "kind": "resistor",
    "confidence": 0.91,
    "pins": [{"id": "1", "role": "passive"}, {"id": "2", "role": "passive"}],
}


def _link(a: str, b: str, confidence: float) -> dict[str, object]:
    return {"a": a, "b": b, "confidence": confidence}


_RESPONSES = {
    "sin_resistencia": {
        "schema_version": 1,
        "components": [_SUPPLY, _LED],
        "connections": [_link("PS1.POS", "D1.A", 0.88), _link("D1.K", "PS1.GND", 0.9)],
        "uncertain": ["No se distingue la tensión de la fuente."],
    },
    "con_resistencia": {
        "schema_version": 1,
        "components": [_SUPPLY, _LED, _RESISTOR],
        "connections": [
            _link("PS1.POS", "R1.1", 0.86),
            _link("R1.2", "D1.A", 0.83),
            _link("D1.K", "PS1.GND", 0.9),
        ],
        "uncertain": [],
    },
}


@dataclass(frozen=True, slots=True)
class _Scene:
    description: str
    response: str
    resistor: bool = False
    hand: bool = False
    blurred: bool = False


_SCENES = (
    _Scene("LED conectado sin resistencia", "sin_resistencia"),
    _Scene("El mismo montaje, quieto", "sin_resistencia"),
    _Scene("El mismo montaje, quieto", "sin_resistencia"),
    _Scene("Una mano modifica el montaje", "sin_resistencia", hand=True),
    _Scene("La cámara enfoca", "con_resistencia", resistor=True, blurred=True),
    _Scene("Resistencia añadida", "con_resistencia", resistor=True),
    _Scene("El mismo montaje, quieto", "con_resistencia", resistor=True),
    _Scene("El mismo montaje, quieto", "con_resistencia", resistor=True),
)


class SimulatedBench:
    """Secuencia de imágenes. La última se repite."""

    size = (1280, 720)

    def __init__(self) -> None:
        self.position = 0
        self._frames = [Frame(i, _draw(scene)) for i, scene in enumerate(_SCENES)]

    @property
    def total(self) -> int:
        return len(_SCENES)

    @property
    def current(self) -> Frame:
        return self._frames[self.position]

    @property
    def description(self) -> str:
        return _SCENES[self.position].description

    @property
    def response(self) -> str:
        return _SCENES[self.position].response

    connection = 0

    def advance(self) -> None:
        self.position = min(self.position + 1, self.total - 1)

    def close(self) -> None:
        pass


class SimulatedVisionProvider:
    name = "simulado"
    MAX_COST = Cost(tokens=1500, micro_usd=3000)

    def __init__(self, bench: SimulatedBench) -> None:
        self._bench = bench

    def max_cost(self, image: SanitizedImage) -> Cost:
        return self.MAX_COST

    def propose(self, image: SanitizedImage, known: Circuit) -> VisionResult:
        raw = json.dumps(_RESPONSES[self._bench.response]).encode()
        return VisionResult(parse_proposal(raw), Cost(tokens=1100, micro_usd=2200))


class SimulatedTextReader:
    """Encuentra la nota amarilla dibujada por su color. No lee texto: solo sirve aquí."""

    def read(self, image: np.ndarray) -> list[Word]:
        note = cv2.inRange(image, np.array((130, 225, 240)), np.array((150, 245, 255)))
        x, y, width, height = cv2.boundingRect(note)
        if not width:
            return []
        return [Word("PROYECTO SECRETO", Rect(x, y, width, height), 100)]


def _draw(scene: _Scene) -> np.ndarray:
    image = np.full((720, 1280, 3), (214, 221, 222), np.uint8)
    cv2.rectangle(image, (60, 110), (1220, 620), (238, 242, 243), -1)
    for x in range(100, 1190, 26):
        for y in [*range(200, 340, 26), *range(400, 540, 26), 140, 164, 570, 594]:
            cv2.circle(image, (x, y), 4, (110, 116, 118), -1)
    red, black = (50, 45, 190), (50, 50, 50)
    cv2.putText(image, "5V", (70, 158), cv2.FONT_HERSHEY_SIMPLEX, 0.7, red, 2)
    cv2.putText(image, "GND", (66, 602), cv2.FONT_HERSHEY_SIMPLEX, 0.6, black, 2)

    if scene.resistor:
        cv2.line(image, (204, 140), (204, 252), red, 7)
        cv2.line(image, (204, 252), (516, 252), (150, 150, 150), 4)
        cv2.rectangle(image, (290, 236), (430, 268), (150, 190, 220), -1)
        for x, color in ((315, (0, 120, 240)), (345, (0, 120, 240)), (375, (30, 60, 110))):
            cv2.rectangle(image, (x, 236), (x + 12, 268), color, -1)
    else:
        cv2.line(image, (516, 140), (516, 252), red, 7)
    cv2.line(image, (516, 252), (516, 330), (150, 150, 150), 4)
    cv2.line(image, (568, 330), (568, 594), black, 7)
    cv2.circle(image, (542, 322), 36, (60, 60, 225), -1)
    cv2.circle(image, (532, 310), 9, (170, 170, 250), -1)

    # Nota ajena al circuito: la sanitización debe taparla.
    cv2.rectangle(image, (800, 640), (1240, 705), (140, 235, 250), -1)
    cv2.putText(
        image, "PROYECTO SECRETO", (822, 684), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 20, 20), 2
    )
    if scene.hand:
        cv2.ellipse(image, (420, 520), (150, 260), 20, 0, 360, (130, 160, 205), -1)
    return cv2.GaussianBlur(image, (61, 61), 0) if scene.blurred else image
