// Sesión de cámara: una sola acción principal en cada momento.
import { circuit, clear, load, onChange, sourcesWithoutVoltage } from "./circuit.js";
import { $, api, el, svg } from "./dom.js";
import { markOutdated } from "./report.js";

const SUGGESTED_MODE = { beginner: "continuous", intermediate: "staged", expert: "manual" };
const PLAY_MS = 1300;
const LOW_CONFIDENCE = 0.85;
const STATUS = {
  watching: ["Sin cambios", "El montaje sigue igual que en la última revisión."],
  moving: ["Hay movimiento", "Se espera a que la imagen quede quieta. No se envía nada."],
  blurry: ["Imagen borrosa", "Se espera a que la cámara enfoque. No se envía nada."],
  pending: ["Hay un cambio sin revisar", "Cuando termines esa parte, pide una revisión."],
  budget_blocked: ["No alcanza el límite de gasto", "No se envió nada. Sube el límite para continuar."],
  sanitization_failed: ["No se pudo limpiar la imagen", "No se envió nada. Comprueba que Tesseract esté instalado."],
  audit_failed: ["No se pudo anotar el envío", "No se envió nada."],
  provider_failed: ["Falló el proveedor", "Se contó el costo máximo y no se reintentará solo."],
};
const KEEPS_PLAYING = ["watching", "moving", "blurry"];

let state = null;
let estimate = null;
let size = { width: 1280, height: 720 };
let roi = null;
let masks = [];
let tool = "roi";
let preview = null;
let drag = null;
let playing = false;
let busy = false;
let changes = null;
let answers = {};
let modeChosen = false;
let savedLimits = null;

const visible = () => document.body.dataset.view === "camera";
const unit = () => $("unit").value;
const modeInput = (value) => document.querySelector(`input[name=mode][value=${value}]`);
const mode = () => document.querySelector("input[name=mode]:checked").value;
const button = (textContent, onclick, className = "") => el("button", { type: "button", textContent, onclick, className });

function settings() {
  const factor = unit() === "micro_usd" ? 1_000_000 : 1;
  const amount = (id) => Math.round(Number($(id).value || 0) * factor);
  return { mode: mode(), unit: unit(), session_limit: amount("session-limit"), month_limit: amount("month-limit") };
}

function money(amount) {
  return unit() === "micro_usd"
    ? `${(amount / 1_000_000).toLocaleString("es", { minimumFractionDigits: 3, maximumFractionDigits: 4 })} USD`
    : `${amount.toLocaleString("es")} tokens`;
}

function showLimitText() {
  const { session_limit: session, month_limit: month } = settings();
  const cost = estimate[unit()];
  const reviews = Math.floor(Math.min(session, month) / cost);
  const reach = reviews === 1 ? "Alcanza para una revisión." : `Alcanza para ${reviews.toLocaleString("es")} revisiones.`;
  $("limit-text").textContent = `${reviews ? reach : "No alcanza: no se enviará nada."} Cada una reserva hasta ${money(cost)} simulados.`;
}

function fail(message = "") {
  $("now-error").textContent = message;
  $("now-error").hidden = !message;
}

async function run(action) {
  if (busy) return;
  busy = true;
  document.body.classList.add("busy");
  let problem = "";
  try {
    await action();
  } catch (error) {
    playing = false;
    problem = error.message;
  } finally {
    busy = false;
    document.body.classList.remove("busy");
  }
  render();
  fail(problem);
}

async function play() {
  playing = !playing;
  render();
  // Cada imagen se pide al terminar la anterior: nunca se acumulan.
  while (playing) {
    await run(() => step(false));
    if (!visible() || !state || !KEEPS_PLAYING.includes(state.status) || !state.authorized || state.frame >= state.total_frames) playing = false;
    if (playing) await new Promise((resolve) => { setTimeout(resolve, PLAY_MS); });
  }
  render();
}

async function step(requestReview) {
  if (sourcesWithoutVoltage().length) throw new Error("Escribe primero la tensión que falta en el resultado.");
  state = await api("/api/session/step", { circuit: circuit(), request_review: requestReview });
  if (state.pending) await loadChanges();
}

async function loadChanges() {
  changes = await api("/api/session/changes", { circuit: circuit() });
}

