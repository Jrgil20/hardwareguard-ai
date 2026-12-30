"""Simulación completa de la demo, sin servidor ni Tesseract."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("cv2")

from hardwareguard.web.demo import Demo

SETTINGS = {"mode": "continuous", "unit": "tokens", "session_limit": 5000, "month_limit": 5000}
EMPTY = {"schema_version": 1, "components": [], "nets": []}
FULL = {"roi": {"x": 0, "y": 0, "width": 1280, "height": 720}}


def call(demo: Demo, action: str, body: object = None) -> dict:
    raw = None if body is None else json.dumps(body)
    return json.loads(demo.call(f"/api/session/{action}", raw))


def test_simulation_covers_the_note_and_reaches_a_proposal() -> None:
    demo = Demo()
    call(demo, "start", SETTINGS)
    preview = call(demo, "preview", FULL)["data"]
    assert preview["masked_words"] == 1
    assert call(demo, "authorize", {"sha256": preview["sha256"]})["data"]["authorized"]
    assert call(demo, "step", {"circuit": EMPTY})["data"]["status"] == "reviewed"
    assert call(demo, "changes", {"circuit": EMPTY})["data"]["changes"]
    assert call(demo, "frame")["data"].startswith("data:image/jpeg;base64,")


@pytest.mark.parametrize("source", ["photo", "camera"])
def test_real_sources_are_rejected(source: str) -> None:
    extra = {"photo": "AAAA"} if source == "photo" else {"address": "http://192.168.1.5/video"}
    result = call(Demo(), "start", {**SETTINGS, "source": source, **extra})
    assert "no está disponible en la demo" in result["error"]
