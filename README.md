# Model a la Carte

Model a la Carte is a local, self-managed workbench for choosing models by task using price, quality priors, route readiness, and local evaluation evidence.

The current package is an advisory CLI. It does not change live runtime defaults, does not route production traffic, and does not require provider API keys for its baseline registry/report workflow.

[Compare observed route costs and availability](docs/advisory.md) for five operational roles.
Check [price validity](docs/pricing-validity.md) and
[local evaluation requirements](docs/evaluation-evidence.md) before relying on a ranking.
The comparison uses your dated, sanitized observations. It excludes unknown privacy clearances
and reports incomplete costs as unknown. [Browse task profiles and model coverage](docs/task-catalog.md).

[Import curated benchmark results](docs/curated-benchmarks.md) with source dates,
versions and health warnings. Review [snapshot recovery](docs/snapshot-recovery.md)
for Artificial Analysis and interrupted ranking runs.

## Quick Start

Use Python 3.10 or newer. From a checkout or an extracted source distribution,
run the commands below without provider keys. To install the CLI in a virtual
environment, run `python -m pip install .` and use `model-carte` in place of
`scripts/model-carte`. See the [release notes](RELEASE_NOTES.md) before
upgrading an existing registry.

```bash
scripts/model-carte --version
scripts/model-carte init
scripts/model-carte task-profiles --pretty
scripts/model-carte doctor --pretty
scripts/model-carte route-health --pretty
scripts/model-carte recommend --pretty
scripts/model-carte recommend --task coding-v1 --pretty
scripts/model-carte recommend --task openclaw-repo-review-v1 --pretty
scripts/model-carte recommend --task openclaw-risky-action-verifier-v1 --pretty
scripts/model-carte openclaw-policy --pretty
scripts/model-carte recommend --task embeddings-retrieval-v1 --pretty
scripts/model-carte report paper-classification-v1
```

Run the no-key smoke check:

```bash
scripts/model-carte-smoke
```

Runtime artifacts are written to `.model-carte/` by default and are ignored by Git. Private corpora, raw model outputs, and provider secrets do not belong in this repository.

Import dated pricing snapshots from structured source files:

```bash
scripts/model-carte pricing-import \
  --source-type openrouter \
  --file tmp/openrouter-models.json \
  --source-url https://openrouter.ai/models
```

Supported source families are `llm-prices`, `genai-prices`, `litellm`, `openrouter`, `official-provider`, `image-prices`, `official-image-pricing`, and `aggregator-image-pricing`. Imports are offline normalization steps: the CLI reads a local JSON file, records source URL/capture metadata, converts token prices to per-million-token units where possible, preserves image-native fields such as price per image/megapixel/credit, and never calls provider APIs by itself.

Import benchmark snapshots into normalized score evidence:

```bash
scripts/model-carte benchmark-import \
  --source-type artificial-analysis-language-models \
  --file tmp/aa-language-models.json \
  --source-url https://artificialanalysis.ai/api/v2/language/models/free
```

Supported benchmark source families are `openrouter-benchmarks`, `artificial-analysis-language-models`, `artificial-analysis-image-models`, `image-editing-benchmark`, and `cursorbench`. Benchmark imports store scores for matched models in the local `benchmark_scores` table. Unmatched rows appear in the import summary and are skipped.

### Curated CursorBench snapshots

CursorBench is a vendor-controlled coding-agent benchmark. Compare results only within the same version. Model à la Carte displays these scores as advisory evidence and excludes them from fit scores. Local task evaluation is still necessary before changing routing defaults.

Save a curated JSON file in the ignored `.model-carte/sources/` directory. Use only publicly attributed aggregate results. The importer reads the local file offline and never fetches private or gated Cursor sessions. This example uses synthetic data.

```json
{
  "benchmark_version": "3.1",
  "source_date": "2026-07-13",
  "data": [{"model_id": "Nex-N2-Pro", "success_rate": 0.42}]
}
```

Each snapshot must have a dotted numeric version string, a publication date in `YYYY-MM-DD` format and at least one row. Use registry model IDs or known aliases and finite numeric fractions from 0 to 1. Import checks every row before writing any scores. Conflicting version or date fields and duplicate rows for the same model, including aliases, invalidate the entire snapshot. Unknown provider prefixes and build dates are not stripped to guess a match.

Set `CURSORBENCH_PUBLIC_SOURCE_URL` to the public HTTP(S) source of the results, without embedded credentials. The importer checks URL syntax offline. Use `--captured-at` with a timezone to record when you captured the snapshot. It defaults to import time. Add `--dry-run` to preview the matches without storing scores.

