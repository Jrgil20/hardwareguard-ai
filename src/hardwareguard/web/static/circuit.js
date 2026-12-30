// Circuito abierto. Cada vista (manual y cámara) conserva el suyo.
const EMPTY = { schema_version: 1, components: [], nets: [] };
const circuits = { manual: structuredClone(EMPTY), camera: structuredClone(EMPTY) };
const listeners = [];
let view = "manual";

export const KINDS = { supply: "Fuente", resistor: "Resistencia", led: "LED", microcontroller: "Microcontrolador", npn: "Transistor NPN", diode: "Diodo", coil: "Bobina", other: "Otro" };
const PREFIX = { supply: "PS", resistor: "R", led: "D", microcontroller: "U", npn: "Q", diode: "D", coil: "K", other: "X" };
const NEW_PINS = {
  supply: [{ id: "POS", role: "source", voltage_v: 5 }, { id: "GND", role: "ground" }],
  resistor: [{ id: "1", role: "passive" }, { id: "2", role: "passive" }],
  led: [{ id: "A", role: "anode" }, { id: "K", role: "cathode" }],
  microcontroller: [{ id: "GND", role: "ground" }],
  npn: ["B", "C", "E"].map((id) => ({ id, role: "passive" })),
  diode: [{ id: "A", role: "anode" }, { id: "K", role: "cathode" }],
  coil: [{ id: "1", role: "passive" }, { id: "2", role: "passive" }],
  other: [{ id: "1", role: "unknown" }],
};

export const circuit = () => circuits[view];
export const onChange = (listener) => listeners.push(listener);
export const changed = () => listeners.forEach((listener) => listener());

export function load(data) {
  circuits[view] = structuredClone(data);
  changed();
}

export function useView(next) {
  view = next;
  changed();
}

export const clear = () => load(EMPTY);
export const refOf = (component, pin) => `${component.id}.${pin.id}`;
export const netOf = (ref) => circuit().nets.find((net) => net.pins.includes(ref));

export function sourcesWithoutVoltage() {
  return circuit().components.flatMap((component) => component.pins
    .filter((pin) => pin.role === "source" && pin.voltage_v === undefined)
    .map((pin) => ({ component, pin })));
}

function detach(ref) {
  const { nets } = circuit();
  for (const net of nets) net.pins = net.pins.filter((pin) => pin !== ref);
  circuit().nets = nets.filter((net) => net.pins.length);
}

export function connect(ref, netId) {
  detach(ref);
  const { nets } = circuit();
  if (netId === "+") {
    let number = 1;
    while (nets.some((net) => net.id === `N${number}`)) number += 1;
    nets.push({ id: `N${number}`, pins: [ref] });
  } else if (netId) {
    const net = nets.find((item) => item.id === netId);
    if (net) net.pins.push(ref);
    else nets.push({ id: netId, pins: [ref] });
  }
  changed();
}

export function addComponent(kind) {
  let number = 1;
  while (circuit().components.some((item) => item.id === `${PREFIX[kind]}${number}`)) number += 1;
  const id = `${PREFIX[kind]}${number}`;
  circuit().components.push({ id, kind, pins: structuredClone(NEW_PINS[kind]) });
  return id;
}

export function removeComponent(component) {
  for (const pin of component.pins) detach(refOf(component, pin));
  circuit().components = circuit().components.filter((item) => item !== component);
  changed();
}

const pinsOf = (net) => circuit().components.flatMap((component) => component.pins
  .filter((pin) => net.pins.includes(refOf(component, pin))));

// Una red es de alimentación si tiene una fuente, aunque también toque tierra.
export function netKind(net) {
  const roles = pinsOf(net).map((pin) => pin.role);
  if (roles.includes("source")) return "power";
  return roles.includes("ground") ? "ground" : "signal";
}

export function netVoltage(net) {
  const values = pinsOf(net).filter((pin) => pin.role === "source" && pin.voltage_v).map((pin) => pin.voltage_v);
  if (values.length) return Math.max(...values);
  return netKind(net) === "ground" ? 0 : null;
}
