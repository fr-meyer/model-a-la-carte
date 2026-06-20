# Architecture

Model a la Carte is a package-level project. OpenClaw memory and project-surface state stay outside this repository.

## Local Package

- `src/model_carte/`: CLI and library code.
- `tests/`: no-key regression tests.
- `.model-carte/`: ignored local runtime artifacts.
- SQLite registry tables cover model profiles, task specs, recommendation runs, benchmark scores, pricing sources, and pricing snapshots.

## Pricing Snapshots

Pricing is captured as dated evidence, not as a live claim. A snapshot records:

- source type and source URL;
- capture timestamp;
- source model id and matched registry model id;
- currency and unit;
- input/output price per million tokens;
- promo flag, promo end date, and regular/post-promo prices when known.

The first import layer is intentionally offline and file-based. Supported source families are `llm-prices`, `genai-prices`, LiteLLM pricing JSON, OpenRouter model/pricing JSON, and official-provider JSON records. Network fetching and paid/keyed APIs are later adapters, not part of the current command.

Pricing snapshots are reported but not yet used as fit-score input. That avoids letting partial source coverage distort rankings before enough models have comparable dated price evidence.

## OpenClaw Surfaces

- `.speculoos/` is the repo-canonical workflow metadata.
- GitHub writes should go through Mergeguez after explicit approval.
- Vibe is cockpit/status UI owned by OpenClaw/Speculoos, not by this package.

## Data Boundaries

Private model outputs, API keys, raw OpenClaw memory, and unsanitized evaluation corpora do not belong in this repo. Promote only sanitized fixtures or summaries deliberately.

Route-layer metadata is allowed to name execution surfaces such as `litellm/openkb-qwen`, `litellm/gemini-flash`, provider route IDs, env-var names, and SecretRef/profile hints. It must never store or print the underlying key values or private env-file paths.

Pricing metadata may name public source URLs and env-var names, but must not store API-key values, signed URLs, private local paths, provider cookies, or raw authenticated responses.
