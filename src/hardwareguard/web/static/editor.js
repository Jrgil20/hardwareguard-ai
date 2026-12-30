// Lista editable de componentes.
import { addComponent, changed, circuit, connect, KINDS, load, netOf, refOf, removeComponent } from "./circuit.js";
import { $, el, field, select } from "./dom.js";

const ROLES = { source: "Alimentación", ground: "Tierra", gpio: "GPIO", input: "Entrada", passive: "Pasivo", anode: "Ánodo", cathode: "Cátodo", unknown: "Desconocido" };
const MODES = { unknown: "No lo sé", input: "Entrada", output: "Salida" };
const ID = /^[A-Za-z0-9_+-]{1,64}$/;
const opened = new Set();
let catalog = {};

export function setCatalog(parts) {
  catalog = parts;
}

function keyed(control, key) {
  control.dataset.key = key;
  return control;
}

export function numberInput(target, key, name) {
  const input = keyed(el("input", { type: "number", min: "0", step: "any", inputMode: "decimal", value: target[key] ?? "", placeholder: "Sin dato" }), `${name}:${key}`);
  input.oninput = () => input.setCustomValidity("");
  input.onchange = () => {
    input.setCustomValidity(input.value !== "" && Number(input.value) <= 0 ? "Debe ser mayor que cero" : "");
    if (!input.reportValidity()) return;
    if (input.value === "") delete target[key];
    else target[key] = Number(input.value);
    changed();
  };
  return input;
}

function pinRow(component, pin) {
  const ref = refOf(component, pin);
  const nets = { "": "Sin conectar", ...Object.fromEntries(circuit().nets.map((net) => [net.id, net.id])), "+": "Red nueva" };
  const row = el("div", { className: "pin" }, el("strong", { textContent: pin.id }));
  row.append(field("Red", keyed(select(nets, netOf(ref)?.id ?? "", (value) => connect(ref, value)), `${ref}:net`)));
  if (!["resistor", "led", "npn", "diode", "coil"].includes(component.kind)) {
    row.append(field("Función", keyed(select(ROLES, pin.role, (value) => {
      pin.role = value;
      if (value !== "gpio") delete pin.mode;
      if (!["gpio", "source"].includes(value)) delete pin.voltage_v;
      changed();
    }), `${ref}:role`)));
  }
  if (pin.role === "gpio") {
    row.append(field("Modo", keyed(select(MODES, pin.mode ?? "unknown", (value) => { pin.mode = value; changed(); }), `${ref}:mode`)));
  }
  if (["gpio", "source"].includes(pin.role)) row.append(field("Tensión (V)", numberInput(pin, "voltage_v", ref)));
  if (["gpio", "input", "unknown"].includes(pin.role)) row.append(field("Máximo (V)", numberInput(pin, "max_voltage_v", ref)));
  return row;
}

function addPin(component) {
  const list = `pins-${component.id}`;
  const input = keyed(el("input", { required: true, pattern: "[A-Za-z0-9_+\\-]{1,64}", ariaLabel: `Pin nuevo de ${component.id}`, placeholder: "Nombre del pin" }), `${component.id}:new-pin`);
  input.setAttribute("list", list);
  const options = (catalog[component.part] ?? []).map((pin) => el("option", { value: pin }));
  const form = el("form", { className: "bar" }, input, el("datalist", { id: list }, options), el("button", { textContent: "Añadir pin" }));
  form.onsubmit = (event) => {
    event.preventDefault();
    const id = input.value.trim();
    input.setCustomValidity(component.pins.some((pin) => pin.id === id) ? "Ese pin ya existe" : "");
    if (!ID.test(id) || !form.reportValidity()) return;
    component.pins.push({ id, role: "unknown" });
    changed();
  };
  input.oninput = () => input.setCustomValidity("");
  return form;
}

function componentTools(component) {
  const tools = el("div", { className: "bar tools" });
  if (component.kind === "resistor") tools.append(field("Valor (Ω)", numberInput(component, "resistance_ohm", component.id)));
  if (["microcontroller", "other"].includes(component.kind)) {
    const parts = { "": "Fuera del catálogo", ...Object.fromEntries(Object.keys(catalog).map((part) => [part, part])) };
    if (component.part && !(component.part in parts)) parts[component.part] = component.part;
    tools.append(field("Parte", keyed(select(parts, component.part ?? "", (value) => {
      if (value) component.part = value;
      else delete component.part;
      changed();
    }), `${component.id}:part`)), addPin(component));
  }
  tools.append(el("button", {
    type: "button", className: "quiet", textContent: `Quitar ${component.id}`,
    onclick: () => {
      const before = structuredClone(circuit());
      removeComponent(component);
      notify(`Se quitó ${component.id}.`, "Deshacer", () => load(before));
    },
  }));
  return tools;
}

function componentRow(component) {
  const links = component.pins.map((pin) => `${pin.id} → ${netOf(refOf(component, pin))?.id ?? "sin conectar"}`).join(", ");
  const row = el("details", { open: opened.has(component.id) },
    el("summary", {}, el("strong", { textContent: component.id }), el("span", { textContent: component.part ?? KINDS[component.kind] }), el("span", { className: "links", textContent: links })),
    el("div", { className: "component" }, component.pins.map((pin) => pinRow(component, pin)), componentTools(component)));
  row.dataset.component = component.id;
  row.ontoggle = () => (row.open ? opened.add(component.id) : opened.delete(component.id));
  return row;
}

export function notify(message, action, onclick) {
  const button = action ? el("button", { type: "button", textContent: action, onclick: () => { notify(""); onclick(); } }) : null;
  $("notice").replaceChildren(...[message, button].filter(Boolean));
  $("notice").hidden = !message;
}

export function renderEditor() {
  const focused = document.activeElement?.dataset?.key;
  $("components").replaceChildren(...circuit().components.map(componentRow));
  if (focused) $("components").querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
}

export function editComponent(id) {
  opened.add(id);
  const row = $("components").querySelector(`[data-component="${CSS.escape(id)}"]`);
  if (!row) return;
  row.open = true;
  row.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  row.querySelector("summary").focus({ preventScroll: true });
}

$("add").append("Añadir", ...Object.entries(KINDS).map(([kind, name]) => el("button", {
  type: "button", textContent: name,
  onclick: () => {
    const id = addComponent(kind);
    changed();
    editComponent(id);
  },
})));
