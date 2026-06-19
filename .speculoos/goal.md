# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

PR0 baseline:

- create the dedicated package repo;
- port the workspace prototype into `model_carte`;
- expose CLI `model-carte`;
- add no-key tests and repo-local Speculoos metadata;
- keep GitHub and Vibe as planned surfaces, not blockers for local package bootstrap.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw private model outputs or OpenClaw memory dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.

