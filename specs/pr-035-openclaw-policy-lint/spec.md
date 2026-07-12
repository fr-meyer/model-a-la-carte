# OpenClaw Advisory Policy Lint

## Goal

Add a local `policy-lint` gate for OpenClaw advisory policy bundles before
downstream diff or importer surfaces rely on them.

The command must stay inside the advisory boundary. It validates policy bundle
shape and safety claims, but it must not call providers, read credentials,
write OpenClaw runtime state, or mutate routes/defaults.

## Requirements

- Accept an existing OpenClaw advisory policy JSON bundle with `--file`.
- Validate the advisory policy schema version and top-level safety flags.
- Require the exported guardrails that make the bundle advisory-only.
- Require explicit false live-write flags for registry runs, OpenClaw config,
  LiteLLM config, Gateway config, provider routes, and schedulers.
- Validate `profile_ids`, `profiles`, and `task_policy` consistency.
- Validate local eval evidence sections and missing-local-eval gap fields.
- Warn on missing local eval evidence by default.
- Support `--require-local-eval` to make missing local eval evidence blocking.
- Block obvious private/provider payload fields such as raw prompts, raw
  outputs, provider payloads, signed URLs, API keys, authorization values, or
  private corpus fields.
- Emit machine-readable lint JSON with `checks`, `warnings`, `blockers`, facts,
  and live-write summaries.
- Exit `0` when there are no blockers and nonzero when blockers exist.

## Non-Goals

- No OpenClaw-side import surface.
- No policy-diff command.
- No live provider calls or paid eval execution.
- No OpenClaw, LiteLLM, Gateway, provider route, scheduler, credential, or
  runtime default writes.
- No release or `main` promotion.
