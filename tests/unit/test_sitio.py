"""Sitio público: páginas completas, enlaces válidos y nada de terceros."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

pytest.importorskip("markdown_it")

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def build() -> ModuleType:
    spec = importlib.util.spec_from_file_location("sitio_build", ROOT / "sitio" / "build.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def site(build: ModuleType, tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("sitio")
    build.build_docs(output)
    return output


def test_every_guide_is_published(build: ModuleType) -> None:
    guides = {f"docs/guias/{path.name}" for path in (ROOT / "docs/guias").glob("*.md")}
    assert guides <= set(build.TARGETS)


def test_local_links_and_anchors_exist(site: Path) -> None:
    for page in site.rglob("*.html"):
        text = page.read_text("utf-8")
        for link in re.findall(r'(?:href|src)="([^"]*)"', text):
            if re.match(r"https://|data:", link) or link.endswith("demo/"):
                continue
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            assert target.is_file(), f"{page.name}: {link}"
            if anchor:
                assert f'id="{anchor}"' in target.read_text("utf-8"), f"{page.name}: {link}"


def test_pages_load_nothing_from_other_sites(site: Path) -> None:
    for page in site.rglob("*.html"):
        text = page.read_text("utf-8")
        assert "default-src 'none'; script-src 'self'" in text
        assert not re.search(r'<(?:script|img|link)[^>]*(?:src|href)="https?:', text)
        assert "$" + "{" not in text


def test_markdown_cannot_insert_html(build: ModuleType) -> None:
    page = build.PAGES[1]
    _, body, _ = build.render_markdown("# T\n\n<script>x</script> [a](javascript:x)", page)
    assert "<script>" not in body
    assert 'href="javascript' not in body


def test_broken_link_stops_the_build(build: ModuleType) -> None:
    with pytest.raises(ValueError, match="no existe"):
        build.render_markdown("# T\n\n[a](nada.md)", build.PAGES[1])
