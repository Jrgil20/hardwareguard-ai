// Sesión de cámara: una sola acción principal en cada momento.
import { circuit, clear, load, onChange, sourcesWithoutVoltage } from "./circuit.js";
import { frameUrl } from "./api.js";
import { $, api, el, svg } from "./dom.js";
import { markOutdated } from "./report.js";

const SUGGESTED_MODE = { beginner: "continuous", intermediate: "staged", expert: "manual" };
const MAX_PHOTO = 20_000_000;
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
const FOLLOW = {
  simulated: "Reproduce la simulación para seguir el montaje.",
  camera: "Pulsa «Observar» para seguir el montaje.",
  photo: "Se enviará la imagen limpia que autorizaste.",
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
let started = 0;

const visible = () => document.body.dataset.view === "camera";
const unit = () => $("unit").value;
const modeInput = (value) => document.querySelector(`input[name=mode][value=${value}]`);
const mode = () => document.querySelector("input[name=mode]:checked").value;
const source = () => state?.source ?? document.querySelector("input[name=source]:checked").value;
const simulated = () => source() === "simulated";
const costs = () => (simulated() ? estimate.simulated : estimate.real);
// El límite del mes incluye lo ya gastado; el de la sesión, solo lo de esta.
const spent = (period) => (state ? state.spent[period] : period === "month" ? estimate.spent[simulated() ? "simulated" : "real"] : null)?.[unit()] ?? 0;
const needsSetup = () => !state && !simulated() && Boolean(estimate.problem);
const ended = () => state.source === "simulated" && state.frame >= state.total_frames;
const button = (textContent, onclick, className = "") => el("button", { type: "button", textContent, onclick, className });

function settings() {
  const factor = unit() === "micro_usd" ? 1_000_000 : 1;
  const amount = (id) => Math.round(Number($(id).value || 0) * factor);
  // Con una foto solo se envía cuando la persona lo pide.
  return { mode: source() === "photo" ? "manual" : mode(), unit: unit(), session_limit: amount("session-limit"), month_limit: amount("month-limit") };
}

function money(amount) {
  return unit() === "micro_usd"
    ? `${(amount / 1_000_000).toLocaleString("es", { minimumFractionDigits: 3, maximumFractionDigits: 4 })} USD`
    : `${amount.toLocaleString("es")} tokens`;
}

function showLimitText() {
  const dollars = $("unit").querySelector("[value=micro_usd]");
  dollars.disabled = costs() !== null && costs().micro_usd === null;
  if (dollars.disabled && unit() === "micro_usd") {
    $("unit").value = "tokens";
    clearLimits();
  }
  const { session_limit: session, month_limit: month } = settings();
  const cost = costs()?.[unit()];
  if (cost === undefined) return;
  if (!cost) {
    $("limit-text").textContent = "Este modelo no tiene costo en dólares. Puedes limitarlo en tokens.";
    return;
  }
  const reviews = Math.max(0, Math.floor(Math.min(session - spent("session"), month - spent("month")) / cost));
  const reach = reviews === 1 ? "Alcanza para una revisión." : `Alcanza para ${reviews.toLocaleString("es")} revisiones.`;
  $("limit-text").textContent = `${reviews ? reach : "No alcanza: no se enviará nada."} Cada una reserva hasta ${money(cost)}${simulated() ? " simulados" : ""}.`;
}

const sentence = (text) => `${text[0].toUpperCase()}${text.slice(1)}.`;

function clearLimits() {
  // Los topes no se convierten: 5000 tokens no son 5000 dólares.
  $("session-limit").value = $("month-limit").value = 0;
  setLimitStep();
}

function setLimitStep() {
  for (const id of ["session-limit", "month-limit"]) $(id).step = unit() === "micro_usd" ? "any" : "1";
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
    if (!visible() || !state || !KEEPS_PLAYING.includes(state.status) || !state.authorized || ended()) playing = false;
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

function cameraOption({ index, name, width, height, image }, position) {
  return el("label", {},
    el("input", { type: "radio", name: "camera", value: index, checked: position === 0 }),
    el("img", { src: image, alt: "" }),
    el("span", {}, el("b", { textContent: name }), el("small", { textContent: `${width}×${height}` })));
}

const findCameras = () => run(async () => {
  $("find-cameras").disabled = true;
  $("find-result").textContent = "Buscando…";
  try {
    const { cameras } = await api("/api/session/cameras", {});
    $("camera-list").replaceChildren(el("legend", { textContent: "Cámara" }), ...cameras.map(cameraOption));
    $("find-result").textContent = cameras.length ? "Elige la que ve tu montaje." : "No se encontró ninguna. Conéctala, cierra otras apps que la usen y revisa el permiso de cámara del sistema.";
  } catch (error) {
    $("find-result").textContent = "";
    throw error;
  } finally {
    $("find-cameras").disabled = false;
  }
});

function base64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1] ?? "");
    reader.onerror = () => reject(new Error("No se pudo leer la foto."));
    reader.readAsDataURL(file);
  });
}

