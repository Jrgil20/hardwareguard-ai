"""Cámaras distintas: tamaños, formatos, desconexiones y una cámara de red falsa."""

from __future__ import annotations

import base64
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

from hardwareguard.adapters import live_camera
from hardwareguard.adapters.camera import CameraError
from hardwareguard.adapters.change_detection import OpenCvChangeDetector
from hardwareguard.adapters.live_camera import (
    CameraFeed,
    image_problems,
    list_cameras,
    measure,
    normalize,
    open_capture,
)
from hardwareguard.application.observation import Frame
from hardwareguard.cli import main


def scene(width: int = 640, height: int = 480, noise: float = 0, seed: int = 0):
    image = np.full((height, width, 3), (170, 190, 205), np.uint8)
    for x in range(20, width, 24):
        cv2.line(image, (x, 0), (x, height), (40, 40, 60), 2)
    if noise:
        grain = np.random.default_rng(seed).normal(0, noise, image.shape)
        image = np.clip(image + grain, 0, 255).astype(np.uint8)
    return image


class FakeCapture:
    """Entrega ``images`` en orden y repite la última; ``None`` corta la conexión."""

    def __init__(self, *images: object) -> None:
        self.images = list(images)
        self.released = False
        self.asked: dict[int, float] = {}

    def isOpened(self) -> bool:
        return True

    def set(self, name: int, value: float) -> bool:
        self.asked[name] = value
        return True

    def read(self) -> tuple[bool, object]:
        time.sleep(0.005)
        image = self.images.pop(0) if len(self.images) > 1 else self.images[0]
        return image is not None, image

    def release(self) -> None:
        self.released = True


def opener(*captures: FakeCapture) -> Callable[[object], FakeCapture]:
    waiting = list(captures)

    def open_(source: object) -> FakeCapture:
        if not waiting:
            raise CameraError("no hay cámara")
        return waiting.pop(0)

    return open_


@pytest.mark.parametrize(
    ("pixels", "rotation", "shape"),
    [
        (scene(3840, 2160), 0, (1080, 1920, 3)),
        (scene(640, 480), 90, (640, 480, 3)),
        (scene()[:, :, 0], 0, (480, 640, 3)),
        (cv2.cvtColor(scene(), cv2.COLOR_BGR2BGRA), 180, (480, 640, 3)),
        (scene()[:, :, 0].astype(np.uint16) * 200, 0, (480, 640, 3)),
    ],
    ids=["4k", "girada", "gris", "transparencia", "16 bits"],
)
def test_every_format_ends_up_the_same(pixels, rotation: int, shape: tuple) -> None:
    result = normalize(pixels, rotation)
    assert result.shape == shape
    assert result.dtype == np.uint8


def test_problems_are_explained() -> None:
    assert image_problems(scene()) == []
    assert "Resolución baja (320×240)" in image_problems(scene(320, 240))[0]
    assert "negra" in image_problems(np.zeros((480, 640, 3), np.uint8))[0]
    assert "luz" in image_problems(np.full((480, 640, 3), 255, np.uint8))[0]
    gray = cv2.cvtColor(scene()[:, :, 0], cv2.COLOR_GRAY2BGR)
    assert "infrarroja" in image_problems(gray)[0]


def test_dark_first_images_are_skipped() -> None:
    dark = np.zeros((480, 640, 3), np.uint8)
    feed = CameraFeed(0, opener=opener(FakeCapture(dark, dark, dark, scene())))
    feed.close()
    assert feed.current.pixels.mean() > 100
    assert feed.description == "Cámara en directo, 640×480"


def test_reconnection_is_reported() -> None:
    first = FakeCapture(*[scene()] * 60, None)
    feed = CameraFeed(0, timeout=5, opener=opener(first, FakeCapture(scene(1280, 720))))
    try:
        assert feed.connection == 0
        limit = time.monotonic() + 5
        while feed.connection == 0 and time.monotonic() < limit:
            feed.advance()
        assert feed.connection == 1
        assert first.released
        assert feed.current.pixels.shape == (720, 1280, 3)
    finally:
        feed.close()


def test_lost_camera_is_an_error_and_closing_stops_retries() -> None:
    feed = CameraFeed(0, timeout=0.3, opener=opener(FakeCapture(*[scene()] * 20, None)))
    with pytest.raises(CameraError, match="reintentando"):
        for _ in range(100):
            feed.advance()
    feed.close()
    assert not feed._thread.is_alive()


def test_falls_back_when_the_preferred_mode_sends_nothing(monkeypatch) -> None:
    opened = []

    def capture(*args: object) -> FakeCapture:
        opened.append(FakeCapture(None if not opened else scene()))
        return opened[-1]

    monkeypatch.setattr(cv2, "VideoCapture", capture)
    assert open_capture(0) is opened[1]
    assert opened[0].asked[cv2.CAP_PROP_FRAME_WIDTH] == 1920
    assert opened[0].released
    assert opened[1].asked == {}


def test_list_skips_devices_that_do_not_open(monkeypatch) -> None:
    monkeypatch.setattr(live_camera, "_candidates", lambda: [(0, "Interna"), (1, "Metadatos")])
    [camera] = list_cameras(opener(FakeCapture(scene())))
    assert (camera.index, camera.name, camera.width, camera.height) == (0, "Interna", 640, 480)


@pytest.mark.parametrize("address", ["file:///etc/passwd", "/dev/video0", "http://", "http://[x"])
def test_addresses_must_be_network_ones(address: str) -> None:
    with pytest.raises(CameraError, match="empezar por"):
        open_capture(address)