async function start() {
  if (!$("settings").reportValidity()) return;
  await run(async () => {
    state = await api("/api/session/start", settings());
    preview = changes = roi = null;
    masks = [];
    answers = {};
    tool = "roi";
    clear();
  });
}

async function saveLimits() {
  if (!$("settings").reportValidity()) return;
  await run(async () => {
    state = await api("/api/session/settings", settings());
    savedLimits = null;
  });
}

function editLimits() {
  playing = false;
  savedLimits = { mode: mode(), unit: unit(), session: $("session-limit").value, month: $("month-limit").value };
  render();
}

function cancelLimits() {
  modeInput(savedLimits.mode).checked = true;
  $("unit").value = savedLimits.unit;
  $("session-limit").value = savedLimits.session;
  $("month-limit").value = savedLimits.month;
  savedLimits = null;
  render();
}

const makePreview = () => run(async () => {
  preview = await api("/api/session/preview", { roi: roi ?? { x: 0, y: 0, ...size }, masks });
});

const authorize = () => run(async () => {
  state = await api("/api/session/authorize", { sha256: preview.sha256 });
  preview = null;
});

const confirmChanges = () => run(async () => {
  const chosen = (value) => changes.changes.filter((change) => answers[change.id] === value).map((change) => change.id);
  const result = await api("/api/session/confirm", { circuit: circuit(), accepted: chosen("yes"), rejected: chosen("no") });
  state = result.state;
  changes = null;
  answers = {};
  load(result.circuit);
});

function setupStep() {
  return {
    title: "Sigue un montaje con la cámara",
    text: "Es una simulación con imágenes preparadas, sin conexión ni gasto real.",
    settings: true,
    actions: [button("Empezar", start, "primary")],
  };
}

function limitsStep() {
  return { title: "Revisiones y gasto", text: "", settings: true, actions: [button("Guardar", saveLimits, "primary"), button("Cancelar", cancelLimits)] };
}

function previewStep() {
  const hidden = preview.masked_words === 1 ? "Se tapó 1 texto." : `Se taparon ${preview.masked_words} textos.`;
  return {
    title: "Esto es lo que se enviaría",
    text: `${hidden} Revisa que no quede nada privado: puede escaparse alguno y no se reconocen caras.`,
    actions: [button("Autorizar este encuadre", authorize, "primary"), button("Cambiar", () => { preview = null; render(); })],
  };
}

function consentStep() {
  const choice = (value, text) => {
    const node = button(text, () => { tool = value; render(); });
    node.dataset.key = `tool:${value}`;
    node.setAttribute("aria-pressed", tool === value);
    return node;
  };
  const covered = masks.length === 1 ? ", 1 parte tapada" : masks.length ? `, ${masks.length} partes tapadas` : "";
  return {
    title: "Elige qué se puede enviar",
    text: "Arrastra sobre la imagen para marcarla. Lo más seguro es dejar solo el tablero.",
    body: [
      el("div", { className: "segments", role: "group", ariaLabel: "Qué dibujar" }, choice("roi", "Zona que se envía"), choice("mask", "Parte que se tapa")),
      el("p", { className: "muted" }, `Ahora: ${roi ? "zona elegida" : "imagen completa"}${covered}. `, roi || masks.length ? button("Borrar marcas", () => { roi = null; masks = []; render(); }, "link") : null),
    ],
    actions: [button("Ver lo que se enviaría", makePreview, "primary")],
  };
}

function changeRow(change, index) {
  const option = (value, text) => {
    const input = el("input", { type: "radio", name: `change-${index}`, checked: answers[change.id] === value });
    input.dataset.key = `${change.id}:${value}`;
    input.onchange = () => { answers[change.id] = value; render(); };
    return el("label", {}, input, el("span", { textContent: text }));
  };
  const doubtful = change.confidence !== null && change.confidence < LOW_CONFIDENCE;
  return el("fieldset", { className: "change" },
    el("legend", {}, change.description, doubtful ? el("small", { textContent: `El modelo duda: ${Math.round(change.confidence * 100)} % de confianza` }) : null),
    el("div", { className: "answer" }, option("yes", "Sí"), option("no", "No")));
}

