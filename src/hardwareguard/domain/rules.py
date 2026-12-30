"""Reglas eléctricas HG001 a HG004."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .circuit import Circuit, Component, ComponentKind, Pin, PinMode, PinRole
from .findings import Finding, Measurement, Outcome, Severity
from .topology import reachable_nets

# Pin que recibe tensión y pines que podrían excederlo.
type _Doubt = tuple[Pin, list[Pin]]
_MAX_NAMES = 4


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
    # Los pines unidos por componentes comparten duda: se cuentan una sola vez.
    remote_doubts: dict[frozenset[str], list[_Doubt]] = {}
    for net in circuit.nets:
        pins = circuit.pins_in(net.id)
        reachable = reachable_nets(circuit, net.id)
        remote = [pin for other in sorted(reachable) for pin in circuit.pins_in(other)]
        direct_doubts: list[_Doubt] = []
        for receiver in pins:
            if not _is_receiver(receiver):
                continue
            drivers = _risky_drivers(receiver, [p for p in pins if p.ref != receiver.ref])
            faults = [p for p in drivers if _is_known_excess(p, receiver)]
            if faults:
                yield _overvoltage(
                    circuit, receiver, faults, "recibe más tensión de la que admite."
                )
            if uncertain := [p for p in drivers if p not in faults]:
                direct_doubts.append((receiver, uncertain))

            if not (distant := _risky_drivers(receiver, remote)):
                continue
            if pulled := _pull_up_sources(circuit, receiver):
                yield _overvoltage(
                    circuit,
                    receiver,
                    pulled,
                    "recibe más tensión de la que admite a través de una resistencia.",
                )
            else:
                remote_doubts.setdefault(reachable | {net.id}, []).append((receiver, distant))
        if direct_doubts:
            names = _names([receiver for receiver, _ in direct_doubts])
            yield _voltage_doubt(
                circuit, direct_doubts, f"No se puede descartar un exceso de tensión en {names}."
            )
    for doubts in remote_doubts.values():
        verb = "llega" if len(doubts) == 1 else "llegan"
        names = _names([receiver for receiver, _ in doubts])
        yield _voltage_doubt(
            circuit,
            doubts,
            f"{names[:1].upper() if len(doubts) > _MAX_NAMES else names[:1]}{names[1:]} {verb} a "
            "otra tensión a través de componentes. Esta versión no calcula la tensión resultante.",
            remote=True,
        )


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


def _risky_drivers(receiver: Pin, others: Iterable[Pin]) -> list[Pin]:
    return [p for p in others if _may_drive(p) and _exceeds_or_unknown(p, receiver)]


def _is_known_excess(driver: Pin, receiver: Pin) -> bool:
    return (
        _is_active_positive(driver)
        and driver.voltage_v is not None
        and receiver.max_voltage_v is not None
    )


def _pull_up_sources(circuit: Circuit, receiver: Pin) -> list[Pin]:
    """Fuentes que fijan la tensión de una entrada solo a través de resistencias.

    Sin otro camino no circula corriente, y la entrada queda a la tensión de la fuente. Si hay
    cualquier otra pieza en el recorrido, no se puede afirmar y la lista queda vacía.
    """
    start = circuit.net_of(receiver.ref)
    if start is None or receiver.max_voltage_v is None or not _is_listening(receiver):
        return []
    resistors = {
        pin.ref: circuit.net_of(other.ref)
        for part in circuit.components
        if part.kind is ComponentKind.RESISTOR
        for pin, other in (part.pins, part.pins[::-1])
    }
    sources: list[Pin] = []
    visited, pending = {start}, [start]
    while pending:
        pins = circuit.pins_in(pending.pop())
        if any(p.role is PinRole.SOURCE for p in pins):
            sources += [p for p in pins if p.role is PinRole.SOURCE]
            continue
        for pin in pins:
            if pin.ref in resistors:
                net = resistors[pin.ref]
                if net is not None and net not in visited:
                    visited.add(net)
                    pending.append(net)
            elif not _is_listening(pin):
                return []
    exceeds = all(p.voltage_v is not None and p.voltage_v > receiver.max_voltage_v for p in sources)
    return sources if exceeds else []


def _is_listening(pin: Pin) -> bool:
    return pin.role is PinRole.INPUT or (pin.role is PinRole.GPIO and pin.mode is PinMode.INPUT)


def _overvoltage(circuit: Circuit, receiver: Pin, drivers: list[Pin], message: str) -> Finding:
    return _finding(
        "HG002",
        Outcome.FAULT,
        Severity.CRITICAL,
        f"El pin {receiver.ref} {message}",
        [receiver, *drivers],
        _nets_of(circuit, [receiver, *drivers]),
        values=[*_voltages(drivers), *_maximum(receiver)],
    )


def _voltage_doubt(
    circuit: Circuit, doubts: list[_Doubt], message: str, *, remote: bool = False
) -> Finding:
    receivers = [receiver for receiver, _ in doubts]
    drivers = [driver for _, group in doubts for driver in group]
    missing = [item for receiver, group in doubts for item in _missing_for_voltage(receiver, group)]
    if remote:
        missing += [f"tensión resultante en {receiver.ref}" for receiver in receivers]
    return _finding(
        "HG002",
        Outcome.INCONCLUSIVE,
        Severity.CRITICAL,
        message,
        [*receivers, *drivers],
        _nets_of(circuit, [*receivers, *drivers]),
        values=[*_voltages(drivers), *(value for pin in receivers for value in _maximum(pin))],
        missing=missing,
    )


def _names(pins: list[Pin]) -> str:
    refs = sorted(pin.ref for pin in pins)
    if len(refs) > _MAX_NAMES:
        return f"varios pines ({len(refs)})"
    return " y ".join([", ".join(refs[:-1]), refs[-1]] if len(refs) > 1 else refs)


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


def check_common_ground(circuit: Circuit) -> Iterator[Finding]:
    """HG004: tierras sin unir. Las demás reglas comparan tensiones con la misma tierra."""
    grounds: dict[str, list[Pin]] = {}
    for part in circuit.components:
        if not any(p.role is not PinRole.GROUND and _is_joined(circuit, p) for p in part.pins):
            continue
        pins = [p for p in part.pins if p.role is PinRole.GROUND]
        joined = [p for p in pins if _is_joined(circuit, p)]
        for pin in joined or pins:
            grounds.setdefault(circuit.net_of(pin.ref) or pin.ref, []).append(pin)
    if len(grounds) > 1:
        firsts = sorted(min(p.ref for p in pins) for pins in grounds.values())
        pins = [p for group in grounds.values() for p in group]
        yield _finding(
            "HG004",
            Outcome.INCONCLUSIVE,
            Severity.HIGH,
            "Hay tierras sin unir. Sin una tierra común no se pueden comparar las tensiones.",
            pins,
            _nets_of(circuit, pins),
            missing=[f"unión entre {firsts[0]} y {other}" for other in firsts[1:]],
        )


def _is_joined(circuit: Circuit, pin: Pin) -> bool:
    net = circuit.net_of(pin.ref)
    return net is not None and len(circuit.pins_in(net)) > 1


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
