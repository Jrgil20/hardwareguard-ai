// Conexión con el programa local. La demo pública cambia solo este archivo.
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

export const HELP = "Comprueba la instalación con «hardwareguard doctor».";

export const frameUrl = (session, frame) => `/api/session/frame?s=${session}&n=${frame}`;
