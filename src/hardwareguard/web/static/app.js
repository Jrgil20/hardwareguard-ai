import { leaveCamera, openCamera, prefill } from "./camera.js";
import { circuit, load, onChange, useView } from "./circuit.js";
import { $, api, base64, el } from "./dom.js";
import { editComponent, notify, renderEditor, setCatalog } from "./editor.js";
import { loadPreferences, onPreferences } from "./preferences.js";
import { markOutdated, review, setSelect } from "./report.js";

function show(view) {
  if (document.body.dataset.view === view) return;
  document.body.dataset.view = view;
  for (const name of ["manual", "camera", "settings"]) $(`view-${name}`).setAttribute("aria-pressed", view === name);
  $("preferences").hidden = view !== "settings";
  $("circuit").hidden = document.querySelector("aside").hidden = view === "settings";
  if (view === "settings") {
    $("camera").hidden = true;
    leaveCamera();
    return;
  }
  $("example-field").hidden = $("open").hidden = $("open-hint").hidden = view === "camera";
  $("camera").hidden = $("now").hidden = view === "manual";
  notify("");
  markOutdated("");
  useView(view);
  if (view === "camera") openCamera();
  else leaveCamera();
}

$("view-manual").onclick = () => show("manual");
$("view-camera").onclick = () => show("camera");
$("view-settings").onclick = () => show("settings");
document.addEventListener("open-settings", () => { show("settings"); $("provider").focus(); });
$("level").addEventListener("change", review);
const MAX_PROJECT = 5_000_000;
const isWokwi = (data) => Array.isArray(data?.parts) && Array.isArray(data?.connections);

async function openWokwi(file) {
  const { circuit: imported, notices } = await api("/api/import", { file: await base64(file) });
  load(imported);
  notify(el("div", {},
    el("p", { textContent: `Se abrió ${file.name} desde Wokwi. Antes de confiar en el resultado:` }),
    el("ul", {}, notices.map((text) => el("li", { textContent: text })))));
}

$("open").onclick = () => $("file").click();
$("file").onchange = async () => {
  const [file] = $("file").files;
  $("file").value = "";
  if (!file) return;
  try {
    if (file.size > MAX_PROJECT) throw new Error("supera los 5 MB");
    const data = file.name.toLowerCase().endsWith(".zip") ? null : JSON.parse(await file.text());
    if (!data || isWokwi(data)) {
      await openWokwi(file);
    } else {
      await api("/api/review", data);
      load(data);
      notify(`Se abrió ${file.name}.`);
    }
    $("example").value = "";
  } catch (error) {
    notify(`No se pudo abrir el archivo: ${error.message}`);
  }
};
$("save").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(circuit(), null, 2)], { type: "application/json" }));
  el("a", { href: url, download: "circuito.json" }).click();
  URL.revokeObjectURL(url);
};

setSelect(editComponent);
onPreferences(({ settings }) => {
  if ($("level").value !== settings.level) {
    $("level").value = settings.level;
    $("level").dispatchEvent(new Event("change"));
  }
  prefill(settings);
});
onChange(renderEditor);
onChange(review);

const [parts, examples] = await Promise.all([api("/api/catalog"), api("/api/examples"), loadPreferences()]);
setCatalog(parts);
$("example").append(...examples.map((example, index) => el("option", { value: index, textContent: example.name })));
$("example").onchange = () => { notify(""); load(examples[$("example").value].circuit); };
if (document.body.dataset.view === "manual") load(examples[0].circuit);
