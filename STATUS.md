# Estado

**Proyecto en pausa desde el 2026-12-30, con la fase de diseño, código y guías terminada. Sin probar con API ni cámara reales.**

- **Disponible:** revisión con HG001 a HG005; catálogo citado; interfaz web; detección de cambios; presupuesto; sanitización; visión simulada o por API compatible con OpenAI; ajustes en la web; servidor MCP; y plugin con skill.
- **Sin probar:** cámaras físicas (probado con imágenes sintéticas y una cámara de red falsa), API de visión real, LiteLLM, Ollama y la skill dentro de Perplexity. Con Claude Code, OpenCode y Codex solo se probó la instalación, no una conversación completa. Las respuestas simuladas no miden si un modelo interpreta bien una foto.
- **Aplazado:** elegir el proveedor, ajustar los umbrales de la cámara, comparar modelos con fotos anotadas, medir el costo por revisión y toda la etapa 6.
- **Mejoras anotadas, sin programar:**
  - límites citados de DHT11, DHT22, microSD y módulos de relé;
  - forma de indicar que una pieza activada por un NPN no es una bobina;
  - MOSFET y PNP como componentes: un relé declarado como `other` y activado por uno de ellos puede salir sin fallas;
  - LED sin resistencia alimentado por un contacto de relé, que hoy sale no concluyente;
  - pines de arranque del ESP32-S3, como IO45 e IO46.
- **Para retomarlo:** mide tu cámara con la [guía 6](docs/guias/06-camaras.md) y sigue la [guía 4](docs/guias/04-conectar-una-api-de-vision.md).

## Historial

- **2026-12-30:** prueba con [watchdog-cadena-frio](https://github.com/Jrgil20/watchdog-cadena-frio), un montaje real con ESP32-S3 y relé: ESP32-S3 en el catálogo, transistor NPN, HG004, HG005 y hallazgos agrupados.
- **2026-12-30:** publicados `v0.1.0`, el canal `estable` y el sitio en GitHub Pages.
- **2026-12-30:** sitio de documentación en `docs/`, instalación desde un agente y canales estable y alfa.
- **2026-12-30:** se abren proyectos de Wokwi, probado con 11 públicos; ATmega328P en el catálogo.
- **2026-12-30:** demo sin clave que corre en el navegador, probada en Chromium y sin publicar.
- **2026-12-30:** la clave del entorno exige indicar su dirección en `HARDWAREGUARD_API_URL`.
- **2026-12-30:** la web local exige un enlace secreto en cada inicio.
- **2026-12-30:** cámaras USB, integradas y de red, con reconexión, avisos de calidad y medición.
- **2026-12-30:** formas de uso: ajustes en la web, fotos y cámara por API, MCP y plugin.
- **2026-12-30:** etapas 1 a 5 implementadas sin conexión.
- **2026-12-30:** rediseño sin DGX Spark, con núcleo determinista, visión por API y cámara conectada. Ver [`DECISIONES.md`](DECISIONES.md).
- **2026-12-03:** se planteó como PoC reducido, posterior al proyecto principal del curso.
