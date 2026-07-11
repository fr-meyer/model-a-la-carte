# OpenClaw Advisory Routing Policy Export

## Goal

Add a Model a la Carte command that exports a machine-readable OpenClaw routing
policy bundle from the built-in OpenClaw task profiles.

The bundle should be suitable for OpenClaw-side planning, review, and future
advisory import. It must not mutate OpenClaw, LiteLLM, Gateway, provider routes,
or credentials.

## Requirements

- Default to the OpenClaw-specific profiles:
  - `openclaw-repo-review-v1`
  - `openclaw-ocr-doc-extraction-v1`
  - `openclaw-paper-classification-v1`
  - `openclaw-cheap-subagent-v1`
  - `openclaw-risky-action-verifier-v1`
  - `openclaw-translation-v1`
  - `openclaw-ui-screenshot-review-v1`
- Run locally without provider keys.
- Include ranked candidates, route readiness groups, hard-gate exclusions,
  pricing/benchmark coverage, and next-test guidance.
- Mark all exported recommendations as advisory-only.
- Keep output secret-safe: env var names and route aliases may appear; secret
  values, local private paths, raw model outputs, and non-committed corpora must
  not.

## Non-Goals

- No live provider/API calls.
- No OpenClaw/LiteLLM/Gateway config writes.
- No provider-key handling beyond existing secret-safe readiness reporting.
- No release, tag, or `main` promotion.
