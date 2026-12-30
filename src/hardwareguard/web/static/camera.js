import { api, currentCircuit, el, load, missingVoltages, notify } from "./app.js";

const $ = (id) => document.getElementById(id);
const STATUS = {
  watching: "Sin cambios desde la última revisión.",
  moving: "Hay movimiento. Se espera a que la imagen quede quieta.",
  blurry: "La imagen está borrosa. Se espera a que enfoque.",
  pending: "Hay un cambio sin revisar. Pide una revisión cuando quieras.",
  awaiting_confirmation: "Falta que confirmes la propuesta anterior.",
  consent_required: "Falta autorizar el encuadre antes de enviar una imagen.",
  budget_blocked: "No cabe en tu tope de gasto. No se envió nada.",
  sanitization_failed: "No se pudo limpiar la imagen. No se envió nada.",
  audit_failed: "No se pudo anotar el envío. No se envió nada.",
  provider_failed: "Falló el proveedor. Se contó el costo máximo y no se reintentará solo.",
  reviewed: "Imagen revisada. Confirma cada cambio propuesto.",
};
const REVIEW_LABEL = { manual: "Revisar en la próxima imagen quieta", staged: "Terminé una etapa: revisar", continuous: "Revisar aunque no haya cambios" };

// El nivel de ayuda propone un modo; si la persona elige otro, se respeta.
const SUGGESTED_MODE = { beginner: "continuous", intermediate: "staged", expert: "manual" };

let modeChosen = false;
let state = null;
let size = { width: 1280, height: 720 };
let roi = null;
let masks = [];
let preview = null;
let drag = null;

function message(text, isError = false) {
  $("camera-message").textContent = text;
  $("camera-message").classList.toggle("fault", isError);
}

function settings() {
  const unit = $("unit").value;
  const factor = unit === "micro_usd" ? 1_000_000 : 1;
  const amount = (id) => Math.round(Number($(id).value || 0) * factor);
  return { mode: $("mode").value, unit, session_limit: amount("session-limit"), month_limit: amount("month-limit") };
}

function money(cost, unit) {
  return unit === "micro_usd"
    ? `${(cost.micro_usd / 1_000_000).toLocaleString("es", { minimumFractionDigits: 4 })} USD`
    : `${cost.tokens.toLocaleString("es")} tokens`;
}

function drawBoxes() {
  const area = (box, className) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    for (const key of ["x", "y", "width", "height"]) svg.setAttribute(key, box[key]);
    svg.setAttribute("class", className);
    return svg;
  };
  const boxes = [...(roi ? [area(roi, "roi")] : []), ...masks.map((mask) => area(mask, "mask"))];
  if (drag?.box) boxes.push(area(drag.box, $("tool").value === "roi" ? "roi" : "mask"));
  $("boxes").setAttribute("viewBox", `0 0 ${size.width} ${size.height}`);
  $("boxes").replaceChildren(...boxes);
}

function dropPreview() {
  preview = null;
  $("preview").hidden = true;
}

function show(next) {
  const moved = state?.frame !== next.frame;
  state = next;
  $("session").hidden = false;
  if (moved) {
    dropPreview();
    $("frame").src = `/api/session/frame?n=${state.frame}-${Date.now()}`;
    $("frame").alt = `Imagen simulada: ${state.description}`;
  }
  const { unit } = settings();
  const facts = [
    ["Imagen", `${state.frame} de ${state.total_frames}: ${state.description}`],
    ["Última revisión", state.last_review ? new Date(state.last_review).toLocaleTimeString("es") : "Ninguna"],
    ["Encuadre", state.authorized ? "Autorizado" : "Sin autorizar"],
    ["Gasto de la sesión", money(state.spent.session, unit)],
    ["Gasto del mes", money(state.spent.month, unit)],
  ];
  $("facts").replaceChildren(...facts.flatMap(([key, value]) => [el("dt", { textContent: key }), el("dd", { textContent: value })]));
  $("changed").hidden = !(state.last_review && state.changed_since_review);
  $("request").textContent = REVIEW_LABEL[$("mode").value];
  $("consent").hidden = state.authorized;
  $("next").disabled = $("request").disabled = state.pending;
  message(STATUS[state.status]);
}

async function run(button, action) {
  button.disabled = true;
  try {
    await action();
  } catch (error) {
    message(error.message, true);
  } finally {
    button.disabled = Boolean(state?.pending) && ["next", "request"].includes(button.id);
  }
}

async function showChanges() {
  const { changes, uncertain } = await api("/api/session/changes", { circuit: currentCircuit() });
  const rows = changes.map((change, index) => {
    const option = (value, text) => el("label", {}, el("input", { type: "radio", name: `change-${index}`, value, required: true }), text);
    const confidence = change.confidence === null ? "" : ` Confianza declarada: ${Math.round(change.confidence * 100)} %.`;
    const row = el("fieldset", {}, el("legend", { textContent: `${change.description}.${confidence}` }), option("accept", "Es correcto"), option("reject", "No es así"));
    row.dataset.change = change.id;
    return row;
  });
  $("change-list").replaceChildren(...(rows.length ? rows : [el("p", { textContent: "La propuesta coincide con tu circuito." })]));
  $("uncertain").textContent = uncertain.length ? `Dudas del modelo: ${uncertain.join(" ")}` : "";
  $("changes").hidden = false;
}

