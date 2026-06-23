# ADR-003: Keep Route and Eval Integration External

Status: Accepted

Date: 2026-06-22

## Context

Route metadata and local evals connect model recommendations to execution surfaces. The project tracks direct provider routes, OpenRouter routes, LiteLLM aliases, self-host candidates, and benchmark-only placeholders.

Actual execution may happen through runtime, LiteLLM, provider SDKs, or local evaluators. Those layers can hold credentials, non-committed prompts, live routing defaults, and model outputs.

## Decision

Route and eval integration stays external to ranking and routing defaults:

- `route-health` reports route readiness, LiteLLM aliases, runtime model refs, SecretRef hints, and action groups.
- LiteLLM/runtime route wiring is diagnostic evidence and is not used as fit-score input.
- `recommend` may show route readiness, but it does not change live routing.
- `eval-plan` writes synthetic templates only.
- `eval-run` executes a caller-provided local command against sanitized JSONL cases and filters key-like environment variables by default.
- Real task cases, model outputs, prompts, and judgments stay in ignored local artifacts unless deliberately sanitized.

Any future live inference runner must be introduced behind an explicit command, keep provider calls opt-in, write local ignored artifacts by default, and preserve the advisory ranking boundary.

## Consequences

The project can grow toward live evaluation without becoming a hidden production router. Recommendations remain auditable and separable from execution side effects.
