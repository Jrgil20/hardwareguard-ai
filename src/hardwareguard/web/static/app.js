import { leaveCamera, openCamera } from "./camera.js";
import { circuit, load, onChange, useView } from "./circuit.js";
import { $, api, el } from "./dom.js";
import { editComponent, notify, renderEditor, setCatalog } from "./editor.js";
import { markOutdated, review, setSelect } from "./report.js";

function show(view) {
  if (document.body.dataset.view === view) return;
  document.body.dataset.view = view;
  $("view-manual").setAttribute("aria-pressed", view === "manual");
  $("view-camera").setAttribute("aria-pressed", view === "camera");
  $("example-field").hidden = $("open").hidden = view === "camera";
  $("camera").hidden = $("now").hidden = view === "manual";
  notify("");
  markOutdated("");
  useView(view);
  if (view === "camera") openCamera();
  else leaveCamera();
}

$("view-manual").onclick = () => show("manual");
$("view-camera").onclick = () => show("camera");
$("level").addEventListener("change", review);
$("open").onclick = () => $("file").click();
$("file").onchange = async () => {
  const [file] = $("file").files;
  $("file").value = "";
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    await api("/api/review", data);
    load(data);
    $("example").value = "";
    notify(`Se abrió ${file.name}.`);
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
onChange(renderEditor);
onChange(review);

const [parts, examples] = await Promise.all([api("/api/catalog"), api("/api/examples")]);
setCatalog(parts);
$("example").append(...examples.map((example, index) => el("option", { value: index, textContent: example.name })));
$("example").onchange = () => { notify(""); load(examples[$("example").value].circuit); };
if (document.body.dataset.view === "manual") load(examples[0].circuit);
