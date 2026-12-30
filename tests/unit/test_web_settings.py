"""Ajustes, fotos y cámara a través de la interfaz web."""

from __future__ import annotations

import base64
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("starlette")
pytest.importorskip("cv2")

import cv2
import numpy as np
from starlette.testclient import TestClient

from hardwareguard.adapters.camera import CameraError
from hardwareguard.adapters.feeds import CameraFeed, PhotoFeed
from hardwareguard.adapters.openai_vision import OpenAiVisionProvider
from hardwareguard.adapters.sanitizer import Word
from hardwareguard.adapters.settings import KEY_VARIABLE, SettingsStore
from hardwareguard.application.budget import Cost
from hardwareguard.application.vision import VisionError, VisionResult
from hardwareguard.contracts.vision import parse_proposal
from hardwareguard.web.server import create_app
from hardwareguard.web.session import SessionPanel
from hardwareguard.web.settings import SettingsPanel

KEY = "sk-secreta-123"
EMPTY = {"schema_version": 1, "components": [], "nets": []}
VISION = {"base_url": "https://api.example.com/v1", "model": "m"}
LIMITS = {"mode": "manual", "unit": "tokens", "session_limit": 10_000, "month_limit": 10_000}


class NoText:
    def read(self, image: np.ndarray) -> list[Word]:
        return []


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SettingsStore:
    monkeypatch.delenv(KEY_VARIABLE, raising=False)
    return SettingsStore(tmp_path / "home")


@pytest.fixture
def client(tmp_path: Path, store: SettingsStore) -> Iterator[TestClient]:
    panel = SessionPanel(tmp_path, store, NoText())
    app = create_app(8765, panel, SettingsPanel(store))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client
    panel.close()


def photo(size: tuple[int, int] = (480, 640)) -> bytes:
    pixels = np.full((*size, 3), 200, np.uint8)
    for x in range(0, size[1], 20):
        cv2.line(pixels, (x, 0), (x, size[0]), (30, 30, 30), 2)
    return cv2.imencode(".png", pixels)[1].tobytes()


def configure(client: TestClient, **vision: object) -> None:
    body = {"version": 1, "vision": {**VISION, **vision}}
    assert client.post("/api/settings/save", json=body).status_code == 200
    response = client.post("/api/settings/key", json={"api_key": KEY})
    assert response.json()["ready"]
    assert KEY not in response.text


def start_photo(client: TestClient, **extra: object):
    body = {**LIMITS, "source": "photo", "photo": base64.b64encode(photo()).decode(), **extra}
    return client.post("/api/session/start", json=body)


def authorize(client: TestClient) -> None:
    area = {"roi": {"x": 0, "y": 0, "width": 640, "height": 480}}
    preview = client.post("/api/session/preview", json=area).json()
    client.post("/api/session/authorize", json={"sha256": preview["sha256"]})


def test_key_can_be_written_and_deleted_but_not_read(client: TestClient) -> None:
    configure(client)
    response = client.get("/api/settings")
    assert response.json()["key"] == "file"
    assert KEY not in response.text
    assert client.post("/api/settings/forget-key", json={}).json()["key"] is None


def test_errors_do_not_repeat_the_key(client: TestClient) -> None:
    for body in ({"api_key": [KEY]}, {"clave": KEY}, {"api_key": f"{KEY} con espacios"}):
        response = client.post("/api/settings/key", json=body)
        assert response.status_code == 422
        assert KEY not in response.text


def test_other_sites_cannot_change_settings(client: TestClient) -> None:
    headers = {"Origin": "https://malo.example"}
    response = client.post("/api/settings/save", json={"version": 1}, headers=headers)
    assert response.status_code == 403


def test_photo_needs_a_provider(client: TestClient) -> None:
    response = start_photo(client)
    assert response.status_code == 422
    assert "proveedor" in response.json()["error"]


def test_dollars_need_prices(client: TestClient) -> None:
    configure(client)
    assert client.get("/api/session/estimate").json()["real"] == {
        "tokens": 10_000,
        "micro_usd": None,
    }
    assert "precios" in start_photo(client, unit="micro_usd").json()["error"]


def test_photo_is_sent_once_when_asked(
    client: TestClient, store: SettingsStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def propose(self: object, image: object, known: object) -> VisionResult:
        calls.append(image)
        raw = b'{"schema_version": 1, "components": [], "connections": []}'
        return VisionResult(parse_proposal(raw), Cost(700, 0))

    monkeypatch.setattr(OpenAiVisionProvider, "propose", propose)
    configure(client)
    assert start_photo(client).json()["source"] == "photo"
    authorize(client)
    assert calls == []

    ask = {"circuit": EMPTY, "request_review": True}
    state = client.post("/api/session/step", json=ask).json()

    assert state["status"] == "reviewed"
    assert len(calls) == 1
    assert "api.example.com/m" in store.audit.read_text()
    # El gasto del mes sigue contando en otra sesión.
    assert client.get("/api/session/estimate").json()["spent"]["real"]["tokens"] == 700
    assert start_photo(client).json()["spent"] == {
        "session": {"tokens": 0, "micro_usd": 0},
        "month": {"tokens": 700, "micro_usd": 0},
    }


def test_provider_failure_is_explained_and_charged(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def propose(self: object, image: object, known: object) -> VisionResult:
        raise VisionError("la clave no es válida (HTTP 401)")

    monkeypatch.setattr(OpenAiVisionProvider, "propose", propose)
    configure(client)
    start_photo(client)
    authorize(client)
    ask = {"circuit": EMPTY, "request_review": True}
    state = client.post("/api/session/step", json=ask).json()
    assert state["status"] == "provider_failed"
    assert "401" in state["error"]
    assert state["spent"]["session"]["tokens"] == 10_000


def test_photo_feed_limits() -> None:
    assert max(PhotoFeed(photo((1000, 4000))).current.pixels.shape) == 1920
    for bad in (b"", b"no es una foto", photo((50, 400))):
        with pytest.raises(CameraError):
            PhotoFeed(bad)


def test_camera_feed_reads_and_reports_the_end(tmp_path: Path) -> None:
    path = str(tmp_path / "video.avi")
    video = cv2.VideoWriter(path, cv2.VideoWriter.fourcc(*"MJPG"), 10, (320, 240))
    for _ in range(3):
        video.write(np.zeros((240, 320, 3), np.uint8))
    video.release()

    feed = CameraFeed(path)
    try:
        assert feed.current.pixels.shape == (240, 320, 3)
        with pytest.raises(CameraError, match="dejó de enviar"):
            for _ in range(5):
                feed.advance()
    finally:
        feed.close()


def test_missing_camera_is_an_error(client: TestClient) -> None:
    configure(client)
    response = client.post("/api/session/start", json={**LIMITS, "source": "camera", "camera": 20})
    assert response.status_code == 422
    assert "cámara" in response.json()["error"]
