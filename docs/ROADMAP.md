# Roadmap — `hardwareguard-ai`

Plan de decisión e implementación complementario a [`STATUS.md`](../STATUS.md) y [`docs/requirements.md`](requirements.md).

## Paso 0 — Decisión de alcance
Elegir una de las dos vías antes de invertir tiempo:
- [ ] **Opción A — Implementar el PoC reducido** (recomendado si quieres una pieza extra de IA multimodal + electrónica en portafolio).
- [ ] **Opción B — Cerrar como RFC / Especificación arquitectónica**: actualizar `README.md` y descripción del repo para dejar explícito desde el primer párrafo que es un documento de diseño/RFC sin código, y añadir `LICENSE`.

## Ruta Opción A — PoC Reducido (fases incrementales)

### Fase 1 — Base ejecutable y ERC determinista (CPU / sin GPU)
- [ ] Añadir archivo `LICENSE` y estructura mínima de proyecto (`src/`, `tests/`, `fixtures/`).
- [ ] Implementar motor **ERC determinista** para reglas críticas sobre grafo/netlist simplificado: cortocircuito `VCC–GND`, cruce `5V → 3.3V` sin level-shifter, LED sin resistencia limitadora.
- [ ] Añadir tests unitarios + `.github/workflows/ci.yml`.

### Fase 2 — RAG híbrido de datasheets y seguridad MCP (CPU / sin GPU)
- [ ] Indexar un conjunto pequeño de datasheets de referencia (ej. ESP32, AMS1117, LED estándar, resistencias) con citas verificables por página/sección.
- [ ] Implementar allowlist de tools MCP, path guard y bitácora de auditoría con hash-chain.

### Fase 3 — Integración VLM sobre fotos de protoboard (GPU / DGX Spark)
- [ ] Conectar adaptador VLM local (con modo mock para CI) que extraiga lista de componentes/conexiones desde foto de protoboard hacia el motor ERC.
- [ ] Documentar demo reproducible con 3 casos reales (circuito sano, cortocircuito, LED sin resistencia) y actualizar `STATUS.md`.
