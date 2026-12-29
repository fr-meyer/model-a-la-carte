# Architecture Decision Records

This directory records project-level decisions that define the boundary between Model a la Carte and external execution layers such as runtime, LiteLLM, GitHub Projects, local cockpit, and schedulers.

Accepted ADRs are part of the package contract. Changing one should happen in a focused PR with validation notes in Speculoos metadata.

- [ADR-001: Keep the Package Advisory](0001-keep-package-advisory.md)
- [ADR-002: Keep Source Refresh Evidence-Based](0002-source-refresh-evidence-boundary.md)
- [ADR-003: Keep Route and Eval Integration External](0003-route-eval-external-boundary.md)
