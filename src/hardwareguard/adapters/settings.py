"""Ajustes y clave de API guardados en el equipo de la persona."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

from hardwareguard.application.budget import BudgetLimits, BudgetUnit
from hardwareguard.application.profiles import AssistanceLevel
from hardwareguard.application.session import ConsumptionMode

HOME_VARIABLE = "HARDWAREGUARD_HOME"
KEY_VARIABLE = "HARDWAREGUARD_API_KEY"
URL_VARIABLE = "HARDWAREGUARD_API_URL"
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class SettingsError(Exception):
    """Los ajustes no se pueden leer o guardar."""


def is_local(url: str) -> bool:
    return urlsplit(url).hostname in _LOOPBACK


def _check_url(url: str) -> str:
    parts = urlsplit(url)
    if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("dirección no válida")
    if parts.scheme != "https" and not (parts.scheme == "http" and is_local(url)):
        raise ValueError("la dirección debe usar https, salvo en este mismo equipo")
    return url.rstrip("/")


_Tokens = Annotated[int, Field(ge=1, le=1_000_000)]
_Price = Annotated[float, Field(ge=0, le=10_000, allow_inf_nan=False)]
_Limit = Annotated[int, Field(ge=0, le=10**12)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LimitSettings(_Model):
    unit: BudgetUnit = BudgetUnit.TOKENS
    session: _Limit = 0
    month: _Limit = 0

    def to_domain(self) -> BudgetLimits:
        return BudgetLimits(self.unit, self.session, self.month)


class VisionSettings(_Model):
    """API compatible con OpenAI. Los precios son USD por millón de tokens."""

    base_url: Annotated[str, Field(max_length=500), AfterValidator(_check_url)]
    model: Annotated[str, Field(max_length=200, pattern=r"^\S*$")] = ""
    input_tokens: _Tokens = 6000
    output_tokens: _Tokens = 4000
    input_price: _Price | None = None
    output_price: _Price | None = None

    @property
    def has_prices(self) -> bool:
        return self.input_price is not None and self.output_price is not None


class Settings(_Model):
    version: Literal[1] = 1
    level: AssistanceLevel = AssistanceLevel.INTERMEDIATE
    mode: ConsumptionMode | None = None
    """Sin valor, lo propone el nivel de ayuda."""
    limits: LimitSettings = LimitSettings()
    vision: VisionSettings | None = None

    @model_validator(mode="after")
    def _dollars_need_prices(self) -> Self:
        in_dollars = self.limits.unit is BudgetUnit.MICRO_USD
        if in_dollars and self.vision is not None and not self.vision.has_prices:
            raise ValueError("para limitar en dólares hay que indicar los dos precios del modelo")
        return self


class SettingsStore:
    """Carpeta con ajustes, clave, gasto y registro de envíos."""

    def __init__(self, home: Path | None = None) -> None:
        self.home = home or Path(os.environ.get(HOME_VARIABLE) or Path.home() / ".hardwareguard")
        self.config = self.home / "config.json"
        self._credentials = self.home / "credentials.json"
        self.ledger = self.home / "gasto.sqlite3"
        self.audit = self.home / "envios.jsonl"

    def load(self) -> Settings:
        try:
            return Settings.model_validate_json(self.config.read_bytes())
        except FileNotFoundError:
            return Settings()
        except (OSError, ValidationError) as error:
            raise SettingsError(f"revisa {self.config}: {_reason(error)}") from error

    def save(self, settings: Settings) -> None:
        self._write(self.config, settings.model_dump_json(indent=2))

    def vision_problem(self) -> str | None:
        """Qué falta para reconocer fotos, si falta algo."""
        vision = self.load().vision
        if vision is None:
            return "elige un proveedor en Ajustes"
        if self.key_for(vision) is None and not is_local(vision.base_url):
            return self.environment_problem() or "falta la clave de API en Ajustes"
        return None if vision.model else "falta elegir el modelo en Ajustes"

    def key_source(self) -> Literal["environment", "file"] | None:
        vision = self.load().vision
        if vision is None:
            return None
        if self._environment_key(vision):
            return "environment"
        return "file" if self._stored_key(vision) else None

    def key_for(self, vision: VisionSettings) -> str | None:
        """Clave escrita para esa dirección exacta. Nunca se entrega la de otra."""
        return self._environment_key(vision) or self._stored_key(vision)

    def environment_problem(self) -> str | None:
        """Por qué no se usa la clave del entorno, si hay una."""
        vision = self.load().vision
        if not os.environ.get(KEY_VARIABLE) or vision is None or self._environment_key(vision):
            return None
        if not os.environ.get(URL_VARIABLE):
            return f"falta indicar en {URL_VARIABLE} la dirección a la que pertenece {KEY_VARIABLE}"
        return f"{KEY_VARIABLE} no se usa: {URL_VARIABLE} no coincide con la dirección elegida"

    def _environment_key(self, vision: VisionSettings) -> str | None:
        key = os.environ.get(KEY_VARIABLE)
        address = os.environ.get(URL_VARIABLE, "").strip().rstrip("/")
        return key if key and address == vision.base_url else None

    def set_key(self, key: str) -> None:
        """La clave queda ligada a la dirección actual y no se envía a otra."""
        vision = self.load().vision
        if vision is None:
            raise SettingsError("indica primero la dirección y el modelo")
        if not 1 <= len(key) <= 1000 or not key.isascii() or not key.isprintable() or " " in key:
            raise SettingsError("la clave no tiene un formato válido")
        self._write(self._credentials, json.dumps({"base_url": vision.base_url, "api_key": key}))

    def delete_key(self) -> None:
        self._credentials.unlink(missing_ok=True)

    def _stored_key(self, vision: VisionSettings) -> str | None:
        try:
            data = json.loads(self._credentials.read_text("utf-8"))
            return str(data["api_key"]) if data["base_url"] == vision.base_url else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise SettingsError(f"no se pudo leer {self._credentials}") from error

    def _write(self, path: Path, text: str) -> None:
        """Escritura completa o ninguna; solo la persona puede leer el archivo."""
        try:
            self.home.mkdir(parents=True, exist_ok=True, mode=0o700)
            # mkstemp crea el archivo con permisos 0600.
            handle, name = tempfile.mkstemp(dir=self.home)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    file.write(text)
                os.replace(name, path)
            except BaseException:
                Path(name).unlink(missing_ok=True)
                raise
        except OSError as error:
            raise SettingsError(f"no se pudo guardar en {self.home}") from error


def _reason(error: OSError | ValidationError) -> str:
    if isinstance(error, OSError):
        return error.strerror or "no se puede leer"
    return describe(error)


def describe(error: ValidationError) -> str:
    """Motivos sin incluir los valores recibidos."""
    return "; ".join(
        ": ".join(
            filter(
                None, [".".join(map(str, item["loc"])), item["msg"].removeprefix("Value error, ")]
            )
        )
        for item in error.errors(include_input=False, include_url=False)
    )
