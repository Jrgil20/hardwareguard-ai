// Todo el texto externo se inserta con textContent, nunca como HTML.
export const $ = (id) => document.getElementById(id);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  node.append(...children.flat().filter((child) => child !== null && child !== undefined));
  return node;
}

export function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

export const field = (text, control) => el("label", {}, text, control);

export function select(options, value, onchange) {
  const node = el("select", {}, Object.entries(options).map(([key, text]) => el("option", { value: key, textContent: text })));
  node.value = value;
  node.onchange = () => onchange(node.value);
  return node;
}

export const volts = (value) => `${value.toLocaleString("es")} V`;

export async function api(path, body) {
  const options = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("No hay respuesta del programa. Comprueba que siga abierto en la terminal.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? "El programa no respondió correctamente");
  return data;
}