```bash
scripts/model-carte benchmark-import \
  --source-type cursorbench \
  --file .model-carte/sources/cursorbench-curated.json \
  --source-url "$CURSORBENCH_PUBLIC_SOURCE_URL" \
  --captured-at 2026-07-14T00:00:00+00:00
scripts/model-carte recommend --task coding-v1 --limit 100 --pretty
scripts/model-carte report coding-v1
```

Recommendation JSON and Markdown reports show each recommended model's latest result per `cursorbench:<version>`, including the source date, URL and capture time in UTC. The built-in `coding-v1` and `openclaw-repo-review-v1` profiles include a CursorBench selector. `init` preserves existing task-spec files. To use the selector with an older saved profile, copy the selector from `scripts/model-carte --root .model-carte/defaults-preview task-profiles --profile coding-v1 --pretty` into that file. Use an empty preview directory so earlier customizations cannot mask the built-in defaults.

### Source and route checks

Check route and source readiness without printing key values:

```bash
scripts/model-carte source-status --pretty
scripts/model-carte route-health --pretty
scripts/model-carte provider-smoke --all --pretty
scripts/model-carte provider-smoke --all --live --pretty
scripts/model-carte source-doctor --pretty
scripts/model-carte source-fetch --source openrouter-models --dry-run --pretty
scripts/model-carte source-fetch --source artificial-analysis-language-models --dry-run --pretty
scripts/model-carte source-fetch --source huggingface-leaderboards --dry-run --pretty
scripts/model-carte source-refresh --all --dry-run --pretty
scripts/model-carte source-refresh-schedule --pretty
scripts/model-carte source-prune --keep-per-source 14 --pretty
scripts/model-carte eval-plan --pretty
```

The keyed adapters read only environment variables:

- `OPENROUTER_API_KEY` for OpenRouter model catalog and benchmark snapshots.
- `AA_API_KEY` for Artificial Analysis language-model data.
- `HF_TOKEN` optionally for Hugging Face gated datasets; public official benchmark discovery does not require it.

When a required key is absent, `source-fetch` returns a secret-safe `missing_key` JSON result and exits successfully. When the key is present, it writes the raw provider JSON under `.model-carte/sources/`. OpenRouter model snapshots can then be imported into pricing evidence, and benchmark snapshots can be imported into benchmark score evidence, with the `next_commands` value printed by `source-fetch`.

Use `provider-smoke` before source refreshes or live eval work to check endpoint/key readiness without writing snapshots. By default it is a no-network readiness probe. Add `--live` to perform metadata endpoint probes; the command reports row counts and rate-limit headers but does not store response payloads.

Use `route-health` before live eval work to inspect model route readiness and LiteLLM/runtime alias wiring. It reports runnable groups, missing-key groups, route-discovery gaps, and action hints without printing credential values. LiteLLM alias presence is diagnostic only and is not used as recommendation fit-score input.

For regular local refreshes, `source-refresh --all` loads the local `model-carte` credential profile by default, fetches ready sources, and runs known local imports. It reports only env-var names and profile presence, never key values. For Artificial Analysis, a complete snapshot for the UTC day avoids another request. If a prior import was interrupted, refresh finishes it locally. Use `--force` to fetch a new copy. [Read the snapshot and ranking recovery guide](docs/snapshot-recovery.md).

Use `source-doctor` before refreshing to inspect local snapshot freshness without making network requests. It reports latest snapshot paths, parsed capture age, stale/missing sources, missing-key blockers, and the Artificial Analysis same-day quota guard.

Use `source-prune` to inspect retention candidates for ignored local snapshots. It is a dry-run unless `--apply` is passed:

```bash
scripts/model-carte source-prune --keep-per-source 14 --pretty
```

For a manual daily refresh lane, run:

```bash
scripts/model-carte-refresh-daily --dry-run
```

The helper runs `source-doctor`, `source-refresh --all`, and `source-prune`. Retention deletion still requires `--apply-prune`.

For a scheduler-safe lane, first inspect the install-free plan, then run the wrapper in dry-run mode:

```bash
scripts/model-carte source-refresh-schedule --pretty
scripts/model-carte-refresh-scheduled --dry-run
```

`source-refresh-schedule` prints an example cron command but does not install it. `model-carte-refresh-scheduled` uses a local lock under `.model-carte/`, writes per-stage JSON under `.model-carte/refresh-runs/`, and defaults to dry-run. Use `--live` only when the source profile and quotas are ready. Retention deletion still requires `--apply-prune`.

