# Model a la Carte Goal

Build a self-managed model-selection workbench that recommends task-fit models using price, benchmark priors, route readiness, and local eval evidence.

## Current Phase

Idle and ready for the next bounded task after PR-037:

- package baseline, pricing snapshots, source adapters, benchmark/report/eval/scoring/retention helpers, and the v0.2.0 GitHub Release are complete;
- seeded task profiles cover coding, long-context research, tool use, OCR/docs, summarization, translation, embeddings/retrieval, image cleanup/inpainting, and adjudication;
- task profiles carry benchmark selector metadata so reports can explain which benchmark priors are relevant to the selected task family;
- future OpenRouter, Artificial Analysis, Hugging Face, image-pricing, and image-benchmark snapshots only need the relevant env keys or local source files before refresh/import;
- repo-local release metadata records `v0.1.0`, `v0.1.1`, and `v0.2.0` as published;
- GitHub Project is active and linked through the constrained Mergeguez lane;
- The local cockpit remains a planned cockpit/status surface, not a blocker for local package bootstrap.

## Guardrails

- Advisory-only until explicitly approved for live routing.
- No provider secret values in repo files, test output, logs, or docs.
- No raw model outputs or runtime state dumps in the package repo.
- External GitHub writes and host Docker changes require explicit approval.
