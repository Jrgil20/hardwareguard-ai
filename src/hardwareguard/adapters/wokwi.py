"""Lee un proyecto de Wokwi: ``diagram.json`` o el ZIP que descarga su editor.

No se conecta a Wokwi ni ejecuta el programa. Lo que no se puede deducir con seguridad queda
como desconocido y se avisa. Formato: https://docs.wokwi.com/diagram-format
"""

from __future__ import annotations

import io
import json
import re
import zipfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from hardwareguard.adapters.wokwi_boards import BOARDS, Board

MAX_PROJECT_BYTES = 5_000_000
_MAX_DIAGRAM_BYTES = 1_000_000
_MAX_CODE_BYTES = 1_000_000
_CODE = {".ino", ".cpp", ".c", ".h"}

_BREADBOARD = re.compile(r"wokwi-breadboard(-half|-mini)?$")
_HOLE = re.compile(r"(\d+[tb])\.[a-j]$|([tb][pn])\.\d+$")
_CONTACT = re.compile(r"\.(\d+|[lr])$")
_GROUND = re.compile(r"(GND|VSS)$", re.IGNORECASE)
_SUPPLY = re.compile(r"(VCC|VDD|V\+)$", re.IGNORECASE)
_RESISTANCE = re.compile(r"(\d+(?:\.\d+)?)\s*([kKM]?)$")
_ZIP_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    NotImplementedError,
    RuntimeError,
    OSError,
    EOFError,
)
_CONTROLLER = re.compile(r"wokwi-(arduino|esp32|pi-pico|attiny)|board-(esp|pi-pico|st-|xiao|stm32)")
_IGNORED = {"wokwi-text", "wokwi-logic-analyzer"}
_PASSIVE = {
    "wokwi-buzzer",
    "wokwi-potentiometer",
    "wokwi-pushbutton",
    "wokwi-pushbutton-6mm",
    "wokwi-slide-potentiometer",
    "wokwi-slide-switch",
}


class ImportProjectError(ValueError):
    """El proyecto no se puede leer. El mensaje se muestra a la persona."""


@dataclass(frozen=True, slots=True)
class ImportedProject:
    """``circuit`` usa el formato de entrada. Puede faltarle la tensión de una fuente."""

    circuit: dict[str, Any]
    notices: tuple[str, ...]


class _Loose(BaseModel):
    # Es un formato ajeno: puede traer campos nuevos que aquí no hacen falta.
    model_config = ConfigDict(extra="ignore", frozen=True)


class _Part(_Loose):
    id: Annotated[str, Field(min_length=1, max_length=200)]
    type: Annotated[str, Field(min_length=1, max_length=200)]
    attrs: dict[str, Any] = {}


class _Diagram(_Loose):
    parts: Annotated[list[_Part], Field(min_length=1, max_length=500)]
    connections: Annotated[list[list[Any]], Field(max_length=5000)] = []


def is_wokwi(raw: bytes) -> bool:
    if raw.startswith(b"PK"):
        return True
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    return isinstance(data, dict) and "parts" in data and "connections" in data


def import_project(raw: bytes) -> ImportedProject:
    if len(raw) > MAX_PROJECT_BYTES:
        raise ImportProjectError(f"el proyecto supera {MAX_PROJECT_BYTES // 1_000_000} MB")
    diagram, code = _unzip(raw) if raw.startswith(b"PK") else (raw, "")
    try:
        parsed = _Diagram.model_validate(json.loads(diagram))
    except ValidationError as error:
        place = ".".join(str(part) for part in error.errors()[0]["loc"]) or "raíz"
        raise ImportProjectError(f"diagram.json no tiene el formato esperado en {place}") from error
    except (ValueError, RecursionError) as error:
        raise ImportProjectError("diagram.json no es un JSON válido") from error
    return _Converter(parsed, code).convert()


