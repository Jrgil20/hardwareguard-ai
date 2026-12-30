# Status — independent project, redesign in progress (not implemented)

**Updated 2026-12-30.** HardwareGuard AI is now independent of the Applied AI course and will not use the DGX Spark. The core will be deterministic, with external model APIs behind local sanitization and a proxy. A connected camera is the main input, and users choose their assistance level and token budget. The project will be open source under [Apache-2.0](LICENSE). Rented GPUs are, at most, for training. See [`DECISIONES.md`](DECISIONES.md) for confirmed decisions, open proposals and consequences. There is still no code.

## Previous status (2026-12-03, superseded where it conflicts)

**Decided 2026-12-03.** HardwareGuard AI continues as a reduced-scope PoC after the core course deliverable (DevSecOps Local). This repository still holds only the specification, course requirements, and agent rules; there is no code yet.

- **In scope for the PoC:** VLM over protoboard photos, deterministic ERC (VCC–GND, 5V→3.3V, LED without resistor), hybrid RAG with datasheet citations, MCP allowlist and path guard, security guardrails and hash-chain audit.
- **Out of initial scope:** full SPICE/KiCAD-MCP integration and the 1,500-pair LoRA dataset.
- **Cross-project plan:** `proyecto/docs/09-roadmap-nucleo-poc-spark.md` in the parent repository.
