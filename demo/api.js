// Demo pública: Python corre en esta página con Pyodide. Nada se envía a un servidor.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const PYTHON = new URL("./pyodide/", import.meta.url).href;
const notice = document.getElementById("demo-status");
const main = document.querySelector("main");
const say = (text) => { notice.textContent = text; };

async function start() {
  // Lo que se edite antes de tener el primer ejemplo se perdería.
  main.inert = true;
  say("Preparando las reglas en tu navegador. La primera vez puede tardar unos segundos.");
  const python = await loadPyodide({ indexURL: PYTHON, packages: ["pydantic"] });
  const response = await fetch(new URL("./hardwareguard.zip", import.meta.url));
  if (!response.ok) throw new Error("descarga incompleta");
  python.unpackArchive(await response.arrayBuffer(), "zip", { extractDir: "/home/pyodide" });
  const demo = python.runPython("from hardwareguard.web.demo import Demo; Demo()");
  main.inert = false;
  say("");
  return { python, demo };
}

const ready = start().catch((error) => {
  console.error(error);
  say("No se pudo preparar la demo. Recarga la página o prueba con otro navegador.");
  throw new Error("La demo no se pudo preparar.");
});
let images = null;
let frame = { key: "", url: "" };

async function prepareImages(python) {
  say("Preparando la simulación. La primera vez puede tardar unos segundos.");
  try {
    await python.loadPackage("opencv-python", { messageCallback: () => {} });
    // Pyodide no lanza un error si falla la descarga.
    if (!python.loadedPackages["opencv-python"] || !python.loadedPackages.numpy) throw new Error("descarga incompleta");
    say("");
  } catch (error) {
    console.error(error);
    images = null;
    say("");
    throw new Error("No se pudo preparar la simulación. Comprueba tu conexión y vuelve a intentarlo.");
  }
}

function call(demo, path, body) {
  let result;
  try {
    result = JSON.parse(demo.call(path, body === undefined ? undefined : JSON.stringify(body)));
  } catch (error) {
    console.error(error);
    throw new Error("La demo falló. Recarga la página para volver a empezar.");
  }
  if (result.error) throw new Error(result.error);
  return result.data;
}

export async function api(path, body) {
  const { python, demo } = await ready;
  if (path.startsWith("/api/session/")) await (images ??= prepareImages(python));
  const data = call(demo, path, body);
  const state = data?.state ?? data;
  // La imagen se pide aquí porque la interfaz la necesita sin esperar.
  if (state?.frame) frame = { key: state.frame, url: call(demo, "/api/session/frame") };
  return data;
}

export const HELP = "Puedes seguir usando el editor de circuitos.";

export const frameUrl = () => frame.url;
