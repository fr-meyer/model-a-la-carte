# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

The advisory CLI supports task-specific recommendations, dated production
observations, cost per successful task, capability and privacy gates, local
evaluation, and versioned benchmark evidence. PRs #63 and #64 merged into dev.
GitHub is authoritative for the integration and publication results.

The v0.3.0 release plan covers changes since v0.2.0. Promote dev through
a separate reviewed pull request into main. Publish the annotated tag only
after confirming the merged tree and successful checks. Runtime routing
remains a separate decision.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw model outputs or runtime state dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.
