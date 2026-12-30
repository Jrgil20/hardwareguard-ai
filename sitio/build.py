"""Construye el sitio público: portada, instalación, guías y demo.

    uv run --only-group docs python sitio/build.py salida

Las guías salen de ``docs/``: se editan ahí, no aquí.
"""

from __future__ import annotations

import argparse
import html
import posixpath
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from string import Template

from markdown_it import MarkdownIt
from markdown_it.token import Token

ROOT = Path(__file__).parents[1]
HERE = Path(__file__).parent
STATIC = ROOT / "src" / "hardwareguard" / "web" / "static"
REPOSITORY = "https://github.com/Jrgil20/hardwareguard-ai"


@dataclass(frozen=True, slots=True)
class Page:
    source: str
    target: str
    label: str


SECTIONS = {
    "Empezar": (
        Page("sitio/inicio.html", "index.html", "Inicio"),
        Page("docs/instalar.md", "instalar.html", "Instalar"),
        Page("docs/guias/05-formas-de-uso.md", "guias/formas-de-uso.html", "Formas de uso"),
    ),
    "Usar": (
        Page("docs/guias/07-wokwi.md", "guias/wokwi.html", "Proyectos de Wokwi"),
        Page("docs/guias/06-camaras.md", "guias/camaras.html", "Cámaras"),
        Page("docs/guias/04-conectar-una-api-de-vision.md", "guias/api-de-vision.html",
             "API de visión"),
        Page("docs/guias/01-circuito-e-informe.md", "guias/circuito-e-informe.html",
             "Circuito en JSON e informe"),
    ),
    "Contribuir": (
        Page("docs/guias/02-agregar-una-regla.md", "guias/agregar-una-regla.html",
             "Añadir una regla"),
        Page("docs/guias/03-agregar-un-componente.md", "guias/agregar-un-componente.html",
             "Añadir un componente"),
    ),
}  # fmt: skip
PAGES = tuple(page for pages in SECTIONS.values() for page in pages)
TARGETS = {page.source: page.target for page in PAGES}


def main() -> None:
    parser = argparse.ArgumentParser(description="Construye el sitio público.")
    parser.add_argument("output", type=Path, help="carpeta nueva o vacía")
    parser.add_argument("--sin-demo", action="store_true", help="no descarga ni incluye la demo")
    args = parser.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        sys.exit(f"{args.output} no está vacía")
    build_docs(args.output)
    if not args.sin_demo:
        command = [sys.executable, str(ROOT / "demo" / "build.py"), str(args.output / "demo")]
        subprocess.run(command, check=True)
    print(f"Sitio listo en {args.output}")


def build_docs(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(STATIC / "fonts", output / "fonts")
    for name in ("sitio.css", "copiar.js"):
        shutil.copyfile(HERE / name, output / name)
    shutil.copyfile(ROOT / "docs" / "img" / "interfaz.png", output / "interfaz.png")
    template = Template((HERE / "plantilla.html").read_text("utf-8"))
    for page in PAGES:
        target = output / page.target
        target.parent.mkdir(exist_ok=True)
        target.write_text(render(page, template), "utf-8")


def render(page: Page, template: Template) -> str:
    text = (ROOT / page.source).read_text("utf-8")
    base = "../" * page.target.count("/")
    if page.source.endswith(".html"):
        title, body, contents = "Revisa tu circuito antes de darle corriente", text, ""
    else:
        title, body, contents = render_markdown(text, page)
    return template.substitute(
        title=html.escape(title),
        base=base,
        kind="home" if page.target == "index.html" else "guide",
        nav=_navigation(page, base),
        contents=contents,
        body=Template(body).safe_substitute(base=base) if page.source.endswith(".html") else body,
        source=f"{REPOSITORY}/blob/main/{page.source}",
        repository=REPOSITORY,
    )


def render_markdown(text: str, page: Page) -> tuple[str, str, str]:
    # Sin HTML incrustado: el texto de las guías nunca se interpreta como código.
    parser = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = parser.parse(text)
    title, headings, seen = "", [], set()
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            words = _plain(tokens[index + 1])
            anchor = _anchor(words, seen)
            token.attrSet("id", anchor)
            if token.tag == "h1":
                title = words
            elif token.tag == "h2":
                headings.append((anchor, words))
        for child in token.children or ():
            if child.type == "link_open":
                child.attrSet("href", _link(str(child.attrGet("href")), page))
    body = parser.renderer.render(tokens, parser.options, {})
    body = body.replace("<table>", '<div class="table" tabindex="0"><table>')
    body = body.replace("</table>", "</table></div>")
    if not title:
        raise ValueError(f"{page.source} no tiene título")
    items = "".join(
        f'<li><a href="#{anchor}">{html.escape(words)}</a></li>' for anchor, words in headings
    )
    contents = f'<nav class="contents" aria-labelledby="contents-title"><h2 id="contents-title">En esta página</h2><ul>{items}</ul></nav>'  # noqa: E501
    return title, body, contents


def _plain(inline: Token) -> str:
    return "".join(child.content for child in inline.children or ())


def _anchor(text: str, seen: set[str]) -> str:
    # Igual que GitHub, para que los enlaces funcionen en los dos sitios.
    base = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")
    anchor, number = base, 0
    while anchor in seen:
        number += 1
        anchor = f"{base}-{number}"
    seen.add(anchor)
    return anchor


def _link(href: str, page: Page) -> str:
    """Las guías publicadas se enlazan aquí; el resto del repositorio, en GitHub."""
    if re.match(r"[a-z]+:|#", href):
        return href
    path, _, fragment = href.partition("#")
    source = posixpath.normpath(posixpath.join(posixpath.dirname(page.source), path))
    if not (ROOT / source).exists():
        raise ValueError(f"{page.source} enlaza a un archivo que no existe: {href}")
    suffix = f"#{fragment}" if fragment else ""
    if source == "demo/README.md":
        return posixpath.relpath("demo", posixpath.dirname(page.target) or ".") + "/"
    if source in TARGETS:
        folder = posixpath.dirname(page.target) or "."
        return posixpath.relpath(TARGETS[source], folder) + suffix
    kind = "tree" if (ROOT / source).is_dir() else "blob"
    return f"{REPOSITORY}/{kind}/main/{source}{suffix}"


def _navigation(current: Page, base: str) -> str:
    result = []
    for section, pages in SECTIONS.items():
        mark = {current: ' aria-current="page"'}
        links = "".join(
            f'<li><a href="{base}{page.target}"'
            f"{mark.get(page, '')}>{html.escape(page.label)}</a></li>"
            for page in pages
        )
        result.append(f"<h2>{section}</h2><ul>{links}</ul>")
    return "".join(result)


if __name__ == "__main__":
    main()
