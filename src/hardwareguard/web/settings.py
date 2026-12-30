"""Ajustes desde la interfaz web. La clave se puede guardar o borrar, nunca leer."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from hardwareguard.adapters.openai_vision import OpenAiVisionProvider
from hardwareguard.adapters.settings import (
    Settings,
    SettingsError,
    SettingsStore,
    describe,
    is_local,
)
from hardwareguard.application.vision import VisionError


class _Key(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    api_key: str


class SettingsPanel:
    def __init__(self, store: SettingsStore) -> None:
        self._store = store
        self.actions: dict[str, Callable[[bytes], dict[str, Any]]] = {
            "save": self._save,
            "key": self._set_key,
            "forget-key": self._forget_key,
            "models": self._models,
        }

    def handle(self, action: str, raw: bytes) -> dict[str, Any]:
        try:
            return self.actions[action](raw)
        except ValidationError as error:
            raise SettingsError(describe(error)) from error
        except VisionError as error:
            raise SettingsError(str(error)) from error

    def read(self) -> dict[str, Any]:
        settings = self._store.load()
        return {
            "settings": settings.model_dump(mode="json"),
            "key": self._store.key_source(),
            "key_problem": self._store.environment_problem(),
            "ready": self._store.vision_problem() is None,
            "home": str(self._store.home),
        }

    def _save(self, raw: bytes) -> dict[str, Any]:
        self._store.save(Settings.model_validate_json(raw))
        return self.read()

    def _set_key(self, raw: bytes) -> dict[str, Any]:
        self._store.set_key(_Key.model_validate_json(raw).api_key.strip())
        return self.read()

    def _forget_key(self, raw: bytes) -> dict[str, Any]:
        self._store.delete_key()
        return self.read()

    def _models(self, raw: bytes) -> dict[str, Any]:
        vision = self._store.load().vision
        if vision is None:
            raise SettingsError("elige primero un proveedor")
        key = self._store.key_for(vision)
        if key is None and not is_local(vision.base_url):
            raise SettingsError("falta la clave de API")
        return {"models": OpenAiVisionProvider(vision, key).models()}
