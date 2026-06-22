# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

Post-`v0.1.0` feature task in progress:

- package baseline, pricing snapshot imports, release readiness, and the first GitHub Release are complete;
- current branch `feat/key-ready-source-adapters` adds source readiness and raw snapshot fetching for future OpenRouter, Artificial Analysis, and Hugging Face keys;
- repo-local release metadata is being updated from planned to published;
- GitHub Project is active and linked through the constrained Mergeguez lane;
- Vibe remains a planned cockpit/status surface, not a blocker for local package bootstrap.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw private model outputs or OpenClaw memory dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.
