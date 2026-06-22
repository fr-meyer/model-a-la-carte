# ADR-002: Keep Source Refresh Evidence-Based

Status: Accepted

Date: 2026-06-22

## Context

The package can fetch source metadata from OpenRouter, Artificial Analysis, and Hugging Face. It can also normalize local source snapshots into pricing and benchmark evidence.

Source APIs change over time, and some source access depends on private credentials or quota limits. Raw provider payloads are useful evidence but are not always safe or stable enough for Git.

## Decision

Source refresh stays evidence-based and staged:

- `source-status`, `provider-smoke`, and `source-doctor` are read-only diagnostics.
- `source-fetch` and `source-refresh` write raw payloads only under ignored local runtime directories.
- Imports from raw snapshots into SQLite remain explicit and local.
- `source-refresh-schedule` emits an install-free plan; `model-carte-refresh-scheduled` defaults to dry-run.
- Live source fetches require explicit `--live` or non-dry-run refresh commands.
- Retention deletion requires explicit `--apply` or `--apply-prune`.

The package can report endpoint names, source URLs, request header names, env-var names, row counts, and quota-safe response headers. It cannot print credential values, signed URLs, cookies, authenticated raw payloads in Git, or private local paths.

## Consequences

Freshness is visible without making network calls, and scheduled operation can be rehearsed in dry-run mode. The tradeoff is that users must deliberately promote raw local evidence into normalized registry evidence.