async function step(requestReview) {
  const missing = missingVoltages();
  if (missing.length) throw new Error(`Escribe primero la tensión de ${missing.join(", ")} en el circuito.`);
  show(await api("/api/session/step", { circuit: currentCircuit(), request_review: requestReview }));
  if (state.pending) await showChanges();
}

$("start").onclick = () => run($("start"), async () => {
  const next = await api("/api/session/start", settings());
  state = null;
  roi = null;
  masks = [];
  drawBoxes();
  $("changes").hidden = true;
  load({ schema_version: 1, components: [], nets: [] });
  show(next);
  $("start").textContent = "Reiniciar simulación";
});
$("next").onclick = () => run($("next"), () => step(false));
$("request").onclick = () => run($("request"), () => step(true));
$("settings").onsubmit = (event) => event.preventDefault();
$("settings").onchange = async () => {
  const usd = $("unit").value === "micro_usd";
  for (const id of ["session-limit", "month-limit"]) $(id).step = usd ? "0.001" : "1";
  if (!state || !$("settings").reportValidity()) return;
  try {
    const { status } = state;
    show({ ...await api("/api/session/settings", settings()), status });
    message("Ajustes guardados.");
  } catch (error) {
    message(error.message, true);
  }
};
$("unit").addEventListener("change", () => { $("session-limit").value = $("month-limit").value = 0; });

$("make-preview").onclick = () => run($("make-preview"), async () => {
  dropPreview();
  preview = await api("/api/session/preview", { roi: roi ?? { x: 0, y: 0, ...size }, masks });
  $("preview-image").src = preview.image;
  $("preview-text").textContent = `Textos tapados automáticamente: ${preview.masked_words}. Tamaño: ${Math.round(preview.bytes / 1024)} KB. Revisa que no quede nada privado: la detección puede fallar y no reconoce caras.`;
  $("preview").hidden = false;
});
$("authorize").onclick = () => run($("authorize"), async () => {
  show(await api("/api/session/authorize", { sha256: preview.sha256 }));
  dropPreview();
  message("Encuadre autorizado. Pasa a la siguiente imagen para continuar.");
});
$("clear").onclick = () => { roi = null; masks = []; dropPreview(); drawBoxes(); };

$("changes").onsubmit = (event) => {
  event.preventDefault();
  run($("confirm"), async () => {
    const accepted = [];
    const rejected = [];
    for (const row of $("change-list").querySelectorAll("fieldset")) {
      (row.querySelector("input:checked").value === "accept" ? accepted : rejected).push(row.dataset.change);
    }
    const result = await api("/api/session/confirm", { circuit: currentCircuit(), accepted, rejected });
    $("changes").hidden = true;
    load(result.circuit);
    show(result.state);
    const missing = missingVoltages();
    message(missing.length ? `Circuito actualizado. Escribe la tensión de ${missing.join(", ")}: la cámara no puede verla.` : "Circuito actualizado. Ya puedes revisarlo.");
    notify("");
  });
};

$("frame").onload = () => {
  size = { width: $("frame").naturalWidth, height: $("frame").naturalHeight };
  drawBoxes();
};
function point(event) {
  const bounds = $("boxes").getBoundingClientRect();
  const clamp = (value, max) => Math.round(Math.min(Math.max(value, 0), 1) * max);
  return { x: clamp((event.clientX - bounds.left) / bounds.width, size.width), y: clamp((event.clientY - bounds.top) / bounds.height, size.height) };
}
$("boxes").onpointerdown = (event) => {
  if (state?.authorized) return;
  $("boxes").setPointerCapture(event.pointerId);
  drag = { start: point(event), box: null };
};
$("boxes").onpointermove = (event) => {
  if (!drag) return;
  const end = point(event);
  const { start } = drag;
  drag.box = { x: Math.min(start.x, end.x), y: Math.min(start.y, end.y), width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y) };
  drawBoxes();
};
$("boxes").onpointercancel = () => { drag = null; drawBoxes(); };
$("boxes").onpointerup = () => {
  const box = drag?.box;
  drag = null;
  if (box && box.width > 5 && box.height > 5) {
    if ($("tool").value === "roi") roi = box;
    else masks.push(box);
    dropPreview();
  }
  drawBoxes();
};

function suggestMode() {
  if (!modeChosen && !state) $("mode").value = SUGGESTED_MODE[$("level").value];
}
$("mode").addEventListener("change", () => { modeChosen = true; });
$("level").addEventListener("change", suggestMode);
suggestMode();