Overlapping refreshes return `locked`. After an interruption, retry once the active stage has exited. The empty `source-refresh.flock` file stays in place between runs. A manually created or legacy `source-refresh.lock` directory keeps refreshes paused until its owner clears it.

Create and validate an offline eval template before any live model calls:

```bash
scripts/model-carte eval-plan --task paper-classification-v1 --pretty
scripts/model-carte eval-plan --task image-cleanup-inpainting-v1 --pretty
scripts/model-carte eval-validate --cases .model-carte/evals/paper-classification-v1/cases.template.jsonl --pretty
```

Run a local evaluator command once per sanitized case:

```bash
scripts/model-carte eval-run \
  --cases .model-carte/evals/paper-classification-v1/cases.template.jsonl \
  --command 'python path/to/local_evaluator.py' \
  --pretty
```

The generated cases are synthetic placeholders. Replace them with sanitized local task cases outside Git before running real local evals. For image cleanup/inpainting, keep real image inputs, masks, expected edits, and score sheets in ignored local artifacts; committed task metadata should use generic local-evaluation wording. `eval-run` passes one case JSON object on stdin per invocation, filters key-like environment variables by default, and writes per-case stdout/stderr under ignored local eval artifacts.

Preview the sample evaluation without recording its synthetic scores. To import
real evidence, use your own [sanitized aggregate](docs/evaluation-evidence.md)
and source reference, check the preview, then remove `--dry-run`.

```bash
scripts/model-carte eval-import \
  --dry-run \
  --file tests/fixtures/openclaw_eval_results/openclaw-policy-eval-results.json \
  --source-url tests/fixtures/openclaw_eval_results/openclaw-policy-eval-results.json \
  --pretty
```

The eval-result schema is intentionally small: profile id, eval id, matched model id, aggregate numeric metrics, case counts, and notes. The committed contract lives at `docs/schemas/openclaw-eval-results.schema.json`. Import files must declare `schema_version: model-carte.openclaw-eval-results.v1`, `sanitized: true`, `no_provider_calls: true`, and `advisory_only: true`. Raw prompts, messages, outputs, provider payloads, credentials, and private corpora are rejected and must stay outside Git. Imported local eval metrics are used as the highest-priority fit-score evidence for the matching task profile; they do not change OpenClaw, LiteLLM, Gateway, provider routes, schedulers, or credentials.

Use score controls when you want a different advisory ranking emphasis without editing the task spec file:

```bash
scripts/model-carte recommend --score-profile budget --weight quality=0.2 --max-input-price 1.0 --pretty
```

Supported score profiles are `default`, `quality`, `budget`, and `speed`. Repeated `--weight key=value` overrides accept `quality`, `cost`, `speed`, and `capability`. Reports include the normalized score policy used for the recorded run.

List built-in task families and their benchmark selectors:

```bash
scripts/model-carte task-profiles --pretty
scripts/model-carte task-profiles --profile tool-use-v1 --pretty
```

Use `recommend --task <profile-id>` for a seeded profile or `--task path/to/spec.json` for a custom one.
The [task and candidate catalog](docs/task-catalog.md) lists the operational profiles and explains which
model identities are available only for evidence collection. The OpenClaw export covers the main
agent, tool agent, cheap subagents, repository review, document extraction, paper classification,
risky-action verification, translation and screenshot review.

Export an OpenClaw-consumable advisory policy bundle from those profiles:

```bash
scripts/model-carte openclaw-policy --pretty
scripts/model-carte openclaw-policy \
  --profile openclaw-repo-review-v1 \
  --profile openclaw-risky-action-verifier-v1 \
  --output .model-carte/openclaw-policy.json \
  --pretty
```

The policy export is machine-readable JSON for OpenClaw-side planning. It
includes top candidates, route-readiness groups, hard-gate exclusions, evidence
gaps, local eval summaries when imported, and first-test order. It is still advisory-only: it does not write
OpenClaw, LiteLLM, Gateway, provider routes, registry runs, schedulers, or
credentials, and it performs no provider calls.

Check the file you just exported before sharing it with another tool.

```bash
scripts/model-carte policy-lint \
  --file .model-carte/openclaw-policy.json \
  --pretty
```

`policy-lint` validates the advisory schema, required guardrails, explicit
no-live-write flags, profile/task-policy consistency, local-eval evidence
sections, and obvious private/provider payload fields. Missing local eval
scores are warnings by default, or blockers with `--require-local-eval`.

