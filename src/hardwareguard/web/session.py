"""Sesión de la interfaz web: simulación, foto o cámara."""

from __future__ import annotations

import base64
import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import cv2
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from hardwareguard.adapters.camera import CameraError
from hardwareguard.adapters.feeds import ImageFeed, PhotoFeed
from hardwareguard.adapters.live_camera import CameraFeed, image_problems, list_cameras
from hardwareguard.adapters.openai_vision import OpenAiVisionProvider
from hardwareguard.adapters.sanitizer import TextReader
from hardwareguard.adapters.sessions import (
    SIMULATED_LEDGER,
    month_spending,
    open_session,
    simulated_session,
)
from hardwareguard.adapters.settings import SettingsError, SettingsStore
from hardwareguard.adapters.simulation import SimulatedVisionProvider
from hardwareguard.application.budget import BudgetLimits, BudgetUnit, Cost
from hardwareguard.application.proposal import compare, confirm
from hardwareguard.application.session import ConsumptionMode, ReviewSession, SessionStatus
from hardwareguard.application.vision import Framing, Rect, SanitizationError
from hardwareguard.contracts.circuit import InvalidCircuitError, dump_circuit, parse_circuit
from hardwareguard.domain.circuit import Circuit

_Limit = Annotated[int, Field(ge=0, le=10**12)]
_Pixels = Annotated[int, Field(ge=0, le=10_000)]


class SessionError(Exception):
    """Petición que no se puede atender; el mensaje se muestra a la persona."""


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SessionSettings(_Body):
    mode: ConsumptionMode
    unit: BudgetUnit
    session_limit: _Limit
    month_limit: _Limit

    def limits(self) -> BudgetLimits:
        return BudgetLimits(self.unit, self.session_limit, self.month_limit)


class Start(SessionSettings):
    source: Literal["simulated", "photo", "camera"] = "simulated"
    camera: Annotated[int, Field(ge=0, le=99)] = 0
    address: Annotated[str, Field(max_length=500)] = ""
    """Cámara de red. No se guarda: puede llevar contraseña."""
    rotation: Literal[0, 90, 180, 270] = 0
    photo: str | None = None


class Step(_Body):
    circuit: dict[str, Any]
    request_review: bool = False


class Area(_Body):
    x: _Pixels
    y: _Pixels
    width: Annotated[int, Field(ge=1, le=10_000)]
    height: Annotated[int, Field(ge=1, le=10_000)]

    def rect(self) -> Rect:
        return Rect(self.x, self.y, self.width, self.height)


class Preview(_Body):
    roi: Area
    masks: Annotated[list[Area], Field(max_length=50)] = []


class Authorize(_Body):
    sha256: str


class Circuits(_Body):
    circuit: dict[str, Any]


class Confirm(Circuits):
    accepted: Annotated[set[str], Field(max_length=5000)]
    rejected: Annotated[set[str], Field(max_length=5000)]


