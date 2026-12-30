"""Comprueba que cada cita del catálogo aparece en la página indicada del PDF oficial.

Uso: uv run --group catalog python tools/verify_catalog.py ESP32-WROOM-32 datasheet.pdf

El PDF se descarga aparte y no se guarda en el repositorio.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pdfplumber

from hardwareguard.catalog import load_catalog


def compact(text: str) -> str:
    return "".join(text.split())


def main(part: str, path: Path) -> int:
    entry = load_catalog().find(part)
    if entry is None:
        print(f"{part} no está en el catálogo")
        return 2
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry.document.sha256:
        print("El PDF no es la revisión citada: su huella SHA-256 no coincide")
        return 1

    failed = False
    with pdfplumber.open(path) as pdf:
        for limit in entry.limits:
            in_range = limit.page <= len(pdf.pages)
            text = (pdf.pages[limit.page - 1].extract_text() or "") if in_range else ""
            found = compact(limit.quote) in compact(text)
            failed |= not found
            print(f"{'correcta' if found else 'NO ENCONTRADA'}: pág. {limit.page}, {limit.section}")
    return int(failed)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
