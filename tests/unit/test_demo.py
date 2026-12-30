"""Demo pública: mismas respuestas que la API local y nada más."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

from hardwareguard.web.demo import Demo

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def build() -> ModuleType:
    spec = importlib.util.spec_from_file_location("demo_build", ROOT / "demo" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def call(path: str, body: object = None) -> dict:
    return json.loads(Demo().call(path, None if body is None else json.dumps(body)))


def test_examples_are_reviewed_with_the_real_rules() -> None:
    example = call("/api/examples")["data"][0]["circuit"]
    result = call("/api/review?level=expert", example)["data"]
    assert "HG002" in json.dumps(result)


def test_catalog_and_settings_load() -> None:
    assert "ESP32-WROOM-32" in call("/api/catalog")["data"]
    assert call("/api/settings")["data"]["settings"]["limits"]["session"] == 0


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/settings", {"key": "secreta"}),
        ("/api/settings/provider", {"key": "secreta"}),
        ("/api/session/cameras", {}),
        ("/api/session/start/../cameras", {}),
        ("/api/review?level=dios", {}),
        ("/api/review", {"nets": "roto"}),
        ("/otra", None),
    ],
)
def test_everything_else_is_rejected(path: str, body: object) -> None:
    result = call(path, body)
    assert set(result) == {"error"}
    assert "secreta" not in result["error"]


def test_editor_does_not_need_a_server_or_images() -> None:
    code = (
        "import sys; from hardwareguard.web.demo import Demo; Demo().call('/api/catalog', None); "
        "print([m for m in ('cv2', 'numpy', 'starlette', 'uvicorn') if m in sys.modules])"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.strip() == "[]"


def test_page_is_relative_and_only_talks_to_itself(build: ModuleType) -> None:
    source = (ROOT / "src/hardwareguard/web/static/index.html").read_text("utf-8")
    page = build.demo_page(source)
    assert 'src="/' not in page
    assert 'href="/' not in page
    assert "connect-src 'self';" in page
    assert "'unsafe-inline'" not in page
    with pytest.raises(ValueError, match="cambió"):
        build.demo_page(page)


def test_bundle_has_code_but_no_interface(build: ModuleType, tmp_path: Path) -> None:
    build.write_python(tmp_path / "a.zip")
    build.write_python(tmp_path / "b.zip")
    names = zipfile.ZipFile(tmp_path / "a.zip").namelist()
    assert "hardwareguard/web/demo.py" in names
    assert not [name for name in names if "static" in name]
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()


def test_altered_download_is_rejected(
    build: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "x.js").write_text("alterado")
    monkeypatch.setattr(build, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(build, "PYODIDE", tmp_path.as_uri() + "/")
    with pytest.raises(ValueError, match="huella"):
        build.download("x.js", "0" * 64, tmp_path / "salida")
