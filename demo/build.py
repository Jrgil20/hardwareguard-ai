"""Construye la demo pública en una carpeta estática.

    uv run python demo/build.py salida

Descarga Pyodide y sus paquetes, y comprueba la huella SHA-256 de cada archivo. La página
resultante no carga nada de otros sitios.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
PACKAGE = ROOT / "src" / "hardwareguard"
STATIC = PACKAGE / "web" / "static"
CACHE = Path.home() / ".cache" / "hardwareguard-demo"
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"
# Iguales a los del paquete pyodide 314.0.8 de npm, comprobado el 2026-12-30.
CORE = {
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
    "pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70",
    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
}
PACKAGES = ("pydantic", "opencv-python")
POLICY = (
    "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; "
    "img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; base-uri 'none'; "
    "form-action 'none'"
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Construye la demo pública.")
    parser.add_argument("output", type=Path, help="carpeta nueva o vacía")
    output = parser.parse_args().output
    if output.exists() and any(output.iterdir()):
        sys.exit(f"{output} no está vacía")

    shutil.copytree(STATIC, output, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.html"))
    for name in ("api.js", "demo.css", "LICENCIAS.txt"):
        shutil.copyfile(ROOT / "demo" / name, output / name)
    shutil.copyfile(ROOT / "LICENSE", output / "LICENSE.txt")
    page = (STATIC / "index.html").read_text("utf-8")
    (output / "index.html").write_text(demo_page(page), "utf-8")
    write_python(output / "hardwareguard.zip")

    runtime = output / "pyodide"
    runtime.mkdir()
    for name, digest in CORE.items():
        download(name, digest, runtime)
    lock = json.loads((runtime / "pyodide-lock.json").read_text("utf-8"))
    for name, digest in package_files(lock["packages"]):
        download(name, digest, runtime)
    size = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())
    print(f"Demo lista en {output}: {size / 1e6:.0f} MB")


def demo_page(page: str) -> str:
    """La página normal, con rutas relativas y el aviso de la demo."""
    notice = (ROOT / "demo" / "aviso.html").read_text("utf-8")
    for old, new in (
        ('<meta charset="utf-8">', f'<meta charset="utf-8">\n  {_policy()}'),
        ('"/static/style.css">', '"style.css">\n  <link rel="stylesheet" href="demo.css">'),
        ('"/static/fonts/', '"fonts/'),
        ('"/static/app.js"', '"app.js"'),
        ('<body data-view="manual">', '<body data-view="manual" data-demo>'),
        ("  </header>\n", f"  </header>\n{notice}"),
        (">Cámara</button>", ">Simulación</button>"),
        ("<title>HardwareGuard AI</title>", "<title>HardwareGuard AI, demo</title>"),
    ):
        if page.count(old) != 1:
            raise ValueError(f"index.html cambió; revisa la demo: {old!r}")
        page = page.replace(old, new)
    if "/static/" in page:
        raise ValueError("quedan rutas absolutas en index.html")
    return page


def _policy() -> str:
    return f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">'


def write_python(target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(PACKAGE.rglob("*")):
            if path.suffix in {".py", ".json"} and STATIC not in path.parents:
                # Fecha fija: el mismo código produce siempre el mismo archivo.
                info = zipfile.ZipInfo(path.relative_to(PACKAGE.parent).as_posix())
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, path.read_bytes())


def package_files(packages: dict) -> list[tuple[str, str]]:
    names = {name.replace("_", "-").lower(): name for name in packages}
    waiting, found = list(PACKAGES), {}
    while waiting:
        entry = packages[names[waiting.pop().replace("_", "-").lower()]]
        if entry["file_name"] not in found:
            found[entry["file_name"]] = entry["sha256"]
            waiting += entry["depends"]
    return sorted(found.items())


def download(name: str, digest: str, folder: Path) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{digest[:16]}-{name}"
    data = cached.read_bytes() if cached.exists() else b""
    if hashlib.sha256(data).hexdigest() != digest:
        with urllib.request.urlopen(PYODIDE + name, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"la huella de {name} no coincide")
        cached.write_bytes(data)
    (folder / name).write_bytes(data)


if __name__ == "__main__":
    main()
