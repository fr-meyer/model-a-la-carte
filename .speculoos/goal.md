# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

The advisory CLI supports task-specific recommendations, dated production
observations, cost per successful task, capability and privacy gates, local
evaluation, and versioned benchmark evidence. The current development work
follows PR #59. GitHub is authoritative for the integration result.

The latest published release is v0.2.0. Development builds use 0.3.0.dev0.
The release branch, tags and runtime routing remain separate decisions.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw model outputs or runtime state dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.