async function start() {
  if (!$("settings").reportValidity()) return;
  const [file] = $("photo").files;
  if (source() === "photo" && !file) return fail("Elige primero una foto.");
  if (source() === "photo" && file.size > MAX_PHOTO) return fail("La foto supera los 20 MB.");
  await run(async () => {
    const body = { ...settings(), source: source() };
    if (body.source === "camera") {
      body.camera = Number(document.querySelector("input[name=camera]:checked")?.value ?? 0);
      body.address = $("camera-address").value.trim();
      body.rotation = Number($("camera-rotation").value);
    }
    if (body.source === "photo") body.photo = await base64(file);
    state = await api("/api/session/start", body);
    started += 1;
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

const openSettings = () => document.dispatchEvent(new Event("open-settings"));

function setupStep() {
  const title = "Revisa un montaje real o simulado";
  if (needsSetup()) {
    return {
      title,
      text: `Para leer imágenes propias ${estimate.problem}. También puedes pedírselo a tu agente de código, sin otra clave.`,
      settings: true,
      actions: [button("Abrir ajustes", openSettings, "primary")],
    };
  }
  return {
    title,
    text: simulated() ? "La simulación usa imágenes preparadas, sin conexión ni gasto real." : `Las imágenes que autorices irán a ${estimate.destination}. El límite por mes suma tus sesiones anteriores.`,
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
  const lost = state.reconnected ? "La cámara se desconectó y volvió. Comprueba que sea la correcta. " : state.status === "consent_required" ? "Cambió el encuadre, así que hay que autorizarlo otra vez. " : "";
  const covered = masks.length === 1 ? ", 1 parte tapada" : masks.length ? `, ${masks.length} partes tapadas` : "";
  return {
    title: "Elige qué se puede enviar",
    text: `${lost}Arrastra sobre la imagen para marcarla. Lo más seguro es dejar solo el tablero.`,
    body: [
      problems(),
      el("div", { className: "segments", role: "group", ariaLabel: "Qué dibujar" }, choice("roi", "Zona que se envía"), choice("mask", "Parte que se tapa")),
      el("p", { className: "muted" }, `Ahora: ${roi ? "zona elegida" : "imagen completa"}${covered}. `, roi || masks.length ? button("Borrar marcas", () => { roi = null; masks = []; render(); }, "link") : null),
    ],
    actions: [
      button("Ver lo que se enviaría", makePreview, "primary"),
      source() === "camera" ? button("Actualizar imagen", () => run(() => step(false))) : null,
    ].filter(Boolean),
  };
}

const problems = () => (state.problems.length ? el("ul", { className: "problems" }, state.problems.map((text) => el("li", { textContent: text }))) : null);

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
  const photo = source() === "photo";
  let [title, text] = STATUS[status] ?? ["Listo para continuar", FOLLOW[source()]];
  if (photo && KEEPS_PLAYING.includes(status)) [title, text] = state.last_review ? ["Foto revisada", "Corrige el circuito si hace falta o abre otra foto."] : ["Foto lista para enviar", FOLLOW.photo];
  else if (ended() && status === "watching") [title, text] = ["Fin de la simulación", "Puedes reiniciarla y probar otro modo o límite."];
  else if (!state.last_review && status === "moving") text = FOLLOW[source()];
  if (status === "provider_failed" && state.error) text = `${sentence(state.error)} ${text}`;
  const blocked = status === "budget_blocked";
  const now = button(photo ? "Enviar y reconocer" : "Revisar ahora", () => run(() => step(true)), status === "pending" || (photo && !state.last_review && !blocked) ? "primary" : "");
  now.disabled = playing;
  const limits = button("Cambiar límite", editLimits, blocked ? "primary" : "quiet");
  const limit = settings().session_limit;
  const used = spent("session");
  const meter = el("div", { className: "meter" },
    el("span", { textContent: `Gasto${simulated() ? " simulado" : ""}: ${money(used)} de ${money(limit)}` }),
    el("progress", { max: Math.max(limit, 1), value: used, ariaLabel: "Gasto de la sesión" }));
  return { title: !photo && !state.last_review && status === "moving" ? "Encuadre autorizado" : title, text, body: [problems(), meter], actions: blocked ? [limits, now] : [now, limits] };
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
  $("sources").hidden = Boolean(state);
  $("photo-field").hidden = Boolean(state) || source() !== "photo" || needsSetup();
  $("camera-field").hidden = Boolean(state) || source() !== "camera" || needsSetup();
  $("modes").hidden = source() === "photo" || needsSetup();
  $("limits").hidden = needsSetup();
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
  const picture = preview?.image ?? frameUrl(started, state.frame);
  if ($("frame").getAttribute("src") !== picture) $("frame").src = picture;
  $("frame").alt = preview ? "Imagen limpia que se enviaría" : `${simulated() ? "Imagen simulada" : "Imagen"}: ${state.description}`;
  const drawing = !state.authorized && !preview && !state.pending;
  $("viewer").classList.toggle("drawing", drawing);
  $("viewer-tag").textContent = preview ? "Imagen limpia" : drawing ? "Original, solo en tu equipo" : state.description;
  drawBoxes();

  const locked = !state.authorized || state.pending || savedLimits !== null || ended();
  const waiting = ["pending", "budget_blocked"].includes(state.status) || sourcesWithoutVoltage().length > 0;
  $("play").textContent = playing ? "Pausar" : source() === "camera" ? "Observar" : "Reproducir";
  $("play").className = locked || waiting ? "" : "primary";
  $("play").disabled = locked && !playing;
  $("next").disabled = locked || playing;
  $("play").hidden = $("next").hidden = source() === "photo";
  $("strip").hidden = $("frame-text").hidden = !simulated();
  $("restart").textContent = { simulated: "Reiniciar", photo: "Usar otra imagen", camera: "Terminar" }[source()];
  if (!simulated()) return;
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
    estimate = await api("/api/session/estimate");
    render();
  } catch (error) {
    $("now-title").textContent = "La cámara no está disponible";
    $("now-text").textContent = "Comprueba la instalación con «hardwareguard doctor».";
    fail(error.message);
  }
}

export function prefill({ mode: preferred, limits, level }) {
  if (state) return;
  modeChosen = preferred !== null;
  modeInput(preferred ?? SUGGESTED_MODE[level]).checked = true;
  $("unit").value = limits.unit;
  setLimitStep();
  const factor = limits.unit === "micro_usd" ? 1_000_000 : 1;
  $("session-limit").value = limits.session / factor;
  $("month-limit").value = limits.month / factor;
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
  if (!preview) {
    const { naturalWidth: width, naturalHeight: height } = $("frame");
    // Las marcas de otra resolución ya no señalan el mismo sitio.
    if (state && (width !== size.width || height !== size.height)) {
      const marked = roi || masks.length;
      roi = null;
      masks = [];
      if (marked) render();
    }
    size = { width, height };
  }
  if (!preview) $("viewer").style.setProperty("--ratio", size.width / size.height);
  drawBoxes();
};

$("find-cameras").onclick = findCameras;
$("play").onclick = play;
$("next").onclick = () => run(() => step(false));
$("restart").onclick = () => {
  if (busy) return;
  playing = false;
  // Apaga la cámara y vuelve a leer el gasto del mes.
  api("/api/session/stop", {}).catch(() => {}).then(openCamera);
  state = preview = changes = savedLimits = null;
  clear();
  render();
};
$("settings").onsubmit = (event) => event.preventDefault();
$("settings").oninput = (event) => {
  if (event.target.name === "mode") modeChosen = true;
  if (event.target.id === "unit") clearLimits();
  if (event.target.name === "source") render();
  else showLimitText();
};
for (const preset of document.querySelectorAll("[data-reviews]")) {
  preset.onclick = () => {
    const amount = Number(preset.dataset.reviews) * costs()[unit()];
    const factor = unit() === "micro_usd" ? 1_000_000 : 1;
    $("session-limit").value = amount && (spent("session") + amount) / factor;
    $("month-limit").value = amount && (spent("month") + amount) / factor;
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
