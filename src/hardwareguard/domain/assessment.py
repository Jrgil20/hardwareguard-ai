"""Aplica las reglas y obtiene el veredicto."""

from __future__ import annotations

from .circuit import Circuit, PinRole
from .findings import Assessment, Finding, Outcome, Verdict
from .rules import (
    check_coil_without_diode,
    check_common_ground,
    check_led_without_limiter,
    check_pin_overvoltage,
    check_supply_short,
)

_RULES = (
    ("HG001", check_supply_short),
    ("HG002", check_pin_overvoltage),
    ("HG003", check_led_without_limiter),
    ("HG004", check_common_ground),
    ("HG005", check_coil_without_diode),
)
_LIMITATIONS = (
    "HG001 solo detecta uniones directas; no calcula la corriente que pasa por los componentes.",
    "HG002 no calcula la tensión de un divisor resistivo ni la que llega por otros componentes.",
    "HG003 no comprueba si el valor de la resistencia es adecuado ni si el LED está invertido.",
    "HG004 no comprueba si dos tierras deben estar aisladas.",
    "HG005 solo reconoce una bobina si se declara como tal o si la activa un transistor NPN; no "
    "comprueba si el diodo es adecuado ni si el transistor soporta la corriente.",
)


def assess(circuit: Circuit) -> Assessment:
    findings = tuple(
        sorted(
            (finding for _, rule in _RULES for finding in rule(circuit)),
            key=lambda f: (f.rule_id, f.outcome is not Outcome.FAULT, f.nets, f.pins, f.message),
        )
    )
    incomplete = _incomplete_reasons(circuit)
    return Assessment(
        verdict=_verdict(findings, incomplete=bool(incomplete)),
        rules_applied=tuple(rule_id for rule_id, _ in _RULES),
        findings=findings,
        warnings=(*incomplete, *_unconnected_pins(circuit)),
        limitations=_LIMITATIONS,
    )


def _verdict(findings: tuple[Finding, ...], *, incomplete: bool) -> Verdict:
    if any(f.outcome is Outcome.FAULT for f in findings):
        return Verdict.FAULT
    if findings or incomplete:
        return Verdict.INCONCLUSIVE
    return Verdict.NO_FAULTS_DETECTED


def _incomplete_reasons(circuit: Circuit) -> tuple[str, ...]:
    if not circuit.components or not circuit.nets:
        return ("El circuito no tiene componentes o conexiones que revisar.",)
    connected = [p for p in circuit.all_pins() if circuit.net_of(p.ref) is not None]
    if not any(p.role in {PinRole.SOURCE, PinRole.GPIO} for p in connected):
        return ("No hay ninguna alimentación ni GPIO conectado; no se puede evaluar el circuito.",)
    return ()


def _unconnected_pins(circuit: Circuit) -> tuple[str, ...]:
    warnings = []
    for pin in sorted(circuit.all_pins(), key=lambda p: p.ref):
        net = circuit.net_of(pin.ref)
        if net is None or len(circuit.pins_in(net)) == 1:
            warnings.append(f"El pin {pin.ref} no está conectado a ningún otro.")
    return tuple(warnings)
