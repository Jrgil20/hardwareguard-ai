"""Documentación, canales y versiones: lo que la guía 8 marca como comprobado."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from hardwareguard import cli

ROOT = Path(__file__).parents[2]
DOCS = ROOT / "docs"
PUBLISHED = sorted(p for p in DOCS.rglob("*.md") if "historico" not in p.parts)
PROMPT = (
    "https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/estable/docs/instalar-agente.md"
)


def _anchors(path: Path) -> set[str]:
    text = re.sub(r"```.*?```", "", path.read_text("utf-8"), flags=re.DOTALL)
    titles = re.findall(r"^#+ (.+)$", text, flags=re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


@pytest.mark.parametrize("page", PUBLISHED, ids=lambda path: path.name)
def test_published_links_exist_and_stay_inside_docs(page: Path) -> None:
    text = page.read_text("utf-8")
    assert "{{" not in text and "{%" not in text, "Jekyll lo interpretaría como plantilla"
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        if link.startswith("https://"):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / path).resolve() if path else page
        assert target in PUBLISHED, f"{link}: fuera del sitio, usa la dirección de GitHub"
        assert not anchor or anchor in _anchors(target), link


def test_repository_links_from_docs_exist() -> None:
    for page in [*PUBLISHED, DOCS / "index.html"]:
        for path in re.findall(
            r"Jrgil20/hardwareguard-ai/(?:(?:blob|tree)/main|estable)/([\w./-]+\w)",
            page.read_text("utf-8"),
        ):
            assert (ROOT / path).exists(), f"{page.name}: {path}"


def test_home_links_exist() -> None:
    text = (DOCS / "index.html").read_text("utf-8")
    for link in re.findall(r'(?:href|src)="([^"]+)"', text):
        target = DOCS / link
        if link.startswith("https://"):
            continue
        assert target.exists() or target.with_suffix(".md").exists(), link


def test_menu_lists_every_page() -> None:
    menu = re.findall(r"archivo: ([\w./-]+)", (DOCS / "_config.yml").read_text("utf-8"))
    pages = {path.relative_to(DOCS).as_posix() for path in PUBLISHED} | {"index.html"}
    assert set(menu) == pages
    assert len(menu) == len(pages)


def test_site_loads_nothing_from_other_sites() -> None:
    layout = (DOCS / "_layouts" / "default.html").read_text("utf-8")
    assert "default-src 'none'; script-src 'self'" in layout
    assert not re.search(r'<(?:script|img|link)[^>]*(?:src|href)="https?:', layout)
    fonts = ROOT / "src/hardwareguard/web/static/fonts"
    for font in fonts.iterdir():
        assert (DOCS / "assets/fonts" / font.name).read_bytes() == font.read_bytes()


def test_install_commands_use_the_stable_channel() -> None:
    plugin = ROOT / "plugins/hardwareguard"
    files = [
        *PUBLISHED,
        ROOT / "README.md",
        plugin / ".mcp.json",
        plugin / "skills/hardwareguard/SKILL.md",
    ]
    sources = [
        reference
        for file in files
        for reference in re.findall(
            r"git\+https://github\.com/Jrgil20/hardwareguard-ai(@[\w.]+)?", file.read_text("utf-8")
        )
    ]
    assert sources
    assert set(sources) == {"@estable"}


def test_agent_prompt_is_the_same_everywhere() -> None:
    prompts = set()
    for file in (ROOT / "README.md", DOCS / "instalar-agente.md", DOCS / "index.html"):
        found = re.search(
            r"Instala HardwareGuard para que.*?ninguna clave\.", file.read_text("utf-8"), re.DOTALL
        )
        assert found
        prompts.add(found[0])
    assert len(prompts) == 1
    assert PROMPT in prompts.pop()


def test_version_has_changelog_entry_and_lock() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    released = re.findall(r"^## (\d+\.\d+\.\d+) \(\d{4}-\d\d-\d\d\)$", changelog, re.MULTILINE)
    assert "## Sin publicar" in changelog
    assert released[0] == version
    assert version in {p["version"] for p in lock["package"] if p["name"] == "hardwareguard"}


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (None, "1.2.3"),
        ('{"url": "file:///x", "dir_info": {"editable": true}}', "1.2.3 (copia local)"),
        ('{"vcs_info": {"vcs": "git", "commit_id": "abcdef123456"}}', "1.2.3 (alfa, abcdef1)"),
        (
            '{"vcs_info": {"commit_id": "abcdef123456", "requested_revision": "main"}}',
            "1.2.3 (alfa, abcdef1)",
        ),
        (
            '{"vcs_info": {"commit_id": "abcdef123456", "requested_revision": "estable"}}',
            "1.2.3 (estable, abcdef1)",
        ),
    ],
)
def test_version_names_the_channel(
    monkeypatch: pytest.MonkeyPatch, source: str | None, expected: str
) -> None:
    class Package:
        version = "1.2.3"

        def read_text(self, name: str) -> str | None:
            return source

    monkeypatch.setattr(cli.importlib.metadata, "distribution", lambda name: Package())
    assert cli._version() == expected
