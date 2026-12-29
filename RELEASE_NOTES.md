# Release Notes

## Unreleased

- Respect price validity windows and avoid scoring expired promotional prices.
- Validate local evaluation imports, preserve source labels and require relevant
  scored evidence in strict policy checks.
- Compare the configured and recommended routes, enforce provider exclusions,
  and keep operational counters separate from task quality and billed spend.

- Use hard capability gates, task-specific local evals, image evidence and
  LiteLLM route diagnostics in recommendations. Export and validate a
  read-only OpenClaw advisory policy.
- Import versioned CursorBench evidence and display its source and limits.
- Collect every Artificial Analysis page, handle Performance v3 and recover
  complete snapshots after an interrupted import. Retain the exact task
  settings with each ranking and disclose zero-weight speed measurements.
- Compare measured route cost per success across five roles. Exclude
  missing privacy approvals, failed gates and unverified model profiles.
- Recover interrupted scheduled refreshes and support macOS Bash 3.2.

- Seed the full embedding/retrieval evaluation shortlist: Gemini
  Embedding 001, Mistral Embed, Codestral Embed, OpenAI
  text-embedding-3-small/large, Voyage 4 Lite / 4 / 4 Large, Qwen
  text-embedding-v4, Cohere Embed v4, and Jina Embeddings v4.
  Local/self-hosted embeddings stay out of scope because the runtime server
  does not have spare compute.
- Seed the API-only image cleanup/inpainting evaluation profile and candidates:
  OpenAI GPT Image, Google Gemini/Nano Banana, FLUX Kontext, Stability, Qwen
  Image Edit, SeedEdit, HunyuanImage, Kling/Kolors, Bria, Recraft, Photoroom,
  Clipdrop, and Ideogram. Add image-native pricing and image-editing benchmark
  import support while keeping real image inputs in ignored local eval
  artifacts.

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
