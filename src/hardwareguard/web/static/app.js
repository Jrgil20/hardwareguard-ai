// Todo el texto externo se inserta con textContent, nunca como HTML.
const $ = (id) => document.getElementById(id);
const KINDS = { supply: "Fuente", resistor: "Resistencia", led: "LED", microcontroller: "Microcontrolador", other: "Otro" };
const ROLES = { source: "Alimentación", ground: "Tierra", gpio: "GPIO", input: "Entrada", passive: "Pasivo", anode: "Ánodo", cathode: "Cátodo", unknown: "Desconocido" };
const MODES = { unknown: "No lo sé", input: "Entrada", output: "Salida" };
const VERDICTS = { fault: "Falla", inconclusive: "No concluyente", no_faults_detected: "Sin fallas detectadas" };
const SEVERITIES = { critical: "crítica", high: "alta" };
const RATINGS = { absolute_maximum: "máximo absoluto", operating: "límite de operación" };
const PREFIX = { supply: "PS", resistor: "R", led: "D", microcontroller: "U", other: "X" };
const ID = /^[A-Za-z0-9_+-]{1,64}$/;

let circuit = { schema_version: 1, components: [], nets: [] };
let catalog = {};
let reviewed = false;
let revision = 0;

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

function select(options, value, onchange) {
  const node = el("select", {}, ...Object.entries(options).map(([key, text]) => el("option", { value: key, textContent: text })));
  node.value = value;
  node.onchange = () => onchange(node.value);
  return node;
}

function field(text, control) {
  return el("label", {}, text, control);
}

export function notify(message) {
  $("stale").textContent = message;
  $("stale").hidden = !message;
}

function changed() {
  revision += 1;
  if (!reviewed) return;
  $("report").classList.add("old");
  notify("El circuito cambió después de esta revisión. Vuelve a revisarlo.");
}

const netOf = (ref) => circuit.nets.find((net) => net.pins.includes(ref));

function detach(ref) {
  for (const net of circuit.nets) net.pins = net.pins.filter((pin) => pin !== ref);
  circuit.nets = circuit.nets.filter((net) => net.pins.length);
}

function connect(ref, netId) {
  detach(ref);
  if (netId === "+") {
    let number = 1;
    while (circuit.nets.some((net) => net.id === `N${number}`)) number += 1;
    circuit.nets.push({ id: `N${number}`, pins: [ref] });
  } else if (netId) {
    const net = circuit.nets.find((item) => item.id === netId);
    if (net) net.pins.push(ref);
    else circuit.nets.push({ id: netId, pins: [ref] });
  }
}

function voltsInput(pin, key) {
  const input = el("input", { type: "number", min: "0", step: "any", inputMode: "decimal", value: pin[key] ?? "", placeholder: "—" });
  input.onchange = () => {
    if (input.value === "") delete pin[key];
    else pin[key] = Number(input.value);
    changed();
  };
  return input;
}

function pinRow(component, pin) {
  const ref = `${component.id}.${pin.id}`;
  const fixed = ["resistor", "led"].includes(component.kind);
  const nets = { "": "Sin conectar", ...Object.fromEntries(circuit.nets.map((net) => [net.id, net.id])), "+": "Red nueva" };
  const row = el("div", { className: "pin" }, el("strong", { textContent: pin.id }));
  row.append(field("Red", select(nets, netOf(ref)?.id ?? "", (value) => { connect(ref, value); changed(); render(); })));
  if (!fixed) {
    row.append(field("Función", select(ROLES, pin.role, (value) => {
      pin.role = value;
      if (value !== "gpio") delete pin.mode;
      if (!["gpio", "source"].includes(value)) delete pin.voltage_v;
      changed();
      render();
    })));
  }
  if (pin.role === "gpio") {
    row.append(field("Modo", select(MODES, pin.mode ?? "unknown", (value) => { pin.mode = value; changed(); })));
  }
  if (["gpio", "source"].includes(pin.role)) row.append(field("Tensión (V)", voltsInput(pin, "voltage_v")));
  if (["gpio", "input", "unknown"].includes(pin.role)) row.append(field("Máximo (V)", voltsInput(pin, "max_voltage_v")));
  return row;
}

