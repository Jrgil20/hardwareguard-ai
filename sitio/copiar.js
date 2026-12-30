// Botón para copiar cada comando. Sin él, la página funciona igual.
for (const block of document.querySelectorAll("main pre")) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "Copiar";
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(block.querySelector("code").textContent.trimEnd());
      button.textContent = "Copiado";
    } catch {
      getSelection().selectAllChildren(block.querySelector("code"));
      button.textContent = "Seleccionado";
    }
    setTimeout(() => { button.textContent = "Copiar"; }, 2000);
  };
  const wrapper = document.createElement("div");
  wrapper.className = "command";
  block.replaceWith(wrapper);
  wrapper.append(block, button);
}

// En pantallas anchas el menú está siempre abierto.
const wide = matchMedia("(min-width: 900px)");
const update = () => { document.getElementById("menu").open = wide.matches; };
wide.addEventListener("change", update);
update();
