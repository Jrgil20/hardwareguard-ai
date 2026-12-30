"""Registro local de lo que se envía."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from hardwareguard.application.vision import SanitizedImage


class JsonlAuditLog:
    """Una línea por envío. Guarda la huella de la imagen, no la imagen ni las claves."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def record(self, *, time: datetime, session: str, provider: str, image: SanitizedImage) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "time": time.isoformat(),
            "session": session,
            "provider": provider,
            "sha256": image.sha256,
            "bytes": len(image.data),
            "width": image.width,
            "height": image.height,
            "masked_words": image.masked_words,
        }
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
