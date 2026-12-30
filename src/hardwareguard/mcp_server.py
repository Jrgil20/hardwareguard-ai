"""Servidor MCP local. No usa red, claves, cámara ni archivos de la persona."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from hardwareguard.application.profiles import AssistanceLevel, present
from hardwareguard.application.review import review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import CircuitInput
from hardwareguard.contracts.report import PresentationOutput
from hardwareguard.domain.circuit import Component, PinMode, PinRole

_MODES = {
    PinMode.INPUT: "una entrada",
    PinMode.OUTPUT: "una salida",
    PinMode.UNKNOWN: "de modo desconocido",
}
_READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

server = MCPServer(
    "hardwareguard",
    instructions=(
        "Revisa circuitos de baja tensión con reglas deterministas. Describe el circuito como "
        "redes de pines, muéstraselo a la persona y llama a check_circuit cuando lo confirme. "
        "No inventes tensiones, modos de GPIO ni límites: omítelos si no se conocen. El veredicto "
        "es el de la herramienta; no lo sustituyas ni lo suavices."
    ),
)


def _claims(component: Component) -> list[str]:
    """Datos que una foto no muestra y que la persona debe comprobar."""
    claims = []
    if component.resistance_ohm is not None:
        claims.append(f"{component.resistance_ohm:g} Ω")
    for pin in component.pins:
        if pin.voltage_v is not None:
            claims.append(f"{pin.ref} entrega {pin.voltage_v:g} V")
        if pin.max_voltage_v is not None:
            claims.append(f"{pin.ref} admite hasta {pin.max_voltage_v:g} V")
        if pin.role is PinRole.GPIO:
            claims.append(f"{pin.ref} es {_MODES[pin.mode]}")
    return claims


@server.tool(annotations=_READ_ONLY)
def check_circuit(
    circuit: CircuitInput,
    confirmed_by_user: Annotated[
        bool,
        Field(
            description="true solo si la persona vio esta lista de componentes, conexiones y "
            "tensiones y dijo que coincide con su montaje."
        ),
    ],
    level: AssistanceLevel = AssistanceLevel.BEGINNER,
) -> dict[str, Any]:
    """Busca cortocircuitos, tensión excesiva en pines y LED sin resistencia.

    Una red agrupa todos los pines unidos. Los cables no son componentes. Sin confirmación no
    hay veredicto: se devuelve lo que la persona debe comprobar.
    """
    data = circuit.to_domain()
    if not confirmed_by_user:
        return {
            "status": "needs_confirmation",
            "ask_user": {
                "components": [
                    "; ".join([f"{c.id}: {c.part or c.kind.value}", *_claims(c)])
                    for c in data.components
                ],
                "connections": [" + ".join(net.pin_refs) for net in data.nets],
            },
        }
    review = present(review_circuit(data, load_catalog()), level)
    return {
        "status": "reviewed",
        **PresentationOutput.from_presentation(review).model_dump(mode="json"),
    }


@server.tool(annotations=_READ_ONLY)
def list_parts() -> list[dict[str, Any]]:
    """Componentes con límites citados. Usa estos nombres exactos en ``part`` y en los pines."""
    catalog = load_catalog()
    entries = (catalog.find(part) for part in catalog.parts())
    return [
        {
            "part": entry.part,
            "pins": [pin for limit in entry.limits for pin in limit.pins],
            "notes": list(entry.notes),
            "datasheet": entry.document.url,
        }
        for entry in entries
        if entry is not None
    ]


def main() -> None:
    server.run()
