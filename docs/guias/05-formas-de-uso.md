# Guía 5: formas de uso

Las reglas son las mismas en todas. Cambia quién mira la foto y qué hay que instalar. Fuentes consultadas el 2026-12-30.

| Forma | Quién lee la foto | Sanitización y topes de HardwareGuard |
| --- | --- | --- |
| Interfaz web | La API que elijas en Ajustes | Sí |
| Agente con plugin, MCP o skill | El modelo de tu agente | **No** |
| [Demo en el navegador](../../demo/README.md) | Nadie: las imágenes son simuladas | No hace falta: no se envía nada |
| Terminal con un circuito en JSON | Nadie | No hace falta: no se envía nada |

Todas, salvo la demo, necesitan [uv](https://docs.astral.sh/uv/getting-started/installation/).

## Claude Code

```text
/plugin marketplace add Jrgil20/hardwareguard-ai
/plugin install hardwareguard@hardwareguard
```

Instala la skill y el servidor MCP. Después pide, por ejemplo: «Revisa este montaje antes de que lo conecte» y adjunta la foto.

## OpenCode

```bash
opencode mcp add hardwareguard -- uvx --from "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai" hardwareguard mcp
```

Las instrucciones básicas llegan con el servidor. Para añadir la guía completa, copia la carpeta [`plugins/hardwareguard/skills/hardwareguard`](../../plugins/hardwareguard/skills/hardwareguard) en `.opencode/skills/` de tu proyecto ([skills de OpenCode](https://opencode.ai/docs/skills/)).

## Codex

```bash
codex mcp add hardwareguard -- uvx --from "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai" hardwareguard mcp
```

## Perplexity Computer

Descarga [`SKILL.md`](../../plugins/hardwareguard/skills/hardwareguard/SKILL.md) y súbelo como skill propia ([ayuda de Perplexity](https://www.perplexity.ai/help-center/en/articles/13914413-how-to-use-computer-skills)). La skill usa la terminal de Computer.

Sus conectores personalizados son [remotos](https://www.perplexity.ai/help-center/en/articles/13915507-adding-custom-remote-connectors.md), y este servidor MCP es local. No se ofrece una versión remota.

## Otro agente con MCP

```json
{
  "mcpServers": {
    "hardwareguard": {
      "command": "uvx",
      "args": [
        "--from",
        "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai",
        "hardwareguard",
        "mcp"
      ]
    }
  }
}
```

El servidor ofrece dos herramientas de solo lectura:

- `check_circuit` revisa un circuito. Si `confirmed_by_user` es falso, devuelve la lista que la persona debe comprobar, sin veredicto.
- `list_parts` da los componentes con límites citados y los nombres de sus pines.

## Dentro de tu programa

```python
from pathlib import Path

from hardwareguard.application.review import review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import parse_circuit

review = review_circuit(parse_circuit(Path("circuito.json").read_bytes()), load_catalog())
print(review.assessment.verdict.value)
```

La interfaz de Python puede cambiar mientras el proyecto sea un prototipo. Para una integración estable, usa `hardwareguard check circuito.json --json`.

## Versiones

Los comandos instalan la rama principal. Para fijar una revisión, añade `@` y el commit al final de la dirección: `git+https://github.com/Jrgil20/hardwareguard-ai@<commit>`.

## Si algo falla

`hardwareguard doctor` indica qué está instalado y qué falta. No muestra la clave ni se conecta a internet.
