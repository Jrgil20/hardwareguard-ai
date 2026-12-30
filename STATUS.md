# Estado

**Actualizado el 2026-12-30. Terminado el alcance de la fase actual: diseño, código sin conexión y guías.**

- **Disponible:** revisión con HG001, HG002 y HG003; catálogo citado; interfaz web; detección de cambios; presupuesto; sanitización; y sesión de visión simulada.
- **Sin probar:** cámara física, API de visión y LiteLLM. Las respuestas simuladas no miden si un modelo interpreta bien una foto.
- **Aplazado:** elegir el proveedor, ajustar los umbrales de la cámara, comparar modelos con fotos anotadas, medir el costo por revisión y toda la etapa 6.
- **Para retomarlo:** ajusta `watch` con una webcam y sigue la [guía 4](docs/guias/04-conectar-una-api-de-vision.md).

## Historial

- **2026-12-30:** etapas 1 a 5 implementadas sin conexión.
- **2026-12-30:** rediseño sin DGX Spark, con núcleo determinista, visión por API y cámara conectada. Ver [`DECISIONES.md`](DECISIONES.md).
- **2026-12-03:** se planteó como PoC reducido, posterior al proyecto principal del curso.
