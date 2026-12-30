# Cambios

Qué cambia en cada versión para quien usa HardwareGuard. Cómo se publica: [guía 8](docs/guias/08-actualizar-y-publicar.md).

## Sin publicar

- Página «Ayúdanos a probar», formulario para enviar resultados y `CONTRIBUTING.md` con reglas para personas y agentes.

## 0.2.0 (2026-12-30)

- ESP32-S3: límites con cita y placa ESP32-S3-DevKitC-1 de Wokwi.
- Los hallazgos repetidos se agrupan y dicen primero qué dato falta.
- Transistor NPN como componente. El módulo de relé de Wokwi separa la bobina de los contactos.
- Una entrada con resistencia hacia una tensión excesiva ahora es falla; antes era no concluyente.
- Regla nueva, HG004: avisa si hay tierras sin unir. Algunos circuitos que salían sin fallas ahora salen no concluyentes.
- Regla nueva, HG005: relé o motor sin diodo de protección, o con el diodo al revés. Añade los componentes diodo y bobina.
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
