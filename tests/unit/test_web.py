"""Interfaz web local."""

from __future__ import annotations

import base64
from collections.abc import Iterator

import pytest

pytest.importorskip("starlette")

from starlette.testclient import TestClient

from hardwareguard.contracts.circuit import MAX_INPUT_BYTES
from hardwareguard.web.access import Access
from hardwareguard.web.server import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    access = Access(8765)
    with TestClient(create_app(access), base_url="http://127.0.0.1:8765") as client:
        client.get(access.url)
        yield client


def test_page_and_assets_load(client: TestClient) -> None:
    page = client.get("/")

    assert page.status_code == 200
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert "font-src 'self'" in page.headers["content-security-policy"]
    files = ("app", "camera", "circuit", "dom", "editor", "report", "schematic")
    for path in [*(f"{name}.js" for name in files), "style.css", "fonts/atkinson-next.woff2"]:
        assert client.get(f"/static/{path}").status_code == 200, path


def test_every_example_can_be_reviewed(client: TestClient) -> None:
    for example in client.get("/api/examples").json():
        response = client.post("/api/review?level=beginner", json=example["circuit"])

        assert response.status_code == 200
        assert response.json()["level"] == "beginner"


def test_invalid_circuit_and_level(client: TestClient) -> None:
    assert client.post("/api/review", json={"schema_version": 1}).status_code == 422
    assert client.post("/api/review?level=otro", json={}).status_code == 422


def test_large_body_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/review",
        content=b" " * (MAX_INPUT_BYTES + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413


@pytest.mark.parametrize(
    "headers",
    [{"Host": "evil.example:8765"}, {"Origin": "https://evil.example"}, {"Origin": "null"}],
    ids=["host ajeno", "origen ajeno", "origen nulo"],
)
def test_other_sites_cannot_call_the_server(client: TestClient, headers: dict[str, str]) -> None:
    assert client.post("/api/review", json={}, headers=headers).status_code == 403


def test_simple_cross_site_forms_are_rejected(client: TestClient) -> None:
    response = client.post("/api/review", content="{}", headers={"Content-Type": "text/plain"})

    assert response.status_code == 415


@pytest.mark.parametrize("path", ["/static/../server.py", "/static/%2e%2e/server.py"])
def test_static_files_cannot_escape_their_folder(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_wokwi_project_is_converted(client: TestClient) -> None:
    diagram = b'{"parts": [{"type": "wokwi-arduino-uno", "id": "uno"}], "connections": []}'
    body = {"file": base64.b64encode(diagram).decode()}

    response = client.post("/api/import", json=body)

    assert client.post("/api/review", json=response.json()["circuit"]).status_code == 200
    assert client.post("/api/import", json={"file": "e30="}).status_code == 422
    client.cookies.clear()
    assert client.post("/api/import", json=body).status_code == 401
