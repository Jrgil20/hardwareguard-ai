"""Detección de cambios con imágenes sintéticas."""

from __future__ import annotations

from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

from hardwareguard.adapters.camera import CameraError, CameraSource, FolderSource
from hardwareguard.adapters.change_detection import OpenCvChangeDetector
from hardwareguard.application.observation import Frame, Observation
from hardwareguard.cli import main


def board(wire: bool = False, light: int = 0, noise: int = 0, seed: int = 0):
    image = np.full((720, 1280, 3), 205, np.uint8)
    for x in range(80, 1200, 24):
        for y in range(120, 620, 24):
            cv2.circle(image, (x, y), 4, (70, 70, 70), -1)
    if wire:
        cv2.line(image, (200, 192), (440, 360), (30, 30, 200), 7)
    if noise:
        grain = np.random.default_rng(seed).normal(0, noise, image.shape)
        image = np.clip(image + grain, 0, 255).astype(np.uint8)
    return np.clip(image.astype(np.int16) + light, 0, 255).astype(np.uint8)


def reviewed_detector() -> OpenCvChangeDetector:
    detector = OpenCvChangeDetector()
    detector.observe(Frame(0, board()))
    detector.observe(Frame(1, board()))
    detector.mark_reviewed(Frame(1, board()))
    detector.mark_framed(Frame(1, board()))
    return detector


def observe(detector: OpenCvChangeDetector, *images) -> Observation:
    results = [detector.observe(Frame(i, image)) for i, image in enumerate(images)]
    return results[-1]


def test_first_image_counts_as_change_and_needs_stability() -> None:
    detector = OpenCvChangeDetector()

    first = detector.observe(Frame(0, board()))
    second = detector.observe(Frame(1, board()))

    assert first.changed and not first.stable and not first.reframed
    assert second.changed and second.ready


def test_new_wire_is_detected_once_still() -> None:
    detector = reviewed_detector()

    moving = observe(detector, board(wire=True))
    still = observe(detector, board(wire=True))

    assert moving.changed and not moving.stable
    assert still.changed and still.ready and not still.reframed


@pytest.mark.parametrize(
    "image", [board(), board(light=18), board(noise=6, seed=3)], ids=["igual", "luz", "ruido"]
)
def test_light_and_noise_are_not_changes(image) -> None:
    assert not observe(reviewed_detector(), image, image).changed


def test_blurred_image_is_not_ready() -> None:
    blurred = cv2.GaussianBlur(board(wire=True), (61, 61), 0)

    assert not observe(reviewed_detector(), blurred, blurred).ready


def test_moved_camera_is_reported() -> None:
    moved = np.roll(board(), (11, 13), axis=(0, 1))
    another_scene = np.full((720, 1280, 3), 205, np.uint8)
    another_scene[:, :640] = 60
    another_scene[::8] = 0

    assert observe(reviewed_detector(), moved, moved).reframed
    assert observe(reviewed_detector(), another_scene, another_scene).reframed


def test_folder_and_video_sources(tmp_path: Path) -> None:
    writer = cv2.VideoWriter(
        str(tmp_path / "v.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 10, (1280, 720)
    )
    for index in range(3):
        cv2.imwrite(str(tmp_path / f"{index}.png"), board())
        writer.write(board())
    writer.release()

    assert [f.index for f in FolderSource(tmp_path).frames()] == [0, 1, 2]
    assert len(list(CameraSource(tmp_path / "v.avi").frames())) == 3


def test_source_errors(tmp_path: Path) -> None:
    (tmp_path / "bad.png").write_bytes(b"no es una imagen")

    for source in (
        FolderSource(tmp_path),
        FolderSource(tmp_path / "missing"),
        CameraSource(tmp_path / "missing.avi"),
    ):
        with pytest.raises(CameraError):
            list(source.frames())


def test_watch_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    images = [board(), board(), board(wire=True), board(wire=True), board(wire=True)]
    for index, image in enumerate(images):
        cv2.imwrite(str(tmp_path / f"{index}.png"), image)

    code = main(["watch", "--images", str(tmp_path)])

    lines = capsys.readouterr().out.splitlines()
    assert code == 0
    assert lines == [
        "Imagen 0: hay movimiento",
        "Imagen 1: cambio listo para revisar",
        "Imagen 2: hay movimiento",
        "Imagen 3: cambio listo para revisar",
        "Imagen 4: sin cambios",
    ]
