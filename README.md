# Model a la Carte

Model a la Carte is a local, self-managed workbench for choosing models by task using price, quality priors, route readiness, and local evaluation evidence.

The current package is an advisory CLI. It does not change live OpenClaw defaults, does not route production traffic, and does not require provider API keys for its baseline registry/report workflow.

## Quick Start

```bash
scripts/model-carte init
scripts/model-carte doctor --pretty
scripts/model-carte recommend --pretty
scripts/model-carte report
```

Runtime artifacts are written to `.model-carte/` by default and are ignored by Git. Private OpenClaw memory, raw model outputs, and provider secrets do not belong in this repository.

## Current Scope

- Seed a benchmark-informed model registry.
- Store task profiles and recommendation runs locally in SQLite.
- Produce secret-safe readiness diagnostics.
- Produce Markdown advisory reports.
- Keep route readiness separate from fit ranking.
- Model multiple route layers per candidate, including local LiteLLM aliases, direct provider routes, OpenRouter routes, self-host candidates, and benchmark-only placeholders.

Route metadata may contain route names, alias names, env-var names, SecretRef/profile hints, pricing-source URLs, and promo dates. It must not contain API-key values or private env-file paths.

## Project Workflow

Development targets `dev` first. Stable releases are promoted separately from `dev` to `main` and tagged only after the promotion lands. See [docs/release-policy.md](docs/release-policy.md).

## Not Yet In Scope

- Live provider smoke tests.
- Automatic routing.
- Paid benchmark/API calls.
- Vibe/GitHub writes without explicit approval.
