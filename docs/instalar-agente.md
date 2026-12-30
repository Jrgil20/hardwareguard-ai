# Instalar HardwareGuard en un agente

Copia esto y pégaselo a tu agente de código:

```text
Instala HardwareGuard para que puedas revisar mis circuitos. Lee y sigue estas instrucciones:
https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/estable/docs/instalar-agente.md
Dime qué vas a ejecutar y espera mi permiso. No necesitas ninguna clave.
```

Al terminar, abre una sesión nueva, adjunta una foto de tu montaje y pide: «Revisa este circuito antes de que lo conecte». La foto la ve el proveedor de tu agente, sin que HardwareGuard tape nada.

## Pasos para el agente

Estas son las instrucciones que sigue el agente. También puedes hacerlas a mano.

1. Comprueba `uv --version` y `git --version`. Si falta alguno, propón instalarlo como indica la [guía de instalación](instalar.md#1-instala-uv-y-git) y espera permiso.
2. Ejecuta solo los comandos de tu agente, que están abajo. No cambies otros ajustes de la persona.
3. Comprueba que el servidor arranca con el comando de [Comprobar](#comprobar).
4. Dile a la persona qué instalaste, dónde, y que abra una sesión nueva.

No pidas claves de API: el agente usa su propio modelo para mirar la foto.

### Claude Code

```bash
claude plugin marketplace add "Jrgil20/hardwareguard-ai#estable"
claude plugin install hardwareguard@hardwareguard
```

Instala la skill y el servidor MCP. Si el primer comando falla con `remote transport reported error`, repítelo: es un fallo de descarga que aparece a veces.

### Codex

```bash
codex plugin marketplace add Jrgil20/hardwareguard-ai --ref estable
codex plugin add hardwareguard@hardwareguard
```

Instala la skill y el servidor MCP.

### OpenCode

```bash
opencode mcp add hardwareguard -- uvx --from "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard mcp
```

Después guarda [`SKILL.md`](https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/estable/plugins/hardwareguard/skills/hardwareguard/SKILL.md) en `~/.config/opencode/skills/hardwareguard/SKILL.md`.

### Perplexity Computer

Guarda [`SKILL.md`](https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/estable/plugins/hardwareguard/skills/hardwareguard/SKILL.md) como skill propia de la persona. Si no puedes, entrégale el archivo para que [la suba](https://www.perplexity.ai/help-center/en/articles/13914413-how-to-use-computer-skills). La skill usa la terminal de Computer: este servidor MCP es local y no se puede añadir como conector remoto.

### Otro agente

Guarda [`SKILL.md`](https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/estable/plugins/hardwareguard/skills/hardwareguard/SKILL.md) en `hardwareguard/`, dentro de la carpeta de skills del agente. Si admite MCP, añade además:

```json
{
  "mcpServers": {
    "hardwareguard": {
      "command": "uvx",
      "args": [
        "--from",
        "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable",
        "hardwareguard",
        "mcp"
      ]
    }
  }
}
```

Si no admite MCP ni skills pero puede usar la terminal, basta con que lea `SKILL.md`.

## Comprobar

```bash
uvx --from "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard --version
```

Muestra la versión y el canal. La primera vez tarda porque descarga lo necesario.

## Actualizar un agente

Primero, el servidor, igual en todos:

```bash
uvx --refresh --from "hardwareguard[mcp] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard --version
```

Después, la skill:

- **Claude Code:** `claude plugin marketplace update hardwareguard` y `claude plugin update hardwareguard@hardwareguard`.
- **Codex:** `codex plugin marketplace upgrade hardwareguard` y `codex plugin add hardwareguard@hardwareguard`.
- **OpenCode, Perplexity y otros:** vuelve a guardar `SKILL.md`.

Abre una sesión nueva al terminar.

## Quitarlo de un agente

- **Claude Code:** `claude plugin uninstall hardwareguard@hardwareguard`.
- **Codex:** `codex plugin remove hardwareguard@hardwareguard`.
- **OpenCode y otros:** borra `hardwareguard` de la configuración de MCP y la carpeta de la skill.

> La instalación se probó en Linux con Claude Code 2.1.358, Codex 0.180.0 y OpenCode 1.19.6. Falta probar una conversación completa, Perplexity Computer, Windows y macOS.
