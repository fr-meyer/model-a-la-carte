# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

PR-014 is adding task-family benchmark selectors:

- package baseline, pricing snapshot imports, release readiness, the first GitHub Release, key-ready source adapters, benchmark/report/eval/scoring/retention helpers, and the v0.1.1 GitHub Release are complete;
- the current feature branch adds seeded task profiles for coding, long-context research, tool use, OCR/docs, summarization, translation, embeddings/retrieval, and adjudication;
- task profiles carry benchmark selector metadata so reports can explain which benchmark priors are relevant to the selected task family;
- future OpenRouter, Artificial Analysis, and Hugging Face source snapshots now only need the relevant env keys added before running `source-fetch`;
- repo-local release metadata records `v0.1.0` and `v0.1.1` as published;
- GitHub Project is active and linked through the constrained Mergeguez lane;
- Vibe remains a planned cockpit/status surface, not a blocker for local package bootstrap.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw private model outputs or OpenClaw memory dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.