class SessionPanel:
    """Una sola sesión a la vez: el servidor es de una persona en su equipo."""

    def __init__(
        self, folder: Path, store: SettingsStore, reader: TextReader | None = None
    ) -> None:
        self._folder = folder
        self._store = store
        self._reader = reader
        self._lock = threading.Lock()
        self._feed: ImageFeed | None = None
        self._source = "simulated"
        self._reconnected = False
        self._session: ReviewSession | None = None
        self._status = SessionStatus.WATCHING
        self._preview: tuple[str, Framing, int] | None = None
        self.actions: dict[str, Callable[[bytes], dict[str, Any]]] = {
            "start": self._start,
            "settings": self._settings,
            "step": self._step,
            "preview": self._make_preview,
            "authorize": self._authorize,
            "changes": self._changes,
            "confirm": self._confirm,
            "stop": self._stop,
            "cameras": self._cameras,
        }

    def handle(self, action: str, raw: bytes) -> dict[str, Any]:
        with self._lock:
            try:
                return self.actions[action](raw)
            except ValidationError as error:
                raise SessionError("datos no válidos") from error
            except (
                CameraError,
                InvalidCircuitError,
                SanitizationError,
                SettingsError,
                ValueError,
            ) as error:
                raise SessionError(str(error)) from error

    def frame(self) -> bytes:
        with self._lock:
            bench, _ = self._current()
            _, data = cv2.imencode(".jpg", bench.current.pixels)
            return data.tobytes()

    def estimate(self) -> dict[str, Any]:
        """Costo máximo de una revisión. En dólares solo si se conocen los precios."""
        vision = self._store.load().vision
        real = None
        if vision is not None:
            real = _cost(OpenAiVisionProvider(vision, None).reserve)
            if not vision.has_prices:
                real["micro_usd"] = None
        return {
            "simulated": _cost(SimulatedVisionProvider.MAX_COST),
            "real": real,
            "spent": {
                "simulated": _cost(month_spending(self._folder / SIMULATED_LEDGER)),
                "real": _cost(month_spending(self._store.ledger)),
            },
            "problem": self._store.vision_problem(),
            "destination": urlsplit(vision.base_url).netloc if vision else None,
        }

    def close(self) -> None:
        if self._feed is not None:
            self._feed.close()
        self._feed = self._session = self._preview = None

    def _current(self) -> tuple[ImageFeed, ReviewSession]:
        if self._feed is None or self._session is None:
            raise SessionError("la sesión no ha empezado")
        return self._feed, self._session

    def _start(self, raw: bytes) -> dict[str, Any]:
        body = Start.model_validate_json(raw)
        self.close()
        if body.source == "simulated":
            self._feed, self._session = simulated_session(
                self._folder, body.mode, body.limits(), self._reader
            )
        else:
            self._feed, self._session = self._open_real(body)
        self._source = body.source
        self._reconnected = False
        self._status = self._session.step(self._feed.current, Circuit((), ()))
        return self._state()

    def _open_real(self, body: Start) -> tuple[ImageFeed, ReviewSession]:
        vision = self._store.load().vision
        problem = self._store.vision_problem()
        if problem or vision is None:
            raise SessionError(problem or "falta configurar el proveedor")
        if body.unit is BudgetUnit.MICRO_USD and not vision.has_prices:
            raise SessionError("para limitar en dólares indica los precios del modelo en Ajustes")
        session = open_session(
            ledger=self._store.ledger,
            audit=self._store.audit,
            provider=OpenAiVisionProvider(vision, self._store.key_for(vision)),
            mode=body.mode,
            limits=body.limits(),
            reader=self._reader,
        )
        if body.source == "camera":
            return CameraFeed(body.address or body.camera, body.rotation), session
        return PhotoFeed(base64.b64decode(body.photo or "", validate=True)), session

    def _cameras(self, raw: bytes) -> dict[str, Any]:
        """Miniaturas para elegir: el número de una cámara no dice cuál es."""
        self.close()
        return {
            "cameras": [
                {
                    "index": camera.index,
                    "name": camera.name,
                    "width": camera.width,
                    "height": camera.height,
                    "image": _thumbnail(camera.sample),
                }
                for camera in list_cameras()
            ]
        }

    def _stop(self, raw: bytes) -> dict[str, Any]:
        self.close()
        return {}

    def _settings(self, raw: bytes) -> dict[str, Any]:
        settings = SessionSettings.model_validate_json(raw)
        _, session = self._current()
        session.mode = settings.mode
        session.limits = settings.limits()
        return self._state()

    def _step(self, raw: bytes) -> dict[str, Any]:
        body = Step.model_validate_json(raw)
        bench, session = self._current()
        known = _circuit(body.circuit)
        if body.request_review:
            session.request_review()
        connection = bench.connection
        bench.advance()
        if bench.connection != connection:
            session.revoke()
            self._reconnected = True
        self._status = session.step(bench.current, known)
        return self._state()

    def _make_preview(self, raw: bytes) -> dict[str, Any]:
        body = Preview.model_validate_json(raw)
        bench, session = self._current()
        framing = Framing(body.roi.rect(), tuple(mask.rect() for mask in body.masks))
        self._preview = None
        image = session.preview(bench.current, framing)
        self._preview = (image.sha256, framing, bench.position)
        return {
            "sha256": image.sha256,
            "image": f"data:{image.media_type};base64,{base64.b64encode(image.data).decode()}",
            "bytes": len(image.data),
            "masked_words": image.masked_words,
        }

    def _authorize(self, raw: bytes) -> dict[str, Any]:
        body = Authorize.model_validate_json(raw)
        bench, session = self._current()
        if self._preview is None or self._preview[::2] != (body.sha256, bench.position):
            raise SessionError("la vista previa ya no corresponde a la imagen actual")
        session.authorize(bench.current, self._preview[1])
        self._preview = None
        self._reconnected = False
        return self._state()

    def _changes(self, raw: bytes) -> dict[str, Any]:
        body = Circuits.model_validate_json(raw)
        _, session = self._current()
        if session.pending is None:
            raise SessionError("no hay una propuesta pendiente")
        return {
            "changes": [
                {
                    "id": change.id,
                    "kind": change.kind.value,
                    "description": change.description,
                    "confidence": change.confidence,
                }
                for change in compare(session.pending, _circuit(body.circuit))
            ],
            "uncertain": list(session.pending.uncertain),
        }

    def _confirm(self, raw: bytes) -> dict[str, Any]:
        body = Confirm.model_validate_json(raw)
        _, session = self._current()
        if session.pending is None:
            raise SessionError("no hay una propuesta pendiente")
        circuit = confirm(
            session.pending,
            _circuit(body.circuit),
            accepted=body.accepted,
            rejected=body.rejected,
        )
        session.resolve_pending()
        self._status = SessionStatus.WATCHING
        return {"circuit": dump_circuit(circuit), "state": self._state()}

    def _state(self) -> dict[str, Any]:
        bench, session = self._current()
        spending = session.spending
        return {
            "source": self._source,
            "status": self._status.value,
            "error": session.last_error,
            "frame": bench.position + 1,
            "total_frames": bench.total,
            "description": bench.description,
            "reconnected": self._reconnected,
            "problems": [] if self._source == "simulated" else image_problems(bench.current.pixels),
            "authorized": session.authorized,
            "pending": session.pending is not None,
            "changed_since_review": session.changed_since_review,
            "last_review": session.last_review.isoformat() if session.last_review else None,
            "spent": {"session": _cost(spending.session), "month": _cost(spending.month)},
        }


def _thumbnail(pixels: np.ndarray) -> str:
    width = 240
    height = max(1, round(pixels.shape[0] * width / pixels.shape[1]))
    small = cv2.resize(pixels, (width, height), interpolation=cv2.INTER_AREA)
    data = cv2.imencode(".jpg", small)[1].tobytes()
    return f"data:image/jpeg;base64,{base64.b64encode(data).decode()}"


def _cost(cost: Cost) -> dict[str, int]:
    return {"tokens": cost.tokens, "micro_usd": cost.micro_usd}


def _circuit(data: dict[str, Any]) -> Circuit:
    try:
        return parse_circuit(json.dumps(data).encode())
    except InvalidCircuitError as error:
        raise SessionError(f"completa primero el circuito: {error}") from error
