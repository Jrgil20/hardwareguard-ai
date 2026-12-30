"""Demo pública: la misma interfaz y las mismas reglas, dentro del navegador.

No hay servidor, claves, cámara ni red. Solo se atienden las rutas de esta lista.
"""

from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

from hardwareguard.adapters.settings import Settings, SettingsStore
from hardwareguard.adapters.wokwi import ImportProjectError
from hardwareguard.application.profiles import AssistanceLevel
from hardwareguard.contracts.circuit import InvalidCircuitError
from hardwareguard.web.content import example_circuits, import_json, part_pins, review_json

if TYPE_CHECKING:
    from hardwareguard.web.session import SessionPanel

_ACTIONS = {"start", "settings", "step", "preview", "authorize", "changes", "confirm", "stop"}
_MISSING = "esto no está disponible en la demo; instala HardwareGuard"


class DemoError(Exception):
    """El mensaje se muestra a la persona."""


class Demo:
    def __init__(self) -> None:
        self._panel: SessionPanel | None = None

    def call(self, path: str, body: str | None) -> str:
        """Responde como la API local: ``{"data": …}`` o ``{"error": …}``."""
        try:
            return json.dumps({"data": self._route(path, body)})
        except (DemoError, ImportProjectError, InvalidCircuitError) as error:
            return json.dumps({"error": str(error)})

    def _route(self, path: str, body: str | None) -> Any:
        url = urlsplit(path)
        raw = (body or "").encode()
        match url.path.removeprefix("/api/").split("/"):
            case ["catalog"]:
                return part_pins()
            case ["examples"]:
                return example_circuits()
            case ["settings"] if body is None:
                return {"settings": Settings().model_dump(mode="json")}
            case ["review"] if body is not None:
                return review_json(raw, _level(url.query))
            case ["import"] if body is not None:
                return import_json(raw)
            case ["session", "estimate"]:
                return self._session().estimate()
            case ["session", "frame"]:
                image = base64.b64encode(self._session().frame()).decode()
                return f"data:image/jpeg;base64,{image}"
            case ["session", action] if action in _ACTIONS:
                return self._act(action, raw)
        raise DemoError(_MISSING)

    def _act(self, action: str, raw: bytes) -> dict[str, Any]:
        from hardwareguard.web.session import SessionError

        if action == "start" and _source(raw) != "simulated":
            raise DemoError(_MISSING)
        try:
            return self._session().handle(action, raw)
        except SessionError as error:
            raise DemoError(str(error)) from error

    def _session(self) -> SessionPanel:
        # Se importa al usarla: OpenCV tarda en descargarse y el editor no lo necesita.
        if self._panel is None:
            from hardwareguard.adapters.simulation import SimulatedTextReader
            from hardwareguard.web.session import SessionPanel

            folder = Path(tempfile.mkdtemp(prefix="hardwareguard-"))
            store = SettingsStore(folder / "ajustes")
            self._panel = SessionPanel(folder, store, SimulatedTextReader())
        return self._panel


def _source(raw: bytes) -> Any:
    try:
        return json.loads(raw).get("source", "simulated")
    except (ValueError, AttributeError) as error:
        raise DemoError("la petición no es válida") from error


def _level(query: str) -> AssistanceLevel:
    try:
        return AssistanceLevel(parse_qs(query).get("level", ["intermediate"])[0])
    except ValueError as error:
        raise DemoError("nivel de ayuda no válido") from error