function changesStep() {
  const { changes: list, uncertain } = changes;
  const left = list.filter((change) => !answers[change.id]).length;
  const apply = button(left ? `Por responder: ${left}` : "Actualizar circuito", confirmChanges, "primary");
  apply.disabled = left > 0;
  return {
    title: list.length ? "¿Es esto lo que ves?" : "La imagen coincide con tu circuito",
    text: list.length ? "Compara cada punto con tu montaje. Solo se aplica lo que confirmes." : "No hay cambios que confirmar.",
    body: [...list.map(changeRow), uncertain.length ? el("p", { className: "muted", textContent: uncertain.join(" ") }) : null],
    actions: [apply],
  };
}

function watchStep() {
  const { status } = state;
  const ended = state.frame >= state.total_frames && status === "watching";
  let [title, text] = STATUS[status] ?? ["Listo para continuar", "Reproduce la simulación para seguir el montaje."];
  if (ended) [title, text] = ["Fin de la simulación", "Puedes reiniciarla y probar otro modo o límite."];
  else if (!state.last_review && status === "moving") text = "Reproduce la simulación para seguir el montaje.";
  const blocked = status === "budget_blocked";
  const now = button("Revisar ahora", () => run(() => step(true)), status === "pending" ? "primary" : "");
  now.disabled = playing;
  const limits = button("Cambiar límite", editLimits, blocked ? "primary" : "quiet");
  const limit = settings().session_limit;
  const spent = state.spent.session[unit()];
  const meter = el("div", { className: "meter" },
    el("span", { textContent: `Gasto simulado: ${money(spent)} de ${money(limit)}` }),
    el("progress", { max: Math.max(limit, 1), value: spent, ariaLabel: "Gasto de la sesión" }));
  return { title: !state.last_review && status === "moving" ? "Encuadre autorizado" : title, text, body: [meter], actions: blocked ? [limits, now] : [now, limits] };
}

function currentStep() {
  if (!state) return setupStep();
  if (savedLimits) return limitsStep();
  if (state.pending && changes) return changesStep();
  if (state.authorized) return watchStep();
  return preview ? previewStep() : consentStep();
}

function renderStep() {
  const focused = document.activeElement?.dataset?.key;
  const inside = $("now").contains(document.activeElement);
  const before = $("now-title").textContent;
  const now = currentStep();
  $("now-title").textContent = now.title;
  $("now-text").textContent = now.text;
  $("now-body").replaceChildren(...(now.body ?? []).filter(Boolean));
  $("settings").hidden = !now.settings;
  if (now.settings) showLimitText();
  $("now-actions").replaceChildren(...now.actions);
  fail();
  // Al cambiar de paso, el foco va al título y no se pierde.
  if (focused) $("now-body").querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
  else if (inside && before !== now.title) $("now-title").focus();
}

function renderViewer() {
  $("viewer").hidden = $("transport").hidden = !state;
  $("intro").hidden = Boolean(state);
  if (!state) return;
  const source = preview?.image ?? `/api/session/frame?n=${state.frame}`;
  if ($("frame").getAttribute("src") !== source) $("frame").src = source;
  $("frame").alt = preview ? "Imagen limpia que se enviaría" : `Imagen simulada: ${state.description}`;
  const drawing = !state.authorized && !preview && !state.pending;
  $("viewer").classList.toggle("drawing", drawing);
  $("viewer-tag").textContent = preview ? "Imagen limpia" : drawing ? "Original, solo en tu equipo" : state.description;
  drawBoxes();

  const ended = state.frame >= state.total_frames;
  const locked = !state.authorized || state.pending || savedLimits !== null || ended;
  const waiting = ["pending", "budget_blocked"].includes(state.status) || sourcesWithoutVoltage().length > 0;
  $("play").textContent = playing ? "Pausar" : "Reproducir";
  $("play").className = locked || waiting ? "" : "primary";
  $("play").disabled = locked && !playing;
  $("next").disabled = locked || playing;
  $("frame-text").textContent = `Imagen ${state.frame} de ${state.total_frames}`;
  $("strip").replaceChildren(...Array.from({ length: state.total_frames }, (_, index) => el("li", { className: index + 1 === state.frame ? "here" : index + 1 < state.frame ? "past" : "" })));
}

