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

// Índice de la página, a partir de sus títulos.
const contents = document.getElementById("contents");
const headings = document.querySelectorAll(".guide main h2[id]");
for (const heading of headings) {
  const link = document.createElement("a");
  link.href = `#${heading.id}`;
  link.textContent = heading.textContent;
  const item = document.createElement("li");
  item.append(link);
  contents.querySelector("ul").append(item);
}
contents.hidden = headings.length === 0;

// En pantallas anchas el menú está siempre abierto.
const wide = matchMedia("(min-width: 900px)");
const update = () => { document.getElementById("menu").open = wide.matches; };
wide.addEventListener("change", update);
update();
