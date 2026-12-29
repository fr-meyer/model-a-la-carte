# Release Notes

## v0.3.0

Model à la Carte now compares the cost of a successful task across five roles.
Use `route-import` to load dated, sanitized observations, then run
`route-advisory --format markdown` to compare main agents, low-cost subagents,
coding, repository review and long-context research. The CLI leaves live
routing and provider settings unchanged.

### Choosing a model

- Rankings exclude models missing required capabilities. Route comparisons
  also check privacy clearance and provider restrictions. A lowest-cost
  recommendation requires measured successes, spend, correction costs and
  a positive local quality score for the task.
- `eval-import` validates task-specific scores and rejects conflicting results.
  Export a read-only OpenClaw policy with `openclaw-policy`. Use
  `policy-lint --require-local-eval` to flag profiles where no ranked candidate
  uses local quality evidence.
- Compare more embedding and retrieval models, evaluate image cleanup and
  inpainting, and import image prices per image, megapixel or credit.
- Pricing reports flag stale prices and expiring promotions. Once an offer
  expires, token pricing requires both regular input and output rates.

### Checking the evidence

- Artificial Analysis refreshes verify all pages, use Performance v3
  measurements and recover interrupted imports from complete daily snapshots.
  The scheduled wrapper also supports macOS Bash 3.2.
- Import versioned CursorBench results offline. Reports show their source
  and version separately from the fit score.
- Revisit a saved ranking with `report --run-id ID`. New runs preserve the
  task settings, exclusions and scores used for that decision.

**Upgrading from v0.2.0** — Back up your registry and task files before
running `init`. It refreshes built-in model records and preserves existing
task files. Compare customized profiles with the new defaults to pick up
new benchmark selectors. Keep credentials, private cases and raw model
outputs out of shared files.

## v0.2.0 - Published

- Seed built-in task-family profiles for coding, long-context research, tool
  use, OCR/document extraction, summarization, translation,
  embeddings/retrieval, and adjudication.
- Add `task-profiles` to list task profiles and benchmark selectors.
- Let `recommend --task <profile-id>` load seeded task profiles by id, while
  keeping custom JSON task specs supported.
- Include task benchmark selector metadata in recommendation JSON and Markdown
  reports.
- Add `eval-run` for local evaluator command execution against sanitized JSONL
  cases, with filtered environment variables and ignored local artifacts.
- Add secret-safe `provider-smoke` probes for provider metadata endpoint
  readiness and optional live checks.
- Add `route-health` diagnostics for provider routes, LiteLLM aliases,
  runtime model refs, and SecretRef readiness without changing live routing.
- Add `source-refresh-schedule` and `scripts/model-carte-refresh-scheduled`
  for scheduler-safe dry runs and guarded live source refreshes.
- Add ADRs for the package advisory boundary, source refresh evidence boundary,
  and route/eval external boundary.
- Record the repaired local cockpit sidecar status and the local self-hosted local cockpit
  strategy used by the Speculoos cockpit.

Release validation:

- Unit tests pass without provider keys.
- `scripts/model-carte-smoke` passes without provider keys.
- GitHub Actions CI runs the no-key checks on Python 3.10 and 3.12.

## v0.1.1 - Published

Model a la Carte v0.1.1 promotes the key-ready source and reporting stack that
landed after the first stable baseline.

Highlights:

- Key-ready source adapters for OpenRouter, Artificial Analysis, and Hugging
  Face public benchmark discovery.
- Source refresh orchestration with local credential profile loading and
  same-day Artificial Analysis quota protection.
- Normalized benchmark imports for OpenRouter benchmark aggregates and
  Artificial Analysis language model snapshots.
- Expanded source alias matching for GPT, Claude, Gemini, Qwen, GLM, DeepSeek,
  Mistral, Kimi, and MiniMax profiles.
- Recommendation JSON and Markdown reports now include benchmark evidence,
  score policy details, and action-oriented report sections.
- `source-doctor`, `source-prune`, and `scripts/model-carte-refresh-daily`
  improve local snapshot operations without printing key values.
- Offline eval harness skeleton with synthetic `eval-plan` templates and
  `eval-validate`.
- Per-run scoring controls for score profile, weight, and price-constraint
  experiments.

Release validation:

- Unit tests pass without provider keys.
- `scripts/model-carte-smoke` passes without provider keys.
- GitHub Actions CI runs the no-key checks on Python 3.10 and 3.12.

## v0.1.0 - Published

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
