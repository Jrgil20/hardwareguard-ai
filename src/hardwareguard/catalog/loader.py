"""Lectura del catálogo incluido en el paquete."""

from __future__ import annotations

from collections.abc import Iterable
from functools import cache
from importlib.resources import files

from .models import CatalogEntry


class Catalog:
    """Búsqueda exacta por número de parte, sin distinguir mayúsculas."""

    def __init__(self, entries: Iterable[CatalogEntry] = ()) -> None:
        self._entries: dict[str, CatalogEntry] = {}
        for entry in entries:
            key = entry.part.casefold()
            if key in self._entries:
                raise ValueError(f"componente repetido en el catálogo: {entry.part}")
            self._entries[key] = entry

    def find(self, part: str) -> CatalogEntry | None:
        return self._entries.get(part.casefold())

    def parts(self) -> tuple[str, ...]:
        return tuple(sorted(entry.part for entry in self._entries.values()))


@cache
def load_catalog() -> Catalog:
    data = files("hardwareguard.catalog") / "data"
    return Catalog(
        CatalogEntry.model_validate_json(file.read_text("utf-8"))
        for file in sorted(data.iterdir(), key=lambda f: f.name)
        if file.name.endswith(".json")
    )
