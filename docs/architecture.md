# Architecture

Model a la Carte is a package-level project. OpenClaw memory and project-surface state stay outside this repository.

## Local Package

- `src/model_carte/`: CLI and library code.
- `tests/`: no-key regression tests.
- `.model-carte/`: ignored local runtime artifacts.

## OpenClaw Surfaces

- `.speculoos/` is the repo-canonical workflow metadata.
- GitHub writes should go through the OpenClaw GitHub App broker after explicit approval.
- Vibe is cockpit/status UI owned by OpenClaw/Speculoos, not by this package.

## Data Boundaries

Private model outputs, API keys, raw OpenClaw memory, and unsanitized evaluation corpora do not belong in this repo. Promote only sanitized fixtures or summaries deliberately.

Route-layer metadata is allowed to name execution surfaces such as `litellm/openkb-qwen`, `litellm/gemini-flash`, provider route IDs, env-var names, and SecretRef/profile hints. It must never store or print the underlying key values or private env-file paths.