function componentCard(component) {
  const card = el("article", { className: "component" });
  const head = el("div", { className: "bar" }, el("h3", { textContent: `${component.id} · ${KINDS[component.kind]}` }));
  if (["microcontroller", "other"].includes(component.kind)) {
    const parts = { "": "Fuera del catálogo", ...Object.fromEntries(Object.keys(catalog).map((part) => [part, part])) };
    if (component.part && !(component.part in parts)) parts[component.part] = component.part;
    head.append(field("Parte", select(parts, component.part ?? "", (value) => {
      if (value) component.part = value;
      else delete component.part;
      changed();
      render();
    })));
  }
  head.append(el("button", {
    type: "button", textContent: "Quitar", ariaLabel: `Quitar ${component.id}`,
    onclick: () => {
      for (const pin of component.pins) detach(`${component.id}.${pin.id}`);
      circuit.components = circuit.components.filter((item) => item !== component);
      changed();
      render();
    },
  }));
  card.append(head, ...component.pins.map((pin) => pinRow(component, pin)));
  if (["microcontroller", "other"].includes(component.kind)) card.append(addPin(component));
  return card;
}

function addPin(component) {
  const list = `pins-${component.id}`;
  const input = el("input", { required: true, pattern: "[A-Za-z0-9_+\\-]{1,64}", ariaLabel: `Pin nuevo de ${component.id}`, placeholder: "Nombre del pin" });
  input.setAttribute("list", list);
  const options = (catalog[component.part] ?? []).map((pin) => el("option", { value: pin }));
  const form = el("form", { className: "bar" }, input, el("datalist", { id: list }, ...options), el("button", { textContent: "Añadir pin" }));
  form.onsubmit = (event) => {
    event.preventDefault();
    const id = input.value.trim();
    input.setCustomValidity(component.pins.some((pin) => pin.id === id) ? "Ese pin ya existe" : "");
    if (!ID.test(id) || !form.reportValidity()) return;
    component.pins.push({ id, role: "unknown" });
    changed();
    render();
  };
  input.oninput = () => input.setCustomValidity("");
  return form;
}

function render() {
  const cards = circuit.components.map(componentCard);
  $("components").replaceChildren(...(cards.length ? cards : [el("p", { className: "muted", textContent: "No hay componentes. Añade uno o abre un ejemplo." })]));
}

export function load(data) {
  circuit = structuredClone(data);
  revision += 1;
  reviewed = false;
  notify("");
  $("report").classList.remove("old");
  $("report").replaceChildren(el("p", { className: "muted", textContent: "Todavía no se ha revisado este circuito." }));
  render();
}

export const currentCircuit = () => structuredClone(circuit);

export const missingVoltages = () => circuit.components.flatMap((component) => component.pins
  .filter((pin) => pin.role === "source" && pin.voltage_v === undefined)
  .map((pin) => `${component.id}.${pin.id}`));

function findingCard(finding, guidance) {
  const card = el("article", { className: "finding" },
    el("span", { className: `tag ${finding.outcome}`, textContent: `${VERDICTS[finding.outcome]} · gravedad ${SEVERITIES[finding.severity]}` }),
    el("h3", { textContent: finding.message }));
  const rows = [["Pines", finding.pins.join(", ")], ["Redes", finding.nets.join(", ")]];
  if (finding.values.length) {
    rows.push(["Valores", finding.values.map((v) => `${v.quantity === "max_voltage_v" ? "máximo de " : ""}${v.pin} = ${v.volts.toLocaleString("es")} V`).join("; ")]);
  }
  if (finding.missing.length) rows.push(["Falta", finding.missing.join("; ")]);
  if (guidance) rows.push(["Por qué", guidance.why], ["Qué hacer", guidance.how_to_fix]);
  rows.push(["Regla", finding.rule_id]);
  card.append(el("dl", {}, ...rows.flatMap(([key, value]) => [el("dt", { textContent: key }), el("dd", { textContent: value })])));
  return card;
}

