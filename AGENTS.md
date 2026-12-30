# AGENTS.md — HardwareGuard AI

Read [`DECISIONES.md`](./DECISIONES.md) first: it overrides [`README.md`](./README.md), which holds the original specification. [`docs/requirements.md`](./docs/requirements.md) is historical and no longer binding.

- Do not target the DGX Spark or implement the README's hardware, model, memory or latency figures.
- Items marked as proposals (P1–P5) in `DECISIONES.md` need the author's confirmation before implementation.
- Deterministic first: use rules, calculation or exact lookup wherever they can solve the task.
- External model APIs are allowed at runtime, only behind local sanitization and the proxy layer. The original air-gapped rule is retired.
- The core (circuit JSON, electrical rules, datasheet lookup, report) must run and be tested without network access.
- Rented GPUs (RunPod or Google Colab) are for training only; no training is planned.
- Clean Architecture: `services/orchestrator/domain/` imports only the standard library.
- Pydantic v2 contracts with `extra="forbid"`; no untyped public dicts.
- MCP allowlist; path guards resolve and restrict to `/workspace/`.
- Tests: AAA plus red-team cases for path traversal and prompt injection.
- Do not commit models, restricted datasheets, or secrets.
