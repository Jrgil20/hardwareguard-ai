// Ajustes. La clave se escribe y se envía al programa local; nunca vuelve a la página.
import { $, api, el } from "./dom.js";

const PRESETS = [
  ["https://openrouter.ai/api/v1", "OpenRouter", "Una sola clave para modelos de varias empresas."],
  ["https://api.openai.com/v1", "OpenAI", ""],
  ["https://generativelanguage.googleapis.com/v1beta/openai", "Google Gemini", "En su nivel gratuito, Google puede usar lo que envías para mejorar sus productos."],
  ["http://localhost:4000/v1", "LiteLLM en este equipo", "Tu proxy aplica sus propias claves y límites."],
  ["http://localhost:11434/v1", "Ollama en este equipo", "Las fotos no salen de tu equipo. Necesitas un modelo que acepte imágenes."],
];
const REPO = "https://github.com/Jrgil20/hardwareguard-ai";
const PACKAGE = `hardwareguard[mcp] @ git+${REPO}`;
const RUN = `uvx --from "${PACKAGE}" hardwareguard mcp`;
const AGENTS = [
  ["Claude Code", "Instala la guía y el servidor. Escríbelo dentro de Claude Code.", "/plugin marketplace add Jrgil20/hardwareguard-ai\n/plugin install hardwareguard@hardwareguard"],
  ["OpenCode", "Escríbelo en la terminal.", `opencode mcp add hardwareguard -- ${RUN}`],
  ["Codex", "Escríbelo en la terminal.", `codex mcp add hardwareguard -- ${RUN}`],
  ["Perplexity Computer", "Descarga este archivo y súbelo en Plugins, opción para añadir uno propio. Trabaja sin MCP.", "https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/main/plugins/hardwareguard/skills/hardwareguard/SKILL.md"],
  ["Otro agente con MCP", "Añádelo a su archivo de configuración.", JSON.stringify({ mcpServers: { hardwareguard: { command: "uvx", args: ["--from", PACKAGE, "hardwareguard", "mcp"] } } }, null, 2)],
];

let saved = null;
const listeners = [];
export const onPreferences = (listener) => listeners.push(listener);

const number = (id) => ($(id).value === "" ? null : Number($(id).value));

function say(id, message, bad = false) {
  $(id).textContent = message;
  $(id).classList.toggle("error", bad);
}

function show(data) {
  saved = data;
  const { settings } = data;
  const { vision, limits } = settings;
  const preset = vision && (PRESETS.some(([url]) => url === vision.base_url) ? vision.base_url : "other");
  $("provider").value = preset ?? "";
  $("base-url").value = vision?.base_url ?? "";
  $("model").value = vision?.model ?? "";
  $("input-price").value = vision?.input_price ?? "";
  $("output-price").value = vision?.output_price ?? "";
  $("input-tokens").value = vision?.input_tokens ?? 6000;
  $("output-tokens").value = vision?.output_tokens ?? 4000;
  $("default-level").value = settings.level;
  $("default-mode").value = settings.mode ?? "";
  $("default-unit").value = limits.unit;
  const factor = limits.unit === "micro_usd" ? 1_000_000 : 1;
  $("default-session").value = limits.session / factor;
  $("default-month").value = limits.month / factor;
  showProvider();
  showKey();
  for (const listener of listeners) listener(data);
}

function showProvider() {
  const chosen = $("provider").value;
  $("provider-fields").hidden = !chosen;
  $("base-url-field").hidden = chosen !== "other";
  $("provider-note").textContent = PRESETS.find(([url]) => url === chosen)?.[2] ?? "";
  $("provider-note").hidden = !$("provider-note").textContent;
}

function showKey() {
  const same = saved.settings.vision?.base_url === $("base-url").value.replace(/\/+$/, "");
  const environment = saved.key === "environment" && same;
  const file = saved.key === "file" && same;
  $("api-key").disabled = environment;
  $("api-key").placeholder = file ? "Guardada. Escribe otra para cambiarla" : "";
  $("forget-key").hidden = !file;
  const ignored = saved.key_problem && same ? `${saved.key_problem[0].toUpperCase()}${saved.key_problem.slice(1)}. ` : "";
  $("key-note").textContent = environment
    ? "Se usa la variable HARDWAREGUARD_API_KEY, solo con esta dirección."
    : `${ignored}La clave que escribas aquí se guarda sin cifrar en ${saved.home}, en un archivo que solo lee tu usuario. Solo se envía a esta dirección.`;
}

