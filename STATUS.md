# Estado

**Actualizado el 2026-12-30. Etapa 1 implementada; pendiente de fusionar.**

Fase actual: diseño, código sin conexión y guías. El proyecto no se terminará ahora y no se conectará a ninguna API.

- **Disponible:** `hardwareguard check`, con el formato JSON del circuito y las reglas HG001, HG002 y HG003.
- **Siguiente paso:** etapa 2, límites de ESP32-WROOM-32 y ATmega2560 con cita a sus datasheets oficiales. Ver el [plan de implementación](docs/implementacion.md).
- **No hace falta todavía:** cámara, GPU, API ni gasto en modelos.
- **Aplazado:** elección del proveedor de visión, ajuste de la detección de cambios con una cámara real y costo por revisión.

## Historial

- **2026-12-30:** rediseño sin DGX Spark, con núcleo determinista, visión por API y cámara conectada. Ver [`DECISIONES.md`](DECISIONES.md).
- **2026-12-03:** se planteó como PoC reducido, posterior al proyecto principal del curso.