The seeded embeddings/retrieval shortlist covers the current embedding baseline and the candidates the evaluation should compare before changing runtime retrieval defaults: Gemini Embedding 001, Mistral Embed, Codestral Embed, OpenAI `text-embedding-3-small` and `text-embedding-3-large`, Voyage 4 Lite / 4 / 4 Large, Qwen `text-embedding-v4`, Cohere Embed v4, and Jina Embeddings v4. Local/self-hosted embeddings are intentionally not in this shortlist because the current runtime does not have dedicated local embedding compute for that path.

The seeded image cleanup/inpainting shortlist covers API-hosted routes only: OpenAI GPT Image, Google Gemini/Nano Banana image editing, FLUX Kontext, Stability, Qwen Image Edit, ByteDance SeedEdit, Tencent HunyuanImage, Kling/Kolors, Bria, Recraft, Photoroom, Clipdrop, and Ideogram. Local ComfyUI/Stable Diffusion/LaMa paths are intentionally out of scope unless a dedicated GPU host becomes available.

## Current Scope

- Seed a benchmark-informed model registry.
- Store task profiles and recommendation runs locally in SQLite.
- Produce secret-safe readiness diagnostics.
- Produce Markdown advisory reports.
- Keep route readiness separate from fit ranking.
- Model multiple route layers per candidate, including local LiteLLM aliases, direct provider routes, OpenRouter routes, self-host candidates, and benchmark-only placeholders.
- Store dated pricing snapshots with source URL, capture timestamp, currency/unit, promo flag, promo expiry, regular/post-promo price fields, and image-native price metadata when available.
- Store normalized benchmark scores from OpenRouter benchmark aggregates, Artificial Analysis language-model snapshots, and structured image-editing benchmark snapshots.
- Seed task-family profiles with benchmark selectors for coding, long-context research, tool use, OCR/docs, summarization, translation, embeddings/retrieval, image cleanup/inpainting, and adjudication.
- Seed OpenClaw-specific task profiles for repository review, OCR/document extraction, paper classification, cheap subagents, risky-action verification, translation, and UI screenshot review.
- Lint OpenClaw advisory policy bundles locally before downstream policy diff or importer surfaces consume them.
- Match provider/source aliases for the tracked GPT, Claude, Gemini, Qwen, GLM, DeepSeek, Mistral, Kimi, MiniMax, FLUX, Stability, SeedEdit, Hunyuan, Kling/Kolors, Bria, Recraft, Photoroom, Clipdrop, and Ideogram families.
- Seed embedding/retrieval candidates across Gemini, Mistral/Codestral, OpenAI, Voyage, Qwen/DashScope, Cohere, and Jina for sandbox memory retrieval evals.
- Seed API-only image-editing candidates for cleanup/inpainting evals while keeping local image cases out of Git.
- Include latest normalized benchmark evidence in recommendation JSON and Markdown reports.
- Include the active task profile and benchmark selector metadata in recommendation JSON and Markdown reports.
- Export OpenClaw advisory routing policy bundles from the OpenClaw-specific profiles without live route writes.
- Render recommendation reports with an action brief for first tests, budget candidates, premium judges, open-weight watchlist, and evidence gaps.
- Warn in reports when a recommendation depends on temporary/promotional pricing or when dated pricing coverage is missing.
- Report and fetch source snapshots for OpenRouter, Artificial Analysis, and Hugging Face without storing key values.
- Run secret-safe provider smoke probes without writing snapshots or printing key values.
- Inspect local source snapshot freshness without fetching or printing key values.
- Refresh all configured sources from the local `model-carte` credential profile with same-day Artificial Analysis quota protection.
- Plan and run scheduler-safe source refreshes with lock and per-run artifacts, while leaving scheduler installation external.
- Prune old ignored source snapshots only when explicitly applying retention.
- Generate and validate a synthetic offline eval-plan template without provider calls.
- Execute local eval commands against sanitized JSONL cases without provider calls from the runner.
- Import sanitized aggregate local eval results for task profiles and use them as advisory fit-score evidence.
- Override advisory score profile, weights, and price constraints per recommendation run.
- Hard-gate required task capabilities before ranking so missing required capabilities make a model ineligible rather than merely lower-scored.

Route metadata may contain route names, alias names, env-var names, SecretRef/profile hints, pricing-source URLs, and promo dates. It must not contain API-key values or local env-file paths.

## Project Workflow

Development targets `dev` first. Stable releases are promoted separately from `dev` to `main` and tagged only after the promotion lands. See [docs/release-policy.md](docs/release-policy.md).

External-layer boundaries are captured in [docs/adr/](docs/adr/): the package remains advisory, source refresh stays evidence-based, and live route/eval integration remains explicit.

## License

Model a la Carte is licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).

## Not Yet In Scope

- Automatic routing.
- Paid benchmark/API calls.
- External writes without explicit approval.