function render() {
  if (!visible() || !estimate) return;
  renderStep();
  renderViewer();
  if (!state || !circuit().components.length) markOutdated("");
  else if (state.pending && changes?.changes.length) markOutdated("Hay cambios por confirmar. Este resultado es del circuito anterior.");
  else if (state.last_review && state.changed_since_review) markOutdated("El montaje cambió desde la última revisión. Este resultado puede no servir.");
  else markOutdated("");
}

function drawBoxes() {
  const { width, height } = size;
  const nodes = [];
  if ($("viewer").classList.contains("drawing")) {
    const zone = drag?.box && tool === "roi" ? drag.box : roi;
    const covers = drag?.box && tool === "mask" ? [...masks, drag.box] : masks;
    if (zone) {
      nodes.push(svg("path", { d: `M0 0H${width}V${height}H0ZM${zone.x} ${zone.y}h${zone.width}v${zone.height}h${-zone.width}Z`, class: "outside" }), svg("rect", { ...zone, class: "roi" }));
    }
    nodes.push(...covers.map((mask) => svg("rect", { ...mask, class: "mask" })));
  }
  $("boxes").setAttribute("viewBox", `0 0 ${width} ${height}`);
  $("boxes").replaceChildren(...nodes);
}

export async function openCamera() {
  try {
    estimate ??= await api("/api/session/estimate");
    render();
  } catch (error) {
    $("now-title").textContent = "La cámara no está disponible";
    $("now-text").textContent = "Instala todos los extras con «uv sync --all-extras» y vuelve a abrir el programa.";
    fail(error.message);
  }
}

export function leaveCamera() {
  playing = false;
}

function point(event) {
  const bounds = $("boxes").getBoundingClientRect();
  const clamp = (value, max) => Math.round(Math.min(Math.max(value, 0), 1) * max);
  return { x: clamp((event.clientX - bounds.left) / bounds.width, size.width), y: clamp((event.clientY - bounds.top) / bounds.height, size.height) };
}

$("boxes").onpointerdown = (event) => {
  if (!$("viewer").classList.contains("drawing") || busy) return;
  $("boxes").setPointerCapture(event.pointerId);
  drag = { from: point(event), box: null };
};
$("boxes").onpointermove = (event) => {
  if (!drag) return;
  const { from } = drag;
  const to = point(event);
  drag.box = { x: Math.min(from.x, to.x), y: Math.min(from.y, to.y), width: Math.abs(from.x - to.x), height: Math.abs(from.y - to.y) };
  drawBoxes();
};
$("boxes").onpointercancel = () => { drag = null; drawBoxes(); };
$("boxes").onpointerup = () => {
  const box = drag?.box;
  drag = null;
  if (box && box.width > 5 && box.height > 5) {
    if (tool === "roi") roi = box;
    else masks.push(box);
  }
  render();
};
$("frame").onload = () => {
  if (!preview) size = { width: $("frame").naturalWidth, height: $("frame").naturalHeight };
  drawBoxes();
};

$("play").onclick = play;
$("next").onclick = () => run(() => step(false));
$("restart").onclick = () => {
  if (busy) return;
  playing = false;
  state = preview = changes = savedLimits = null;
  clear();
  render();
};
$("settings").onsubmit = (event) => event.preventDefault();
$("settings").oninput = (event) => {
  if (event.target.name === "mode") modeChosen = true;
  if (event.target.id === "unit") {
    // Los topes no se convierten: 5000 tokens no son 5000 dólares.
    $("session-limit").value = $("month-limit").value = 0;
    for (const id of ["session-limit", "month-limit"]) $(id).step = unit() === "micro_usd" ? "0.001" : "1";
  }
  showLimitText();
};
for (const preset of document.querySelectorAll("[data-reviews]")) {
  preset.onclick = () => {
    const amount = Number(preset.dataset.reviews) * estimate[unit()];
    $("session-limit").value = $("month-limit").value = unit() === "micro_usd" ? amount / 1_000_000 : amount;
    showLimitText();
  };
}
$("level").addEventListener("change", () => {
  if (!modeChosen && !state) modeInput(SUGGESTED_MODE[$("level").value]).checked = true;
});
onChange(() => {
  if (!visible() || !state || busy) return;
  // Corregir el circuito a mano cambia las diferencias con la propuesta.
  if (state.pending) run(loadChanges);
  else render();
});
