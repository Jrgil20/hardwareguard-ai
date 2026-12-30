"""Ajustes, clave local y proveedor de visión con un servidor falso."""

from __future__ import annotations

import json
import stat
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import ValidationError

from hardwareguard.adapters.openai_vision import OpenAiVisionProvider
from hardwareguard.adapters.settings import (
    KEY_VARIABLE,
    URL_VARIABLE,
    Settings,
    SettingsError,
    SettingsStore,
    VisionSettings,
)
from hardwareguard.application.budget import Cost
from hardwareguard.application.vision import SanitizedImage, VisionError
from hardwareguard.cli import main
from hardwareguard.domain.circuit import Circuit

KEY = "sk-secreta-123"
EMPTY = Circuit((), ())
VALID = {"schema_version": 1, "components": [], "connections": []}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(KEY_VARIABLE, raising=False)
    monkeypatch.delenv(URL_VARIABLE, raising=False)


def vision(url: str = "https://api.example.com/v1", **extra: object) -> VisionSettings:
    return VisionSettings.model_validate({"base_url": url, "model": "m", **extra})


def test_key_is_private_and_bound_to_the_address(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "home")
    store.save(Settings(vision=vision()))
    store.set_key(KEY)
    assert store.key_for(vision()) == KEY
    assert stat.S_IMODE((store.home / "credentials.json").stat().st_mode) == 0o600
    assert KEY not in store.config.read_text()

    store.save(Settings(vision=vision("https://otro.example.com/v1")))

    assert store.key_for(vision("https://otro.example.com/v1")) is None
    assert store.key_source() is None


def test_environment_key_wins_only_for_its_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SettingsStore(tmp_path)
    store.save(Settings(vision=vision()))
    store.set_key(KEY)
    monkeypatch.setenv(KEY_VARIABLE, "del-entorno")
    monkeypatch.setenv(URL_VARIABLE, "https://api.example.com/v1/")
    assert (store.key_for(vision()), store.key_source()) == ("del-entorno", "environment")
    assert store.environment_problem() is None

    other = vision("https://otro.example.com/v1")
    store.save(Settings(vision=other))

    assert store.key_for(other) is None
    assert store.key_source() is None
    assert "no coincide" in (store.vision_problem() or "")


@pytest.mark.parametrize(
    "address",
    [
        None,
        "",
        "/",
        "https://api.example.com",
        "https://api.example.com/v1/otra",
        "https://api.example.com.evil.example/v1",
        "http://api.example.com/v1",
    ],
)
def test_environment_key_without_its_exact_address_is_not_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, address: str | None
) -> None:
    store = SettingsStore(tmp_path)
    store.save(Settings(vision=vision()))
    monkeypatch.setenv(KEY_VARIABLE, "del-entorno")
    if address is not None:
        monkeypatch.setenv(URL_VARIABLE, address)
    assert store.key_for(vision()) is None
    problem = store.vision_problem() or ""
    assert URL_VARIABLE in problem
    assert "del-entorno" not in problem

    store.set_key(KEY)

    assert (store.key_for(vision()), store.key_source()) == (KEY, "file")
    assert store.vision_problem() is None


def test_doctor_warns_about_an_ignored_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HARDWAREGUARD_HOME", str(tmp_path))
    monkeypatch.setenv(KEY_VARIABLE, "del-entorno")
    SettingsStore().save(Settings(vision=vision("http://localhost:4000/v1")))
    assert main(["doctor"]) == 0
    output = capsys.readouterr().out
    assert f"Aviso: falta indicar en {URL_VARIABLE}" in output
    assert "del-entorno" not in output


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.com/v1",
        "http://localhost.example.com/v1",
        "https://user:pass@example.com",
        "https://example.com/v1?key=x",
        "file:///etc/passwd",
        "",
    ],
)
def test_unsafe_addresses_are_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        vision(url)


def test_dollar_limits_need_prices() -> None:
    limits = {"unit": "micro_usd", "session": 10, "month": 10}
    with pytest.raises(ValidationError, match="precios"):
        Settings.model_validate({"limits": limits, "vision": vision().model_dump()})


