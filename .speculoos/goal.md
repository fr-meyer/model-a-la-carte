# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

The advisory CLI supports task-specific recommendations, dated production
observations, cost per successful task, capability and privacy gates, local
evaluation, and versioned benchmark evidence.

[Version 0.3.0](https://github.com/fr-meyer/model-a-la-carte/releases/tag/v0.3.0) is published.
The [release record](releases/v0.3.0.yaml) identifies its reviewed tree,
validation runs, annotated tag and distribution checksums. Runtime routing
remains a separate decision.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw model outputs or runtime state dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.
