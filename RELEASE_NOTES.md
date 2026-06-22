# Release Notes

## v0.1.0 - Planned

Model a la Carte v0.1.0 is the first stable package baseline for the task-aware
model selection workbench.

Highlights:

- Python package and CLI entry point for local `model-carte` workflows.
- SQLite-backed registry and run storage for model/provider snapshots.
- Price snapshot importers for LiteLLM, OpenRouter, GenAI Prices, and
  llm-prices style data.
- Recommendation and report commands for comparing task fit, readiness, and
  price evidence.
- Apache-2.0 licensing, CI on supported Python versions, and a no-key smoke
  check for release validation.

Release validation:

- Unit tests pass without provider keys.
- `scripts/model-carte-smoke` passes without provider keys.
- GitHub Actions CI runs the same no-key checks on Python 3.10 and 3.12.