# Detector


def test_other_resolution_needs_a_new_permission_even_with_the_same_shape() -> None:
    detector = OpenCvChangeDetector()
    detector.observe(Frame(0, scene(1280, 960)))
    detector.mark_framed(Frame(0, scene(1280, 960)))
    half = cv2.resize(scene(1280, 960), (640, 480), interpolation=cv2.INTER_AREA)
    assert detector.observe(Frame(1, half)).reframed


def test_noisy_camera_ignores_its_noise_but_sees_a_wire() -> None:
    detector = OpenCvChangeDetector()
    for seed in range(5):
        frame = Frame(seed, scene(noise=30, seed=seed))
        detector.observe(frame)
    detector.mark_reviewed(frame)
    assert detector.noise > 4
    assert not any(
        detector.observe(Frame(seed, scene(noise=30, seed=seed))).changed for seed in range(5, 15)
    )
    wired = scene(noise=30, seed=99)
    cv2.line(wired, (100, 100), (400, 300), (30, 30, 200), 6)
    assert detector.observe(Frame(20, wired)).changed


def test_moving_camera_is_not_mistaken_for_noise() -> None:
    detector = OpenCvChangeDetector()
    for index in range(4):
        moved = np.roll(scene(), index * 11, axis=1)
        assert not detector.observe(Frame(index, moved)).stable


def test_soft_camera_works_after_its_framing_is_accepted() -> None:
    soft = cv2.GaussianBlur(scene(), (25, 25), 0)
    detector = OpenCvChangeDetector()
    assert not detector.observe(Frame(0, soft)).sharp
    detector.mark_framed(Frame(0, soft))
    assert detector.observe(Frame(1, soft)).sharp
    assert not detector.observe(Frame(2, cv2.GaussianBlur(soft, (61, 61), 0))).sharp


# Cámara de red


class Stream(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=imagen")
        self.end_headers()
        data = cv2.imencode(".jpg", scene())[1].tobytes()
        head = f"--imagen\r\nContent-Type: image/jpeg\r\nContent-Length: {len(data)}\r\n\r\n"
        try:
            while True:
                self.wfile.write(head.encode() + data + b"\r\n")
                time.sleep(0.02)
        except OSError:
            pass


@pytest.fixture
def network_camera() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stream)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://user:clave-secreta@127.0.0.1:{server.server_port}/video"
    server.shutdown()


def test_network_camera_can_be_measured(network_camera: str) -> None:
    feed = CameraFeed(network_camera)
    try:
        report = measure(feed, seconds=0.5, pause=0.1)
    finally:
        feed.close()
    assert (report.width, report.height) == (640, 480)
    assert report.rate > 5
    assert report.false_changes == 0
    assert report.problems == ()


def test_unreachable_network_camera_does_not_reveal_its_password(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["cameras", "--url", "http://user:clave-secreta@127.0.0.1:9/video"]) == 2
    output = capsys.readouterr()
    assert "no responde" in output.err
    assert "clave-secreta" not in output.out + output.err


# Sesión web


def test_reconnected_camera_needs_permission_again(tmp_path: Path, monkeypatch) -> None:
    pytest.importorskip("starlette")
    from hardwareguard.adapters.settings import Settings, SettingsStore, VisionSettings
    from hardwareguard.web import session as web

    class NoText:
        def read(self, image: object) -> list:
            return []

    class Feed:
        total, description, position, connection = None, "Cámara", 0, 0
        current = Frame(0, scene())

        def __init__(self, source: object, rotation: int) -> None:
            assert (source, rotation) == ("rtsp://camara/1", 90)

        def advance(self) -> None:
            self.position += 1
            self.connection = 1 if self.position == 2 else self.connection

        def close(self) -> None:
            pass

    monkeypatch.setattr(web, "CameraFeed", Feed)
    store = SettingsStore(tmp_path)
    url = "http://localhost:1/v1"
    store.save(Settings(vision=VisionSettings(base_url=url, model="m")))
    panel = web.SessionPanel(tmp_path, store, NoText())

    def ask(action: str, **body: object) -> dict:
        import json

        return panel.handle(action, json.dumps(body).encode())

    limits = {"mode": "manual", "unit": "tokens", "session_limit": 0, "month_limit": 0}
    ask("start", **limits, source="camera", address="rtsp://camara/1", rotation=90)
    empty = {"schema_version": 1, "components": [], "nets": []}
    area = {"x": 0, "y": 0, "width": 640, "height": 480}

    def allow() -> dict:
        return ask("authorize", sha256=ask("preview", roi=area)["sha256"])

    allow()
    assert ask("step", circuit=empty)["authorized"]
    lost = ask("step", circuit=empty)
    assert not lost["authorized"]
    assert lost["reconnected"]
    assert not allow()["reconnected"]


def test_camera_search_returns_thumbnails(tmp_path: Path, monkeypatch) -> None:
    pytest.importorskip("starlette")
    from hardwareguard.adapters.settings import SettingsStore
    from hardwareguard.web import session as web

    found = [live_camera.CameraInfo(2, "USB", 640, 480, scene())]
    monkeypatch.setattr(web, "list_cameras", lambda: found)
    [camera] = web.SessionPanel(tmp_path, SettingsStore(tmp_path)).handle("cameras", b"{}")[
        "cameras"
    ]
    assert (camera["index"], camera["name"]) == (2, "USB")
    data = base64.b64decode(camera["image"].partition(",")[2])
    assert cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR).shape == (180, 240, 3)
