"""Reglas eléctricas HG001, HG002 y HG003."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .circuit import Circuit, Component, ComponentKind, Pin, PinRole
from .findings import Finding, Measurement, Outcome, Severity
from .topology import reachable_nets


def check_supply_short(circuit: Circuit) -> Iterator[Finding]:
    """HG001: alimentaciones unidas entre sí o con tierra."""
    for net in circuit.nets:
        pins = circuit.pins_in(net.id)
        sources = [p for p in pins if p.role is PinRole.SOURCE]
        grounds = [p for p in pins if p.role is PinRole.GROUND]
        outputs = [p for p in pins if p.is_output]
        rails = sources + grounds

        if (sources and grounds) or len({p.voltage_v for p in sources}) > 1:
            yield _finding(
                "HG001",
                Outcome.FAULT,
                Severity.CRITICAL,
                "Cortocircuito: la red une alimentaciones distintas o una alimentación con tierra.",
                rails,
                [net.id],
                values=_voltages(rails),
            )
            continue

        unknown = [p for p in pins if p.role is PinRole.UNKNOWN]
        if rails and unknown:
            yield _finding(
                "HG001",
                Outcome.INCONCLUSIVE,
                Severity.CRITICAL,
                "Hay pines de función desconocida unidos a una alimentación o a tierra.",
                rails + unknown,
                [net.id],
                values=_voltages(rails),
                missing=[f"función del pin {p.ref}" for p in unknown],
            )

        undefined = [p for p in pins if p.is_undefined_gpio] if rails else []
        if outputs and (rails or len(outputs) > 1):
            yield _finding(
                "HG001",
                Outcome.INCONCLUSIVE,
                Severity.CRITICAL,
                "Una salida está unida a otra salida, a una alimentación o a tierra. "
                "Puede haber un cortocircuito según el nivel que escriba el programa.",
                rails + outputs,
                [net.id],
                values=_voltages(rails + outputs),
                missing=[f"nivel que entrega {p.ref}" for p in outputs],
            )
        if undefined:
            yield _finding(
                "HG001",
                Outcome.INCONCLUSIVE,
                Severity.CRITICAL,
                "Un GPIO está unido a una alimentación o a tierra. "
                "Si funciona como salida, puede haber un cortocircuito.",
                rails + undefined,
                [net.id],
                values=_voltages(rails + undefined),
                missing=[f"modo de {p.ref}" for p in undefined],
            )


def check_pin_overvoltage(circuit: Circuit) -> Iterator[Finding]:
    """HG002: tensión superior al máximo de un pin."""
    for net in circuit.nets:
        pins = circuit.pins_in(net.id)
        remote = tuple(
            pin
            for other in sorted(reachable_nets(circuit, net.id))
            for pin in circuit.pins_in(other)
        )
        for receiver in pins:
            if not _is_receiver(receiver):
                continue
            direct = [p for p in pins if p.ref != receiver.ref]
            yield from _check_direct(circuit, receiver, direct)
            yield from _check_through_components(circuit, receiver, remote)


def _is_receiver(pin: Pin) -> bool:
    return pin.max_voltage_v is not None or pin.role in {
        PinRole.INPUT,
        PinRole.GPIO,
        PinRole.UNKNOWN,
    }


def _is_active_positive(pin: Pin) -> bool:
    return pin.role is PinRole.SOURCE or pin.is_output


def _may_drive(pin: Pin) -> bool:
    return _is_active_positive(pin) or pin.is_undefined_gpio or pin.role is PinRole.UNKNOWN


def _exceeds_or_unknown(driver: Pin, receiver: Pin) -> bool:
    if driver.voltage_v is None or receiver.max_voltage_v is None:
        return True
    return driver.voltage_v > receiver.max_voltage_v


def _check_direct(circuit: Circuit, receiver: Pin, others: list[Pin]) -> Iterator[Finding]:
    drivers = [p for p in others if _may_drive(p) and _exceeds_or_unknown(p, receiver)]
    faults = [
        p
        for p in drivers
        if _is_active_positive(p) and p.voltage_v is not None and receiver.max_voltage_v is not None
    ]
    if faults:
        yield _finding(
            "HG002",
            Outcome.FAULT,
            Severity.CRITICAL,
            f"El pin {receiver.ref} recibe más tensión de la que admite.",
            [receiver, *faults],
            _nets_of(circuit, [receiver]),
            values=[*_voltages(faults), *_maximum(receiver)],
        )
    uncertain = [p for p in drivers if p not in faults]
    if uncertain:
        yield _finding(
            "HG002",
            Outcome.INCONCLUSIVE,
            Severity.CRITICAL,
            f"No se puede descartar un exceso de tensión en {receiver.ref}.",
            [receiver, *uncertain],
            _nets_of(circuit, [receiver]),
            values=[*_voltages(uncertain), *_maximum(receiver)],
            missing=_missing_for_voltage(receiver, uncertain),
        )


def _check_through_components(
    circuit: Circuit, receiver: Pin, remote: tuple[Pin, ...]
) -> Iterator[Finding]:
    drivers = [p for p in remote if _may_drive(p) and _exceeds_or_unknown(p, receiver)]
    if drivers:
        yield _finding(
            "HG002",
            Outcome.INCONCLUSIVE,
            Severity.CRITICAL,
            f"{receiver.ref} llega a otra tensión a través de componentes. "
            "Esta versión no calcula la tensión resultante.",
            [receiver, *drivers],
            _nets_of(circuit, [receiver, *drivers]),
            values=[*_voltages(drivers), *_maximum(receiver)],
            missing=[
                *_missing_for_voltage(receiver, drivers),
                f"tensión resultante en {receiver.ref}",
            ],
        )


def _missing_for_voltage(receiver: Pin, drivers: Iterable[Pin]) -> list[str]:
    missing = []
    if receiver.max_voltage_v is None:
        missing.append(f"tensión máxima de {receiver.ref}")
    for pin in drivers:
        if pin.role is PinRole.UNKNOWN:
            missing.append(f"función del pin {pin.ref}")
            continue
        if pin.voltage_v is None:
            missing.append(f"tensión de {pin.ref}")
        if pin.is_undefined_gpio:
            missing.append(f"modo de {pin.ref}")
    return missing


@dataclass(frozen=True, slots=True)
class _Terminal:
    """Pin que puede fijar la tensión de un extremo del LED."""

    pin: Pin
    volts: float | None
    certain: bool


def check_led_without_limiter(circuit: Circuit) -> Iterator[Finding]:
    """HG003: LED entre dos tensiones sin una resistencia en el camino."""
    for led in circuit.components:
        if led.kind is not ComponentKind.LED:
            continue
        anode = next(p for p in led.pins if p.role is PinRole.ANODE)
        cathode = next(p for p in led.pins if p.role is PinRole.CATHODE)
        anode_net = circuit.net_of(anode.ref)
        cathode_net = circuit.net_of(cathode.ref)
        if anode_net is None or cathode_net is None or anode_net == cathode_net:
            continue
        yield from _check_led(circuit, led, anode_net, cathode_net)


def _check_led(
    circuit: Circuit, led: Component, anode_net: str, cathode_net: str
) -> Iterator[Finding]:
    direct = _conducting_pairs(
        _high_terminals(circuit, [anode_net]), _low_terminals(circuit, [cathode_net])
    )
    certain = [pair for pair in direct if _is_certain(*pair)]
    if certain:
        pins = [p for high, low in certain for p in (high.pin, low.pin)]
        yield _finding(
            "HG003",
            Outcome.FAULT,
            Severity.HIGH,
            f"El LED {led.id} está conectado sin resistencia limitadora.",
            [*led.pins, *pins],
            [anode_net, cathode_net],
            values=_voltages(pins),
        )
        return

    if direct:
        pins = [p for high, low in direct for p in (high.pin, low.pin)]
        yield _finding(
            "HG003",
            Outcome.INCONCLUSIVE,
            Severity.HIGH,
            f"El LED {led.id} no tiene resistencia limitadora si estos pines lo alimentan.",
            [*led.pins, *pins],
            [anode_net, cathode_net],
            values=_voltages(pins),
            missing=_missing_for_led(pins),
        )
        return

    # Un camino sin resistencias que cruza otros componentes no permite afirmar
    # que la corriente esté limitada ni que no lo esté.
    skip = {"skip_kinds": {ComponentKind.RESISTOR}, "skip_components": {led.id}}
    high_nets = {anode_net, *reachable_nets(circuit, anode_net, **skip)}
    low_nets = {cathode_net, *reachable_nets(circuit, cathode_net, **skip)}
    indirect = _conducting_pairs(
        _high_terminals(circuit, sorted(high_nets)), _low_terminals(circuit, sorted(low_nets))
    )
    if indirect:
        pins = [p for high, low in indirect for p in (high.pin, low.pin)]
        yield _finding(
            "HG003",
            Outcome.INCONCLUSIVE,
            Severity.HIGH,
            f"El LED {led.id} se alimenta a través de componentes que quizá no limiten "
            "la corriente.",
            [*led.pins, *pins],
            [anode_net, cathode_net, *_nets_of(circuit, pins)],
            values=_voltages(pins),
            missing=[*_missing_for_led(pins), f"limitación de corriente en el camino de {led.id}"],
        )


def _high_terminals(circuit: Circuit, nets: Iterable[str]) -> list[_Terminal]:
    return [
        _Terminal(pin, pin.voltage_v, certain=_is_active_positive(pin))
        for net in nets
        for pin in circuit.pins_in(net)
        if _may_drive(pin)
    ]


def _low_terminals(circuit: Circuit, nets: Iterable[str]) -> list[_Terminal]:
    terminals = []
    for net in nets:
        for pin in circuit.pins_in(net):
            if pin.role is PinRole.SOURCE:
                terminals.append(_Terminal(pin, pin.voltage_v, certain=True))
            elif pin.role is PinRole.GROUND or _may_drive(pin):
                # Una salida puede escribir nivel bajo y absorber la corriente del LED.
                certain = pin.role is PinRole.GROUND or pin.is_output
                terminals.append(_Terminal(pin, 0.0, certain=certain))
    return terminals


def _conducting_pairs(
    highs: list[_Terminal], lows: list[_Terminal]
) -> list[tuple[_Terminal, _Terminal]]:
    return [
        (high, low)
        for high in highs
        for low in lows
        if high.pin.ref != low.pin.ref
        and (high.volts is None or low.volts is None or high.volts > low.volts)
    ]


def _is_certain(high: _Terminal, low: _Terminal) -> bool:
    if not (high.certain and low.certain):
        return False
    # Una salida activa siempre supera 0 V, aunque no se conozca su nivel exacto.
    return high.volts is not None or low.volts == 0.0


def _missing_for_led(pins: Iterable[Pin]) -> list[str]:
    missing = []
    for pin in pins:
        if pin.role is PinRole.UNKNOWN:
            missing.append(f"función del pin {pin.ref}")
        elif pin.is_undefined_gpio:
            missing.append(f"modo de {pin.ref}")
        elif pin.is_output and pin.voltage_v is None:
            missing.append(f"tensión de {pin.ref}")
    return missing


def _voltages(pins: Iterable[Pin]) -> list[Measurement]:
    values = []
    for pin in pins:
        if pin.role is PinRole.GROUND:
            values.append(Measurement(pin.ref, "voltage_v", 0.0))
        elif pin.voltage_v is not None:
            values.append(Measurement(pin.ref, "voltage_v", pin.voltage_v))
    return values


def _maximum(pin: Pin) -> list[Measurement]:
    if pin.max_voltage_v is None:
        return []
    return [Measurement(pin.ref, "max_voltage_v", pin.max_voltage_v)]


def _nets_of(circuit: Circuit, pins: Iterable[Pin]) -> list[str]:
    return [net for pin in pins if (net := circuit.net_of(pin.ref)) is not None]


def _finding(
    rule_id: str,
    outcome: Outcome,
    severity: Severity,
    message: str,
    pins: Iterable[Pin],
    nets: Iterable[str],
    *,
    values: Iterable[Measurement] = (),
    missing: Iterable[str] = (),
) -> Finding:
    return Finding(
        rule_id=rule_id,
        outcome=outcome,
        severity=severity,
        message=message,
        pins=tuple(sorted({p.ref for p in pins})),
        nets=tuple(sorted(set(nets))),
        values=tuple(sorted(set(values))),
        missing=tuple(sorted(set(missing))),
    )
