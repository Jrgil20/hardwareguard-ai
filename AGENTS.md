# AGENTS.md — HardwareGuard AI

This repository's master specification and operating rules are in [`README.md`](./README.md). Read it before changing code. Course constraints: [`docs/requirements.md`](./docs/requirements.md).

- 100% local / air-gapped: no cloud APIs at runtime.
- Clean Architecture: `services/orchestrator/domain/` imports only the standard library.
- Pydantic v2 contracts with `extra="forbid"`; no untyped public dicts.
- MCP allowlist; path guards resolve and restrict to `/workspace/`.
- Tests: AAA plus red-team cases for path traversal and prompt injection.
- Do not commit models, restricted datasheets, or secrets.
