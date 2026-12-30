// Esquema en escalera: alimentación arriba, tierra abajo y componentes en medio.
import { circuit, KINDS, netKind, netOf, netVoltage, refOf } from "./circuit.js";
import { svg, volts } from "./dom.js";

const PIN = 62;
const GAP = 34;
const RAIL = 34;
const LEFT = 136;
const BODY = 118;

const diode = (x, y) => [
  svg("path", { d: `M${x - 24} ${y}h16M${x + 8} ${y}h16M${x + 8} ${y - 9}v18`, class: "symbol" }),
  svg("path", { d: `M${x - 8} ${y - 9}v18l16 -9z`, class: "symbol solid" }),
];

const SYMBOLS = {
  resistor: (x, y) => [svg("path", { d: `M${x - 28} ${y}h8l4 -8l8 16l8 -16l8 16l8 -16l4 8h8`, class: "symbol" })],
  led: diode,
  diode,
  coil: (x, y) => [svg("path", { d: `M${x - 28} ${y}h8${"a5 5 0 0 1 10 0".repeat(4)}h8`, class: "symbol" })],
  supply: (x, y) => [svg("path", { d: `M${x - 24} ${y}h20M${x - 4} ${y - 11}v22M${x + 4} ${y - 5}v10M${x + 4} ${y}h20`, class: "symbol" })],
};

const short = (text, size) => (text.length > size ? `${text.slice(0, size - 1)}…` : text);

function label(text, x, y, className) {
  const node = svg("text", { x, y, class: className });
  node.textContent = text;
  return node;
}

function subtitle(component) {
  if (component.part) return component.part;
  if (component.resistance_ohm) return `${component.resistance_ohm.toLocaleString("es")} Ω`;
  return KINDS[component.kind];
}

function marks(findings) {
  const found = { pins: new Map(), nets: new Map(), values: new Map() };
  const mark = (map, key, outcome) => { if (map.get(key) !== "fault") map.set(key, outcome); };
  for (const finding of findings) {
    for (const pin of finding.pins) mark(found.pins, pin, finding.outcome);
    for (const net of finding.nets) mark(found.nets, net, finding.outcome);
    for (const { pin, quantity, volts: value } of finding.values) {
      found.values.set(pin, quantity === "max_voltage_v" ? `máx. ${volts(value)}` : volts(value));
    }
  }
  return found;
}

export function drawSchematic(findings, onSelect) {
  const { components, nets } = circuit();
  const flagged = marks(findings);
  const kinds = new Map(nets.map((net) => [net.id, netKind(net)]));
  const top = nets.filter((net) => kinds.get(net.id) !== "ground")
    .sort((a, b) => (netVoltage(b) ?? -1) - (netVoltage(a) ?? -1));
  const bottom = nets.filter((net) => kinds.get(net.id) === "ground");
  const bodyY = 24 + top.length * RAIL + 26;
  const railY = new Map([
    ...top.map((net, index) => [net.id, 24 + index * RAIL]),
    ...bottom.map((net, index) => [net.id, bodyY + BODY + 44 + index * RAIL]),
  ]);

  const wires = [];
  const bodies = [];
  const texts = [];
  const ends = new Map();
  let x = LEFT + 18;
  for (const component of components) {
    const sides = { top: [], bottom: [] };
    for (const pin of component.pins) {
      const net = netOf(refOf(component, pin));
      const down = net ? kinds.get(net.id) === "ground" : ["ground", "cathode"].includes(pin.role);
      sides[down ? "bottom" : "top"].push({ pin, net });
    }
    const detail = subtitle(component);
    const width = Math.max(112, detail.length * 8.5 + 24, Math.max(sides.top.length, sides.bottom.length) * PIN + 12);
    const center = x + width / 2;
    let state = "";
    for (const [side, list] of Object.entries(sides)) {
      const above = side === "top";
      const edge = above ? bodyY : bodyY + BODY;
      list.forEach(({ pin, net }, index) => {
        const ref = refOf(component, pin);
        const px = center + (index - (list.length - 1) / 2) * PIN;
        const mark = flagged.pins.get(ref) ?? "";
        if (mark && state !== "fault") state = mark;
        const end = net ? railY.get(net.id) : edge + (above ? -14 : 14);
        const kind = net ? kinds.get(net.id) : "loose";
        wires.push(svg("path", { d: `M${px} ${edge}V${end}`, class: `wire ${kind} ${mark}` }));
        wires.push(svg("circle", { cx: px, cy: end, r: net ? 4.5 : 3.5, class: `joint ${kind} ${mark}` }));
        if (net) ends.set(net.id, Math.max(ends.get(net.id) ?? 0, px));
        texts.push(label(short(pin.id, 8), px, above ? bodyY + 17 : bodyY + BODY - 9, `pin-name ${mark}`));
        if (flagged.values.has(ref)) texts.push(label(flagged.values.get(ref), px + 7, above ? edge - 8 : edge + 18, `value ${mark}`));
      });
    }
    const drawing = SYMBOLS[component.kind]?.(center, bodyY + 40) ?? [];
    const body = svg("g", { class: `body ${state}`, role: "button", tabindex: "0", "aria-label": `Editar ${component.id}, ${KINDS[component.kind]}` },
      svg("rect", { x, y: bodyY, width, height: BODY, rx: 6 }), ...drawing,
      label(short(component.id, 12), center, bodyY + (drawing.length ? 70 : 58), "name"),
      label(detail, center, bodyY + (drawing.length ? 87 : 75), "detail"));
    body.onclick = () => onSelect(component.id);
    body.onkeydown = (event) => {
      if (!["Enter", " "].includes(event.key)) return;
      event.preventDefault();
      onSelect(component.id);
    };
    bodies.push(body);
    x += width + GAP;
  }

  const rails = [...top, ...bottom].flatMap((net) => {
    const y = railY.get(net.id);
    const style = `${kinds.get(net.id)} ${flagged.nets.get(net.id) ?? ""}`;
    const voltage = netVoltage(net);
    return [
      svg("path", { d: `M${LEFT} ${y}H${ends.get(net.id) ?? LEFT + 30}`, class: `wire ${style}` }),
      label(short(net.id, 9), 4, y + 5, `rail-name ${style}`),
      label(voltage === null ? "" : volts(voltage), LEFT - 8, y + 5, `rail-voltage ${style}`),
    ];
  });

  const width = x + 24;
  const height = bodyY + BODY + 30 + Math.max(1, bottom.length) * RAIL;
  const picture = svg("svg", { viewBox: `0 0 ${width} ${height}`, width, height, role: "group", "aria-label": "Esquema del circuito. Elige un componente para editarlo." },
    ...rails, ...wires, ...bodies, ...texts);
  // Con muchos componentes se desplaza en vez de encogerse hasta no leerse.
  picture.style.minWidth = `${Math.round(width * 0.8)}px`;
  return picture;
}
