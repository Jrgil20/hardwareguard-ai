// Las reglas son locales y gratuitas: el resultado se actualiza con cada cambio.
import { circuit, refOf, sourcesWithoutVoltage } from "./circuit.js";
import { $, api, el, field, volts } from "./dom.js";
import { numberInput } from "./editor.js";
import { drawSchematic } from "./schematic.js";

const OUTCOMES = { fault: "Falla", inconclusive: "No concluyente" };
const SEVERITIES = { critical: "crítica", high: "alta" };
const RATINGS = { absolute_maximum: "máximo absoluto", operating: "límite de operación" };
let request = 0;
let onSelect = () => {};

export function setSelect(handler) {
  onSelect = handler;
}

const paragraph = (className, textContent) => el("p", { className, textContent });
const items = (texts) => texts.map((text) => el("li", { textContent: text }));
const strong = (title, text) => el("p", {}, el("b", { textContent: `${title} ` }), text);

function verdict(kind, title, text) {
  return el("div", { className: `verdict ${kind}` }, paragraph("verdict-title", title), paragraph("", text));
}

function summary(report) {
  if (report.verdict === "fault") {
    const faults = report.findings.filter((finding) => finding.outcome === "fault").length;
    if (!faults) return verdict("fault", "Falla", "El hallazgo está oculto en el nivel experto. Cambia la ayuda para verlo.");
    if (faults === 1) return verdict("fault", "Hay una falla", "Corrígela antes de conectar la alimentación.");
    return verdict("fault", `Hay ${faults} fallas`, "Corrígelas antes de conectar la alimentación.");
  }
  if (report.verdict === "inconclusive") return verdict("inconclusive", "No concluyente", "Falta información para dar un resultado.");
  return verdict("no_faults_detected", "Sin fallas detectadas", `Se aplicaron ${report.rules_applied.length} reglas. No garantiza que el circuito sea seguro.`);
}

// «tensión máxima de A, B» en vez de repetir la frase por cada pin.
function missingText(missing) {
  const groups = new Map();
  for (const item of missing) {
    const cut = item.lastIndexOf(" ");
    const what = item.slice(0, cut);
    groups.set(what, [...(groups.get(what) ?? []), item.slice(cut + 1)]);
  }
  return [...groups].map(([what, pins]) => `${what} ${pins.join(", ")}`).join("; ");
}

function findingBlock(finding, guidance, showTag) {
  const rows = [["Pines", finding.pins.join(", ")], ["Redes", finding.nets.join(", ")], ["Regla", finding.rule_id], ["Gravedad", SEVERITIES[finding.severity]]];
  const values = finding.values.map((v) => el("li", {}, el("code", { textContent: v.pin }), v.quantity === "max_voltage_v" ? " admite hasta " : " está a ", el("b", { textContent: volts(v.volts) })));
  return el("article", { className: "finding" },
    showTag ? el("span", { className: `tag ${finding.outcome}`, textContent: OUTCOMES[finding.outcome] }) : null,
    el("h3", { textContent: finding.message }),
    values.length ? el("ul", { className: "values" }, values) : null,
    finding.missing.length ? strong("Falta:", missingText(finding.missing)) : null,
    guidance ? strong("Qué hacer.", guidance.how_to_fix) : null,
    guidance ? strong("Por qué importa.", guidance.why) : null,
    el("details", {}, el("summary", { textContent: "Detalles" }), el("dl", {}, rows.map(([key, value]) => [el("dt", { textContent: key }), el("dd", { textContent: value })]).flat())));
}

function more(title, children) {
  return children.length ? el("details", {}, el("summary", { textContent: `${title} (${children.length})` }), el("ul", {}, children)) : null;
}

function showReport({ report, guidance, hidden_findings: hidden }) {
  const help = new Map(guidance.map((entry) => [entry.rule_id, entry]));
  const mixed = new Set(report.findings.map((finding) => finding.outcome)).size > 1;
  const findings = report.findings.map((finding) => {
    const entry = help.get(finding.rule_id);
    help.delete(finding.rule_id);
    return findingBlock(finding, entry, mixed);
  });
  const citations = report.citations.map((c) => el("li", {}, `${c.pin}: ${c.calculation} (${RATINGS[c.rating]}). `,
    el("a", { href: `${c.url}#page=${c.page}`, target: "_blank", rel: "noreferrer", textContent: `${c.document}, ${c.revision}, pág. ${c.page}` })));
  $("report").replaceChildren(
    summary(report),
    ...findings,
    ...(hidden ? [paragraph("muted", `Hallazgos no críticos ocultos en el nivel experto: ${hidden}.`)] : []),
    el("div", { className: "more" },
      more("Datasheets consultados", citations),
      more("Avisos", items([...report.warnings, ...report.notices])),
      more("Qué no comprueba", items(report.limitations))),
  );
}

function draw(findings) {
  if (circuit().components.length) {
    const box = $("schematic");
    box.replaceChildren(drawSchematic(findings, onSelect));
    // En pantallas pequeñas el esquema se desplaza: se empieza por el problema.
    const problem = box.querySelector(".body.fault, .body.inconclusive");
    if (problem && box.scrollWidth > box.clientWidth) {
      box.scrollLeft += problem.getBoundingClientRect().left - box.getBoundingClientRect().left - 16;
    }
    return;
  }
  const camera = document.body.dataset.view === "camera";
  $("schematic").replaceChildren(paragraph("empty", camera ? "El esquema aparecerá cuando confirmes lo que ve la cámara." : "Añade un componente o elige un ejemplo para empezar."));
}

export async function review() {
  request += 1;
  const current = request;
  document.body.classList.toggle("no-circuit", !circuit().components.length);
  if (!circuit().components.length) {
    draw([]);
    $("report").replaceChildren(paragraph("empty", "Todavía no hay un circuito que revisar."));
    return;
  }
  const missing = sourcesWithoutVoltage();
  if (missing.length) {
    draw([]);
    const inputs = missing.map(({ component, pin }) => {
      const ref = refOf(component, pin);
      return field(`Tensión de ${ref} (V)`, numberInput(pin, "voltage_v", `missing:${ref}`));
    });
    $("report").replaceChildren(verdict("inconclusive", "Falta la tensión", `${document.body.dataset.view === "camera" ? "Una cámara no puede medirla. " : ""}Escríbela para ver el resultado.`), el("div", { className: "missing" }, inputs));
    return;
  }
  try {
    const result = await api(`/api/review?level=${$("level").value}`, circuit());
    if (current !== request) return;
    draw(result.report.findings);
    showReport(result);
  } catch (error) {
    if (current !== request) return;
    draw([]);
    $("report").replaceChildren(verdict("inconclusive", "No se pudo revisar", error.message));
  }
}

export function markOutdated(message) {
  $("outdated").textContent = message;
  $("outdated").hidden = !message;
  $("report").classList.toggle("old", Boolean(message));
}
