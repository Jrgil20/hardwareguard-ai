"""Otro usuario del mismo equipo no puede usar la web local."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("starlette")

from starlette.testclient import TestClient

from hardwareguard.adapters.settings import SettingsStore
from hardwareguard.web.access import Access
from hardwareguard.web.server import create_app
from hardwareguard.web.settings import SettingsPanel

BASE = "http://127.0.0.1:8765"


@pytest.fixture
def access() -> Access:
    return Access(8765)


@pytest.fixture
def client(access: Access, tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(access, None, SettingsPanel(SettingsStore(tmp_path)))
    with TestClient(app, base_url=BASE) as client:
        yield client


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/settings"),
        ("GET", "/api/session/frame"),
        ("GET", "/api/examples"),
        ("POST", "/api/settings/save"),
        ("POST", "/api/review"),
        ("GET", "/no-existe"),
        ("GET", "/static"),
    ],
)
def test_nothing_works_without_the_link(client: TestClient, method: str, path: str) -> None:
    body = {"version": 1} if method == "POST" else None
    response = client.request(method, path, json=body, follow_redirects=False)
    assert response.status_code == 401
    assert "terminal" in response.json()["error"]


def test_page_without_the_link_explains_what_to_do(client: TestClient, access: Access) -> None:
    response = client.get("/")
    assert response.status_code == 401
    assert "enlace de la terminal" in response.text
    assert "codigo=" not in response.text
    assert client.get("/static/style.css").status_code == 200


def test_link_opens_the_page_with_a_protected_cookie(client: TestClient, access: Access) -> None:
    response = client.get(access.url)
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Strict" in cookie
    assert access.url.partition("codigo=")[2] not in cookie + response.text
    assert client.get("/").status_code == 200
    assert client.get("/api/settings").status_code == 200


@pytest.mark.parametrize("code", ["", "malo", "ñ", "%00", "a" * 5000])
def test_wrong_codes_are_rejected(client: TestClient, code: str) -> None:
    response = client.get("/", params={"codigo": code})
    assert response.status_code == 401
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("value", ["", "malo", '"', "=;=", "\\303"])
def test_wrong_cookies_are_rejected(client: TestClient, access: Access, value: str) -> None:
    headers = {"Cookie": f"{access.cookie}={value}"}
    assert client.get("/api/settings", headers=headers).status_code == 401


def test_the_code_is_not_accepted_as_a_cookie_or_on_other_routes(
    client: TestClient, access: Access
) -> None:
    code = access.url.partition("codigo=")[2]
    assert client.get("/api/settings", params={"codigo": code}).status_code == 401
    headers = {"Cookie": f"{access.cookie}={code}"}
    assert client.get("/api/settings", headers=headers).status_code == 401


def test_repeated_launch_link_closes_every_session(tmp_path: Path) -> None:
    new_links: list[str] = []
    access = Access(8765, new_links.append)
    app = create_app(access, None, SettingsPanel(SettingsStore(tmp_path)))
    old_link, launch = access.url, access.launch_url
    with TestClient(app, base_url=BASE) as first, TestClient(app, base_url=BASE) as second:
        assert first.get(launch).status_code == 200
        assert first.get("/api/settings").status_code == 200

        assert second.get(launch).status_code == 401

        assert first.get("/api/settings").status_code == 401
        assert second.get(old_link).status_code == 401
        assert first.get(new_links[0]).status_code == 200
        assert first.get("/api/settings").status_code == 200
        # Repetirlo otra vez ya no molesta a nadie.
        assert second.get(launch).status_code == 401
        assert first.get("/api/settings").status_code == 200
        assert len(new_links) == 1


def test_every_run_has_its_own_codes() -> None:
    codes = {link for access in (Access(1), Access(1)) for link in (access.url, access.launch_url)}
    assert len(codes) == 4


def test_other_sites_are_rejected_even_with_the_cookie(client: TestClient, access: Access) -> None:
    client.get(access.url)
    headers = {"Origin": "https://evil.example"}
    response = client.post("/api/settings/save", json={"version": 1}, headers=headers)
    assert response.status_code == 403
