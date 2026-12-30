# Cambios

Qué cambia en cada versión para quien usa HardwareGuard. Cómo se publica: [guía 8](docs/guias/08-actualizar-y-publicar.md).

## Sin publicar

- Documentación en [GitHub Pages](https://jrgil20.github.io/hardwareguard-ai/).
- La guía para agentes explica qué hacer si falla la descarga en Claude Code.

## 0.1.0 (2026-12-30)

Primera versión publicada. Es un prototipo.

- Detecta cortocircuitos, demasiada tensión en un pin y LED sin resistencia, con citas al datasheet del ESP32-WROOM-32, el ATmega2560 y el ATmega328P.
- Interfaz web local con editor, simulación, fotos, cámara y límites de gasto.
- Abre proyectos de Wokwi.
- Plugin para Claude Code y Codex, servidor MCP y skill para otros agentes.
- `hardwareguard --version` indica la versión y el canal.

Sin probar: API de visión real, cámaras físicas, Windows y macOS.
