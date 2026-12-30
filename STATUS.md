# Estado

**Actualizado el 2026-12-30. Terminado el alcance de la fase actual: diseño, código y guías. Sin probar con API ni cámara reales.**

- **Disponible:** revisión con HG001, HG002 y HG003; catálogo citado; interfaz web; detección de cambios; presupuesto; sanitización; visión simulada o por API compatible con OpenAI; ajustes en la web; servidor MCP; y plugin con skill.
- **Sin probar:** cámara física, API de visión real, LiteLLM, Ollama y la skill dentro de Perplexity. Con Claude Code, OpenCode y Codex solo se probó la instalación, no una conversación completa. Las respuestas simuladas no miden si un modelo interpreta bien una foto.
- **Aplazado:** elegir el proveedor, ajustar los umbrales de la cámara, comparar modelos con fotos anotadas, medir el costo por revisión y toda la etapa 6.
- **Para retomarlo:** ajusta `watch` con una webcam y sigue la [guía 4](docs/guias/04-conectar-una-api-de-vision.md). El autor debe aprobar D25–D28.

## Historial

- **2026-12-30:** formas de uso: ajustes en la web, fotos y cámara por API, MCP y plugin.
- **2026-12-30:** etapas 1 a 5 implementadas sin conexión.
- **2026-12-30:** rediseño sin DGX Spark, con núcleo determinista, visión por API y cámara conectada. Ver [`DECISIONES.md`](DECISIONES.md).
- **2026-12-03:** se planteó como PoC reducido, posterior al proyecto principal del curso.