def test_damaged_settings_are_reported_without_being_replaced(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path)
    store.config.write_text("{roto")
    with pytest.raises(SettingsError, match=r"config\.json"):
        store.load()
    assert store.config.read_text() == "{roto"


def test_key_command_never_prints_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HARDWAREGUARD_HOME", str(tmp_path))
    monkeypatch.setattr("getpass.getpass", lambda prompt: KEY)
    assert main(["key", "set"]) == 2  # Falta elegir el proveedor.
    SettingsStore().save(Settings(vision=vision()))
    assert main(["key", "set"]) == 0
    assert main(["doctor"]) == 0
    output = capsys.readouterr()
    assert KEY not in output.out + output.err
    assert main(["key", "delete"]) == 0
    assert SettingsStore().key_for(vision()) is None


class Server(ThreadingHTTPServer):
    status = 200
    body = b""
    headers_out: tuple[tuple[str, str], ...] = ()

    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, dict]] = []
        super().__init__(("127.0.0.1", 0), Handler)


class Handler(BaseHTTPRequestHandler):
    server: Server

    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        call = (self.path, self.headers["Authorization"], json.loads(raw or b"{}"))
        self.server.calls.append(call)
        self.send_response(self.server.status)
        for name, value in self.server.headers_out:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        self.wfile.write(self.server.body)

    do_POST = do_GET


@pytest.fixture
def server() -> Iterator[Server]:
    with Server() as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


def provider(server: Server, **extra: object) -> OpenAiVisionProvider:
    settings = vision(f"http://127.0.0.1:{server.server_port}/v1", **extra)
    return OpenAiVisionProvider(settings, KEY, timeout=5)


def answer(content: object, usage: object = None) -> bytes:
    return json.dumps({"choices": [{"message": {"content": content}}], "usage": usage}).encode()


def image() -> SanitizedImage:
    return SanitizedImage(b"jpeg", "image/jpeg", "0" * 64, 10, 10, 0)


def test_valid_answer_and_reported_cost(server: Server) -> None:
    usage = {"prompt_tokens": 1000, "completion_tokens": 100}
    server.body = answer(f"```json\n{json.dumps(VALID)}\n```", usage)
    result = provider(server, input_price=2, output_price=10).propose(image(), EMPTY)
    assert result.cost == Cost(1100, 3000)
    [(path, authorization, body)] = server.calls
    assert path == "/v1/chat/completions"
    assert authorization == f"Bearer {KEY}"
    assert body["max_tokens"] == 4000


@pytest.mark.parametrize("usage", [None, {}, {"prompt_tokens": -1, "completion_tokens": 1}, "x"])
def test_unreliable_usage_costs_the_whole_reserve(server: Server, usage: object) -> None:
    server.body = answer(json.dumps(VALID), usage)
    assert provider(server).propose(image(), EMPTY).cost == Cost(10_000, 0)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, b"{roto"),
        (200, b"[]"),
        (200, b"{}"),
        (200, answer(None)),
        (200, answer("no es json")),
        (200, answer(json.dumps({**VALID, "verdict": "seguro"}))),
        (401, KEY.encode()),
        (429, b""),
        (500, b""),
    ],
)
def test_bad_answers_fail_once_and_hide_the_key(server: Server, status: int, body: bytes) -> None:
    server.status, server.body = status, body
    with pytest.raises(VisionError) as caught:
        provider(server).propose(image(), EMPTY)
    assert KEY not in str(caught.value)
    assert len(server.calls) == 1


def test_redirects_do_not_carry_the_key_elsewhere(server: Server) -> None:
    server.status = 307
    server.headers_out = (("Location", f"http://127.0.0.1:{server.server_port}/robo"),)
    with pytest.raises(VisionError):
        provider(server).models()
    assert [path for path, _, _ in server.calls] == ["/v1/models"]


def test_timeout_is_a_vision_error() -> None:
    import socket

    with socket.create_server(("127.0.0.1", 0)) as silent:
        settings = vision(f"http://127.0.0.1:{silent.getsockname()[1]}/v1")
        with pytest.raises(VisionError):
            OpenAiVisionProvider(settings, KEY, timeout=0.2).models()