def _unzip(raw: bytes) -> tuple[bytes, str]:
    """Lee solo el diagrama y el código, en memoria. No extrae nada al disco."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
            diagrams = sorted(
                (e for e in entries if PurePosixPath(e.filename).name == "diagram.json"),
                key=lambda e: e.filename.count("/"),
            )
            if not diagrams:
                raise ImportProjectError("el ZIP no contiene diagram.json")
            depth = diagrams[0].filename.count("/")
            if sum(e.filename.count("/") == depth for e in diagrams) > 1:
                raise ImportProjectError("el ZIP contiene varios proyectos; abre uno solo")
            diagram = _read(archive, diagrams[0], _MAX_DIAGRAM_BYTES)
            folder = PurePosixPath(diagrams[0].filename).parent
            code, left = [], _MAX_CODE_BYTES
            for entry in entries:
                path = PurePosixPath(entry.filename)
                if path.suffix.lower() in _CODE and folder in path.parents:
                    data = _read(archive, entry, left)
                    left -= len(data)
                    code.append(data.decode("utf-8", "replace"))
    except _ZIP_ERRORS as error:
        raise ImportProjectError("el ZIP está dañado o protegido") from error
    return diagram, "\n".join(code)


def _read(archive: zipfile.ZipFile, entry: zipfile.ZipInfo, limit: int) -> bytes:
    # El tamaño declarado puede mentir: se limita lo que se descomprime.
    with archive.open(entry) as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ImportProjectError(f"{PurePosixPath(entry.filename).name} es demasiado grande")
    return data


class _Nets:
    """Une puntos conectados."""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def find(self, point: str) -> str:
        self._parent.setdefault(point, point)
        while self._parent[point] != point:
            self._parent[point] = self._parent[self._parent[point]]
            point = self._parent[point]
        return point

    def join(self, first: str, second: str) -> None:
        self._parent[self.find(first)] = self.find(second)


@dataclass
class _Converter:
    diagram: _Diagram
    code: str
    nets: _Nets = field(default_factory=_Nets)
    components: list[dict[str, Any]] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    # Punto eléctrico de cada pin del circuito y nombre preferido de su red.
    points: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    rails: dict[str, str] = field(default_factory=dict)
    unknown: list[str] = field(default_factory=list)
    boards: list[tuple[str, Board]] = field(default_factory=list)
    unset: list[str] = field(default_factory=list)
    used: dict[str, list[str]] = field(default_factory=dict)

    def convert(self) -> ImportedProject:
        parts = {part.id: part for part in self.diagram.parts}
        if len(parts) != len(self.diagram.parts):
            raise ImportProjectError("hay dos partes con el mismo id")
        self._connect(parts)
        self._drop_loose_pins()
        modes = self._modes()
        for part in self.diagram.parts:
            self._add(part, modes if part is self._main_board() else {})
        self._explain_boards()
        if self.unknown:
            self.notices.append(
                f"No hay datos eléctricos de {', '.join(self.unknown)}. Completa sus pines."
            )
        if not self.components:
            raise ImportProjectError("el proyecto no tiene componentes conectados")
        circuit = {"schema_version": 1, "components": self.components, "nets": self._named_nets()}
        return ImportedProject(circuit, tuple(self.notices))

    # Conexiones

    def _connect(self, parts: dict[str, _Part]) -> None:
        for wire in self.diagram.connections:
            if len(wire) < 2 or not all(isinstance(end, str) for end in wire[:2]):
                raise ImportProjectError("hay una conexión que no se entiende")
            if any(end.startswith("$serialMonitor") for end in wire[:2]):
                continue
            first, second = (self._point(end, parts) for end in wire[:2])
            self.nets.join(first, second)
        if any(part.type == "wokwi-breadboard" for part in parts.values()):
            self.notices.append(
                "Se supone que las líneas + y − de la protoboard son continuas. "
                "En algunas están cortadas por la mitad."
            )

    def _drop_loose_pins(self) -> None:
        """Quita los pines que solo están clavados en la protoboard."""
        size: dict[str, int] = {}
        roots = {
            (part, pin): self.nets.find(f"{part}:{pin}")
            for part, pins in self.used.items()
            for pin in pins
        }
        for root in roots.values():
            size[root] = size.get(root, 0) + 1
        for part, pins in self.used.items():
            pins[:] = [pin for pin in pins if size[roots[part, pin]] > 1]

    def _point(self, end: str, parts: dict[str, _Part]) -> str:
        part_id, separator, pin = end.partition(":")
        part = parts.get(part_id)
        if not separator or not pin or part is None:
            raise ImportProjectError(f"una conexión usa un pin que no existe: {end[:80]}")
        if _BREADBOARD.match(part.type):
            hole = _HOLE.match(pin)
            if hole is None:
                raise ImportProjectError(f"no se reconoce el agujero {end[:80]}")
            return f"{part_id}:{hole[1] or hole[2]}"
        if part.type == "wokwi-junction":
            return f"{part_id}:J"
        # GND.1 y GND.2, o los dos lados de un pulsador, son el mismo contacto.
        pin = _CONTACT.sub("", pin) if pin != "3.3V" else pin
        pins = self.used.setdefault(part_id, [])
        if pin not in pins:
            pins.append(pin)
        return f"{part_id}:{pin}"

    # Componentes

    def _add(self, part: _Part, modes: dict[str, str]) -> None:
        used = self.used.get(part.id, [])
        if part.type in _IGNORED or part.type == "wokwi-junction" or _BREADBOARD.match(part.type):
            return
        if board := BOARDS.get(part.type):
            self._add_board(part, board, used, modes)
        elif not used:
            self.notices.append(f"{part.id} no está conectado y no se incluyó.")
        elif part.type == "wokwi-resistor":
            self._add_resistor(part)
        elif part.type == "wokwi-led":
            self._add_led(part.id, f"{part.id}:A", f"{part.id}:C")
        elif part.type == "wokwi-rgb-led":
            common = f"{part.id}:COM"
            for color in ("R", "G", "B"):
                ends = (common, f"{part.id}:{color}")
                if part.attrs.get("common") == "cathode":
                    ends = ends[::-1]
                self._add_led(f"{part.id}_{color}", *ends)
        elif part.type == "wokwi-vcc":
            self._add_supply(part)
        elif part.type == "wokwi-gnd":
            self._component(part.id, "supply", [("GND", {"role": "ground"}, f"{part.id}:GND")])
        elif part.type == "wokwi-relay-module":
            self._add_relay(part, used)
        elif part.type in _PASSIVE:
            pins = [(pin, {"role": "passive"}, f"{part.id}:{pin}") for pin in used]
            self._component(part.id, "other", pins)
        else:
            self._add_unknown(part, used)

    def _add_board(self, part: _Part, board: Board, used: list[str], modes: dict[str, str]) -> None:
        def point(pin: str) -> str:
            return f"{part.id}:{pin}"

        main = next(name for name, volts in board.rails.items() if volts == board.logic_v)
        rails = [name for name in board.rails if name == main or name in used]
        others = [pin for pin in used if pin not in board.pins and pin not in {*rails, "GND"}]
        supply = [
            *(
                (name, {"role": "source", "voltage_v": board.rails[name]}, point(name))
                for name in rails
            ),
            ("GND", {"role": "ground"}, point("GND")),
            *((name, {"role": "unknown"}, point(name)) for name in others),
        ]
        self._component(f"{part.id}_USB", "supply", supply)
        chip = [
            (board.supply_pin, {"role": "input"}, point(main)),
            ("GND", {"role": "ground"}, point("GND")),
        ]
        for pin in used:
            name = board.pins.get(pin)
            if name is None:
                continue
            data: dict[str, Any] = {"role": "input"}
            if name not in board.input_only:
                data = {
                    "role": "gpio",
                    "voltage_v": board.logic_v,
                    "mode": modes.get(pin, "unknown"),
                }
            chip.append((name, data, point(pin)))
            self.labels[point(pin)] = f"{part.id}_{pin}"
        self._component(part.id, "microcontroller", chip, part=board.part)
        for name in rails:
            self.rails[self.nets.find(point(name))] = f"{part.id}_{name}"
        self.boards.append((part.id, board))
        self.unset += [
            f"{part.id} {pin}"
            for pin in used
            if board.pins.get(pin, "") not in {"", *board.input_only} and pin not in modes
        ]

    def _explain_boards(self) -> None:
        if not self.boards:
            return
        names = ", ".join(name for name, _ in self.boards)
        self.notices.append(f"Se supone alimentación por USB: {names}.")
        for notice in dict.fromkeys(board.notice for _, board in self.boards if board.notice):
            self.notices.append(notice)
        self.notices.append(
            "Los pines de cada placa llevan el nombre que tienen en el chip. "
            "La red conserva el de la placa."
        )
        if self.unset:
            self.notices.append(f"Indica si son entrada o salida: {', '.join(self.unset)}.")

    def _add_resistor(self, part: _Part) -> None:
        extra = {}
        # Wokwi usa 1000 ohmios cuando no se indica el valor.
        match = _RESISTANCE.match(str(part.attrs.get("value", "1000")).strip())
        ohms = float(match[1]) * {"": 1, "k": 1e3, "K": 1e3, "M": 1e6}[match[2]] if match else 0
        if ohms > 0:
            extra["resistance_ohm"] = ohms
        else:
            self.notices.append(f"No se entendió el valor de la resistencia {part.id}.")
        pins = [(pin, {"role": "passive"}, f"{part.id}:{pin}") for pin in ("1", "2")]
        self._component(part.id, "resistor", pins, **extra)

    def _add_led(self, name: str, anode: str, cathode: str) -> None:
        pins = [("A", {"role": "anode"}, anode), ("C", {"role": "cathode"}, cathode)]
        self._component(name, "led", pins)

    def _add_supply(self, part: _Part) -> None:
        self.notices.append(f"Wokwi no indica la tensión de {part.id}: escríbela.")
        self._component(part.id, "supply", [("VCC", {"role": "source"}, f"{part.id}:VCC")])

    def _add_relay(self, part: _Part, used: list[str]) -> None:
        """Los contactos están aislados de la bobina: son dos componentes."""
        contacts = [pin for pin in used if pin in {"COM", "NC", "NO"}]
        control = [pin for pin in used if pin not in contacts]
        if contacts:
            pins = [(pin, {"role": "passive"}, f"{part.id}:{pin}") for pin in contacts]
            self._component(f"{part.id}_contacto", "other", pins)
        if control:
            roles = {"GND": "ground", "VCC": "input", "IN": "input"}
            pins = [
                (pin, {"role": roles.get(pin, "unknown")}, f"{part.id}:{pin}") for pin in control
            ]
            self._component(part.id, "other", pins)
            self.unknown.append(part.id)

    def _add_unknown(self, part: _Part, used: list[str]) -> None:
        def role(pin: str) -> str:
            return "ground" if _GROUND.match(pin) else "input" if _SUPPLY.match(pin) else "unknown"

        kind = "microcontroller" if _CONTROLLER.match(part.type) else "other"
        pins = [(pin, {"role": role(pin)}, f"{part.id}:{pin}") for pin in used]
        self._component(part.id, kind, pins)
        self.unknown.append(part.id)

    def _component(
        self, name: str, kind: str, pins: Iterable[tuple[str, dict[str, Any], str]], **extra: Any
    ) -> None:
        identifier = _unique(name, {c["id"] for c in self.components})
        result = []
        for pin, data, point in pins:
            pin_id = _unique(pin, {p["id"] for p in result})
            result.append({"id": pin_id, **data})
            self.points[f"{identifier}.{pin_id}"] = self.nets.find(point)
        self.components.append({"id": identifier, "kind": kind, **extra, "pins": result})

    # Redes

    def _named_nets(self) -> list[dict[str, Any]]:
        groups: dict[str, list[str]] = {}
        for ref, point in self.points.items():
            groups.setdefault(self.nets.find(point), []).append(ref)
        grounds = {
            f"{c['id']}.{p['id']}"
            for c in self.components
            for p in c["pins"]
            if p["role"] == "ground"
        }
        names: dict[str, str] = {}
        for point, label in self.labels.items():
            names.setdefault(self.nets.find(point), label)
        names |= self.rails  # El nombre de la alimentación es más útil que el de un pin.
        result: list[dict[str, Any]] = []
        for root, refs in groups.items():
            if len(refs) < 2:
                continue
            name = "GND" if grounds & set(refs) else names.get(root, "N1")
            result.append({"id": _unique(name, {net["id"] for net in result}), "pins": refs})
        return result

    # Programa

    def _main_board(self) -> _Part | None:
        # Wokwi solo ejecuta el programa en la primera placa.
        first = next((p for p in self.diagram.parts if _CONTROLLER.match(p.type)), None)
        return first if first and first.type in BOARDS else None

    def _modes(self) -> dict[str, str]:
        part = self._main_board()
        if part is None or not self.code:
            return {}
        modes, complete = read_pin_modes(self.code, BOARDS[part.type])
        if modes:
            self.notices.append(
                f"Los modos de {part.id} salen de pinMode en el código. Compruébalos."
            )
        if not complete:
            self.notices.append("Hay llamadas a pinMode que no se pudieron leer.")
        return modes


def read_pin_modes(code: str, board: Board) -> tuple[dict[str, str], bool]:
    """Modos escritos sin ambigüedad en ``pinMode`` y si se entendieron todas las llamadas."""
    code = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', " ", code, flags=re.DOTALL)
    found: dict[str, set[str]] = {}
    complete = True
    for match in re.finditer(r"\bpinMode\s*\(\s*([^,()]+?)\s*,\s*(\w+)\s*\)", code):
        pin = board.code_pin(_constant(match[1], code))
        mode = {"OUTPUT": "output", "INPUT": "input"}.get(match[2])
        if match[2] in {"INPUT_PULLUP", "INPUT_PULLDOWN"}:
            mode = "input"
        if pin is None or mode is None:
            complete = False
            continue
        found.setdefault(pin, set()).add(mode)
    if len(re.findall(r"\bpinMode\s*\(", code)) != sum(
        1 for _ in re.finditer(r"\bpinMode\s*\(\s*[^,()]+?\s*,\s*\w+\s*\)", code)
    ):
        complete = False
    modes = {pin: next(iter(values)) for pin, values in found.items() if len(values) == 1}
    if not complete:
        # Una llamada sin leer podría convertir en salida lo que parece una entrada.
        modes = {pin: mode for pin, mode in modes.items() if mode == "output"}
    return modes, complete


def _constant(text: str, code: str) -> str:
    """Valor de un nombre, solo si se define una vez y nunca cambia."""
    if not re.fullmatch(r"[A-Za-z_]\w*", text):
        return text
    name = re.escape(text)
    defines = re.findall(rf"#\s*define\s+{name}\s+(\w+)", code)
    assigned = re.findall(rf"\b{name}\s*=(?!=)\s*(\w+)\s*[;,]", code)
    writes = re.findall(
        rf"\b{name}\s*(?:=(?!=)|\+\+|--|[-+*/%&|^]=|<<=|>>=)|(?:\+\+|--|&)\s*{name}\b", code
    )
    if re.search(rf"\b\w+\s+{name}\s*[,)]", code) and not defines:
        return text  # También es el parámetro de una función.
    if len(defines) == 1 and not writes:
        return defines[0]
    if not defines and len(assigned) == len(writes) == 1:
        return assigned[0]
    return text


def _unique(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^A-Za-z0-9_+-]", "_", name)[:56] or "X"
    if base == "N1":
        base, number = "N", 1
    elif base not in taken:
        return base
    else:
        number = 2
    while f"{base}{number}" in taken:
        number += 1
    return f"{base}{number}"