function vision() {
  if (!$("provider").value) return null;
  return {
    base_url: $("base-url").value.trim(),
    model: $("model").value.trim(),
    input_tokens: number("input-tokens"),
    output_tokens: number("output-tokens"),
    input_price: number("input-price"),
    output_price: number("output-price"),
  };
}

async function saveProvider() {
  if (!$("provider-form").reportValidity()) return;
  const key = $("api-key").value.trim();
  $("save-provider").disabled = true;
  say("provider-result", "Guardando…");
  try {
    let data = await api("/api/settings/save", { ...saved.settings, vision: vision() });
    if (key) data = await api("/api/settings/key", { api_key: key });
    $("api-key").value = "";
    show(data);
    if (!data.settings.vision) return say("provider-result", "Guardado. No se enviará ninguna foto.");
    say("provider-result", "Guardado. Comprobando la conexión…");
    try {
      const { models } = await api("/api/settings/models", {});
      $("models").replaceChildren(...models.map((value) => el("option", { value })));
      const { model } = data.settings.vision;
      if (!model) say("provider-result", "Hay conexión. Elige ahora un modelo que acepte imágenes y vuelve a guardar.");
      else if (models.length && !models.includes(model)) say("provider-result", "Hay conexión, pero ese modelo no está en la lista del proveedor.", true);
      else say("provider-result", "Listo: hay conexión y el proveedor responde. La clave se comprueba del todo con la primera foto.");
    } catch (error) {
      say("provider-result", `Se guardó, pero no se pudo comprobar: ${error.message}`, true);
    }
  } catch (error) {
    say("provider-result", error.message, true);
  } finally {
    $("save-provider").disabled = false;
  }
}

async function saveDefaults() {
  if (!$("defaults-form").reportValidity()) return;
  const unit = $("default-unit").value;
  const factor = unit === "micro_usd" ? 1_000_000 : 1;
  const amount = (id) => Math.round(number(id) * factor);
  try {
    show(await api("/api/settings/save", {
      ...saved.settings,
      level: $("default-level").value,
      mode: $("default-mode").value || null,
      limits: { unit, session: amount("default-session"), month: amount("default-month") },
    }));
    say("defaults-result", "Guardado.");
  } catch (error) {
    say("defaults-result", error.message, true);
  }
}

function agentRow([name, text, command]) {
  const copy = el("button", { type: "button", textContent: "Copiar", ariaLabel: `Copiar para ${name}` });
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(command);
      copy.textContent = "Copiado";
    } catch {
      copy.textContent = "Cópialo a mano";
    }
    setTimeout(() => { copy.textContent = "Copiar"; }, 2000);
  };
  return el("section", { className: "agent" },
    el("div", { className: "bar" }, el("h3", { textContent: name }), copy),
    el("p", { className: "muted", textContent: text }),
    el("pre", { tabIndex: 0 }, el("code", { textContent: command })));
}

export async function loadPreferences() {
  try {
    show(await api("/api/settings"));
  } catch (error) {
    // Sin ajustes legibles no se permite guardar: se perdería el archivo de la persona.
    $("save-provider").disabled = $("save-defaults").disabled = true;
    say("provider-result", error.message, true);
  }
}

$("provider").append(...PRESETS.map(([value, textContent]) => el("option", { value, textContent })), el("option", { value: "other", textContent: "Otra API compatible con OpenAI" }));
$("provider").onchange = () => {
  const { value } = $("provider");
  $("base-url").value = value === "other" ? "" : value;
  // El modelo y los precios son de cada proveedor.
  for (const id of ["model", "input-price", "output-price"]) $(id).value = "";
  $("models").replaceChildren();
  say("provider-result", "");
  showProvider();
  showKey();
};
$("base-url").onchange = showKey;
$("provider-form").onsubmit = (event) => { event.preventDefault(); saveProvider(); };
$("defaults-form").onsubmit = (event) => { event.preventDefault(); saveDefaults(); };
$("default-unit").onchange = () => { $("default-session").value = $("default-month").value = 0; };
$("forget-key").onclick = async () => {
  try {
    show(await api("/api/settings/forget-key", {}));
    say("provider-result", "Clave borrada de este equipo.");
  } catch (error) {
    say("provider-result", error.message, true);
  }
};
$("agents").append(...AGENTS.map(agentRow));
