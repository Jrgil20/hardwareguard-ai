"""Cámaras en directo: USB, integradas o de red.

Cada cámara acepta lo que quiere: OpenCV avisa de que un ajuste puede aceptarse sin aplicarse.
Por eso aquí solo se confía en las imágenes recibidas, nunca en las propiedades declaradas.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import cv2
import numpy as np

from hardwareguard.application.observation import Frame

from .camera import CameraError
from .change_detection import OpenCvChangeDetector

MAX_SIDE = 1920
_MIN_SIDE = 480
_PREFERRED = (1920, 1080)
_NETWORK_TIMEOUT_MS = 8000
_MAX_RETRY_WAIT = 8.0
_WARM_UP = 3.0
_BACKENDS = {
    "win32": (cv2.CAP_MSMF, cv2.CAP_DSHOW),
    "darwin": (cv2.CAP_AVFOUNDATION,),
    "linux": (cv2.CAP_V4L2,),
}
_TURNS = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}
Opener = Callable[[int | str], cv2.VideoCapture]


def check_address(address: str) -> str:
    """El mensaje no repite la dirección: puede llevar usuario y contraseña."""
    try:
        parts = urlsplit(address)
        valid = parts.scheme in {"http", "https", "rtsp"} and bool(parts.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise CameraError("la dirección de la cámara debe empezar por http://, https:// o rtsp://")
    return address


def open_capture(source: int | str) -> cv2.VideoCapture:
    """Abre la cámara con la primera combinación que entregue una imagen de verdad."""
    if isinstance(source, str):
        timeouts = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, cv2.CAP_PROP_READ_TIMEOUT_MSEC]
        parameters = [value for name in timeouts for value in (name, _NETWORK_TIMEOUT_MS)]
        capture = cv2.VideoCapture(check_address(source), cv2.CAP_FFMPEG, parameters)
        if _delivers(capture):
            return capture
        capture.release()
        raise CameraError("la cámara de red no responde; comprueba la dirección y la red")

    for backend in _BACKENDS.get(sys.platform, (cv2.CAP_ANY,)):
        # Algunas cámaras se abren con la resolución pedida, pero no entregan nada.
        for ask_for_detail in (True, False):
            capture = cv2.VideoCapture(source, backend)
            if ask_for_detail and capture.isOpened():
                _ask_for_detail(capture)
            if _delivers(capture):
                return capture
            capture.release()
    raise CameraError(
        "no se pudo abrir la cámara; comprueba que esté conectada, que otra app no la use y "
        "que el sistema permita usarla"
    )


def _ask_for_detail(capture: cv2.VideoCapture) -> None:
    # Sin comprimir, muchas webcams USB 2 bajan a unas pocas imágenes por segundo.
    capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc(*"MJPG"))
    capture.set(cv2.CAP_PROP_FRAME_WIDTH, _PREFERRED[0])
    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, _PREFERRED[1])


def _delivers(capture: cv2.VideoCapture) -> bool:
    return capture.isOpened() and any(capture.read()[0] for _ in range(3))


def normalize(pixels: np.ndarray, rotation: int = 0) -> np.ndarray:
    """Color de 8 bits, girada y con un tamaño máximo, venga de donde venga."""
    if pixels.dtype != np.uint8:
        pixels = cv2.normalize(pixels, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
    if pixels.ndim == 2 or pixels.shape[2] == 1:
        pixels = cv2.cvtColor(pixels, cv2.COLOR_GRAY2BGR)
    elif pixels.shape[2] == 4:
        pixels = cv2.cvtColor(pixels, cv2.COLOR_BGRA2BGR)
    if rotation:
        pixels = cv2.rotate(pixels, _TURNS[rotation])
    scale = MAX_SIDE / max(pixels.shape[:2])
    if scale < 1:
        pixels = cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return pixels


def image_problems(pixels: np.ndarray) -> list[str]:
    """Motivos visibles por los que una imagen puede no servir. Avisan, no bloquean."""
    height, width = pixels.shape[:2]
    small = cv2.resize(pixels, (160, 120), interpolation=cv2.INTER_AREA)
    problems = []
    if min(height, width) < _MIN_SIDE:
        problems.append(f"Resolución baja ({width}×{height}): quizá no se distingan los cables.")
    if small.mean() < 25:
        problems.append("La imagen está casi negra. Revisa la tapa, la luz o el permiso de cámara.")
    elif (small.min(axis=2) > 250).mean() > 0.25:
        problems.append("Hay demasiada luz o reflejos. Cambia el ángulo o baja la luz.")
    elif np.ptp(small.astype(np.int16), axis=2).mean() < 1:
        problems.append("La imagen no tiene color. Puede ser una cámara infrarroja: prueba otra.")
    return problems


class CameraFeed:
    """Lee sin parar para que ``advance`` dé la imagen actual y no una acumulada.

    Si la cámara se desconecta, reintenta en segundo plano. ``connection`` cambia al volver,
    porque podría ser otra cámara: la autorización anterior ya no vale.
    """

    total = None

    def __init__(
        self,
        source: int | str,
        rotation: int = 0,
        *,
        timeout: float = 10,
        opener: Opener = open_capture,
    ) -> None:
        self._source = source
        self._rotation = rotation
        self._timeout = timeout
        self._opener = opener
        self._ready = threading.Condition()
        self._latest: tuple[int, np.ndarray] | None = None
        self._stopped = threading.Event()
        self.position = -1
        self.connection = 0
        self._thread = threading.Thread(target=self._read, args=[opener(source)], daemon=True)
        self._thread.start()
        try:
            self._warm_up()
        except CameraError:
            self.close()
            raise

    @property
    def description(self) -> str:
        height, width = self.current.pixels.shape[:2]
        return f"Cámara en directo, {width}×{height}"

    def advance(self) -> None:
        with self._ready:
            self._latest = None
            if not self._ready.wait_for(lambda: self._latest is not None, self._timeout):
                raise CameraError(
                    "la cámara no envía imágenes; revisa la conexión, se está reintentando"
                )
            self.connection, pixels = self._latest
        self.position += 1
        self.current = Frame(self.position, pixels)

    def close(self) -> None:
        self._stopped.set()
        self._thread.join(timeout=2)

    def _warm_up(self) -> None:
        """Las primeras imágenes suelen salir negras mientras se ajusta la exposición."""
        limit = time.monotonic() + _WARM_UP
        self.advance()
        steady = 0
        while steady < 3 and time.monotonic() < limit:
            before = self.current.pixels.mean()
            self.advance()
            now = self.current.pixels.mean()
            steady = steady + 1 if now > 10 and abs(now - before) < 2 else 0

    def _read(self, capture: cv2.VideoCapture) -> None:
        connection = 0
        while not self._stopped.is_set():
            ok, pixels = capture.read()
            if ok and pixels is not None and pixels.size:
                image = normalize(pixels, self._rotation)
                with self._ready:
                    self._latest = connection, image
                    self._ready.notify_all()
                continue
            capture.release()
            again = self._reopen()
            if again is None:
                return
            capture = again
            connection += 1
        capture.release()

    def _reopen(self) -> cv2.VideoCapture | None:
        wait = 0.5
        while not self._stopped.wait(wait):
            try:
                return self._opener(self._source)
            except CameraError:
                wait = min(wait * 2, _MAX_RETRY_WAIT)
        return None


@dataclass(frozen=True, slots=True)
class CameraInfo:
    index: int
    name: str
    width: int
    height: int
    sample: np.ndarray


def list_cameras(opener: Opener = open_capture) -> list[CameraInfo]:
    """Enciende un momento cada cámara conectada. Las imágenes no se guardan."""
    found = []
    misses = 0
    for index, name in _candidates():
        try:
            feed = CameraFeed(index, timeout=5, opener=opener)
        except CameraError:
            misses += 1
            if name is None and misses == 2:
                break
            continue
        feed.close()
        pixels = feed.current.pixels
        height, width = pixels.shape[:2]
        found.append(CameraInfo(index, name or f"Cámara {index}", width, height, pixels))
    return found


def _candidates() -> list[tuple[int, str | None]]:
    if sys.platform != "linux":
        return [(index, None) for index in range(8)]
    devices = []
    for device in Path("/sys/class/video4linux").glob("video*"):
        try:
            name = (device / "name").read_text("utf-8", "replace").strip()
        except OSError:
            name = device.name
        devices.append((int(device.name.removeprefix("video")), name or device.name))
    return sorted(devices)


@dataclass(frozen=True, slots=True)
class CameraReport:
    width: int
    height: int
    rate: float
    """Imágenes por segundo recibidas de verdad."""
    noise: float
    sharpness: float
    false_changes: float
    """Fracción de comprobaciones que vieron un cambio en una escena quieta."""
    problems: tuple[str, ...]


def measure(feed: CameraFeed, seconds: float = 10, pause: float = 0.5) -> CameraReport:
    """Mide una escena quieta con el mismo detector que usa la sesión."""
    count, begin = 0, time.monotonic()
    while count < 30 and time.monotonic() - begin < 3:
        feed.advance()
        count += 1
    rate = count / max(time.monotonic() - begin, 1e-6)

    detector = OpenCvChangeDetector()
    detector.observe(feed.current)
    feed.advance()
    detector.observe(feed.current)
    detector.mark_reviewed(feed.current)
    checks, changes = 0, 0
    begin = time.monotonic()
    while not checks or time.monotonic() - begin < seconds:
        time.sleep(pause)
        feed.advance()
        changes += detector.observe(feed.current).changed
        checks += 1

    height, width = feed.current.pixels.shape[:2]
    problems = image_problems(feed.current.pixels)
    if rate < 5:
        problems.append("Llegan pocas imágenes por segundo. Prueba otro puerto USB, red o más luz.")
    if detector.noise > 4:
        problems.append("Hay mucho ruido: un cable fino puede pasar inadvertido. Añade luz.")
    if detector.sharpness < 20:
        problems.append("La imagen tiene poco detalle. Enfoca o acerca la cámara.")
    if changes:
        problems.append("Se vieron cambios sin tocar nada. Fija la cámara y evita luz parpadeante.")
    return CameraReport(
        width,
        height,
        rate,
        detector.noise,
        detector.sharpness,
        changes / checks,
        tuple(problems),
    )