function details(title, items) {
  if (!items.length) return null;
  return el("details", {}, el("summary", { textContent: `${title} (${items.length})` }), el("ul", {}, ...items));
}

const items = (texts) => texts.map((text) => el("li", { textContent: text }));

function showReport({ report, guidance, hidden_findings: hidden }) {
  const pending = new Map(guidance.map((entry) => [entry.rule_id, entry]));
  const cards = report.findings.map((finding) => {
    const help = pending.get(finding.rule_id);
    pending.delete(finding.rule_id);
    return findingCard(finding, help);
  });
  const citations = report.citations.map((c) => el("li", {},
    `${c.pin}: ${c.calculation} (${RATINGS[c.rating]}). `,
    el("a", { href: `${c.url}#page=${c.page}`, target: "_blank", rel: "noreferrer", textContent: `${c.document}, ${c.revision}, pág. ${c.page}` })));
  const blocks = [
    el("p", { className: `verdict ${report.verdict}`, textContent: VERDICTS[report.verdict] }),
    ...cards,
    hidden ? el("p", { className: "muted", textContent: `Hallazgos no críticos ocultos en el nivel experto: ${hidden}.` }) : null,
    details("Límites consultados", citations),
    details("Avisos", items([...report.warnings, ...report.notices])),
    details("Qué no comprueba", items(report.limitations)),
    el("p", { className: "muted", textContent: "Es una ayuda, no una garantía de que el circuito sea seguro." }),
  ];
  $("report").classList.remove("old");
  $("report").replaceChildren(...blocks.filter(Boolean));
}

export async function api(path, body) {
  const options = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? "El servidor no respondió correctamente");
  return data;
}

export async function review() {
  const missing = missingVoltages();
  if (missing.length) {
    notify(`Escribe la tensión de ${missing.join(", ")} para poder revisar.`);
    return;
  }
  const sent = revision;
  $("review").disabled = true;
  try {
    const result = await api(`/api/review?level=${$("level").value}`, circuit);
    showReport(result);
    reviewed = true;
    notify("");
    if (sent !== revision) changed();
  } catch (error) {
    $("report").classList.add("old");
    notify(`No se pudo revisar: ${error.message}`);
  } finally {
    $("review").disabled = false;
  }
}

$("review").onclick = review;
$("level").onchange = () => { if (reviewed) review(); };
$("open").onclick = () => $("file").click();
$("file").onchange = async () => {
  const [file] = $("file").files;
  $("file").value = "";
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    await api("/api/review", data);
    load(data);
  } catch (error) {
    notify(`No se pudo abrir el archivo: ${error.message}`);
  }
};
$("save").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(circuit, null, 2)], { type: "application/json" }));
  el("a", { href: url, download: "circuito.json" }).click();
  URL.revokeObjectURL(url);
};
$("add").onsubmit = (event) => {
  event.preventDefault();
  const kind = $("add-kind").value;
  let number = 1;
  while (circuit.components.some((item) => item.id === `${PREFIX[kind]}${number}`)) number += 1;
  const pins = {
    supply: [{ id: "POS", role: "source", voltage_v: 5 }, { id: "GND", role: "ground" }],
    resistor: [{ id: "1", role: "passive" }, { id: "2", role: "passive" }],
    led: [{ id: "A", role: "anode" }, { id: "K", role: "cathode" }],
    microcontroller: [{ id: "GND", role: "ground" }],
    other: [{ id: "1", role: "unknown" }],
  };
  circuit.components.push({ id: `${PREFIX[kind]}${number}`, kind, pins: pins[kind] });
  changed();
  render();
};

const [parts, examples] = await Promise.all([api("/api/catalog"), api("/api/examples")]);
catalog = parts;
$("example").append(...examples.map((example, index) => el("option", { value: index, textContent: example.name })));
$("example").onchange = () => load(examples[$("example").value].circuit);
load(examples[0].circuit);
