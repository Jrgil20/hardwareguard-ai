"""Sesión simulada a través de la interfaz web."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("starlette")
pytest.importorskip("cv2")

import numpy as np
from starlette.testclient import TestClient

from hardwareguard.adapters.sanitizer import Word
from hardwareguard.adapters.settings import SettingsStore
from hardwareguard.web.access import Access
from hardwareguard.web.server import create_app
from hardwareguard.web.session import SessionPanel

EMPTY = {"schema_version": 1, "components": [], "nets": []}
FULL = {"roi": {"x": 0, "y": 0, "width": 1280, "height": 720}}


class NoText:
    def read(self, image: np.ndarray) -> list[Word]:
        return []


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    access = Access(8765)
    app = create_app(access, SessionPanel(tmp_path, SettingsStore(tmp_path / "home"), NoText()))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.get(access.url)
        yield client


def start(client: TestClient, limit: int = 5000, mode: str = "continuous") -> None:
    settings = {"mode": mode, "unit": "tokens", "session_limit": limit, "month_limit": limit}
    assert client.post("/api/session/start", json=settings).status_code == 200


def authorize(client: TestClient) -> None:
    preview = client.post("/api/session/preview", json=FULL).json()
    response = client.post("/api/session/authorize", json={"sha256": preview["sha256"]})
    assert response.json()["authorized"]


def step(client: TestClient, circuit: dict = EMPTY) -> dict:
    return client.post("/api/session/step", json={"circuit": circuit}).json()


def test_full_flow_reaches_the_rules(client: TestClient) -> None:
    start(client)
    assert client.get("/api/session/frame").headers["content-type"] == "image/jpeg"
    authorize(client)
    assert step(client)["status"] == "reviewed"

    changes = client.post("/api/session/changes", json={"circuit": EMPTY}).json()["changes"]
    decision = {"circuit": EMPTY, "accepted": [c["id"] for c in changes], "rejected": []}
    result = client.post("/api/session/confirm", json=decision).json()
    circuit = result["circuit"]

    assert client.post("/api/review", json=circuit).status_code == 422, "falta la tensión"
    for component in circuit["components"]:
        for pin in component["pins"]:
            if pin["role"] == "source":
                pin["voltage_v"] = 5
    assert client.post("/api/review", json=circuit).json()["report"]["verdict"] == "fault"
    assert step(client, circuit)["status"] == "watching"


def test_estimate_matches_what_a_review_reserves(client: TestClient) -> None:
    cost = client.get("/api/session/estimate").json()["simulated"]["tokens"]

    start(client, limit=cost - 1)
    authorize(client)
    assert step(client)["status"] == "budget_blocked"
    start(client, limit=cost)
    authorize(client)
    assert step(client)["status"] == "reviewed"


def test_zero_budget_spends_nothing(client: TestClient) -> None:
    start(client, limit=0)
    authorize(client)
    state = step(client)

    assert state["status"] == "budget_blocked"
    assert state["spent"]["month"] == {"tokens": 0, "micro_usd": 0}


def test_old_preview_cannot_be_authorized(client: TestClient) -> None:
    start(client)
    preview = client.post("/api/session/preview", json=FULL).json()
    step(client)

    response = client.post("/api/session/authorize", json={"sha256": preview["sha256"]})
    assert response.status_code == 422


def test_requests_without_a_session_or_with_bad_data(client: TestClient) -> None:
    assert client.get("/api/session/frame").status_code == 409
    assert client.post("/api/session/step", json={"circuit": EMPTY}).status_code == 422
    assert client.post("/api/session/otra", json={}).status_code == 404
    start(client)
    assert client.post("/api/session/settings", json={"mode": "gratis"}).status_code == 422
    big = {"roi": {"x": 0, "y": 0, "width": 9000, "height": 10}}
    assert client.post("/api/session/preview", json=big).status_code == 422
