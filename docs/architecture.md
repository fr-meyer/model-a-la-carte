# Architecture

Model a la Carte is a package-level project. runtime state and project-surface state stay outside this repository.

The external-layer boundaries are formalized in [Architecture Decision Records](adr/README.md). ADR-001 keeps the package advisory, ADR-002 keeps source refresh evidence-based, and ADR-003 keeps route and eval integration external.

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

The first import layer is offline and file-based. Supported source families are `llm-prices`, `genai-prices`, LiteLLM pricing JSON, OpenRouter model/pricing JSON, and official-provider JSON records.

`source-fetch` adds a narrow live snapshot lane for sources that expose JSON APIs. It stores raw source responses under `.model-carte/sources/` and leaves normalization to explicit follow-up commands such as `pricing-import`. This keeps live network access, raw evidence capture, and registry mutation as separate steps.

`provider-smoke` is the non-writing provider reachability lane. In default mode it reports key/header readiness without network calls. With `--live`, it performs metadata endpoint probes and reports only status, row counts, and safe response headers. It never writes source snapshots or prints credential values.

`route-health` is the non-writing route-readiness lane. It reads local route metadata, optional LiteLLM alias configuration, runtime model refs, and SecretRef path hints to group models into runnable, missing-key, missing-route, and route-discovery states. It reports route names, alias names, env-var names, and action hints only. LiteLLM/runtime wiring is diagnostic evidence and is not used as fit-score input.

Pricing snapshots and benchmark snapshots can be used as fit-score input when present. The recommendation output records the component source so seed priors, pricing evidence, benchmark priors, and local eval evidence remain distinguishable.

Recommendation scoring starts with required-capability eligibility. A model that
does not declare every required capability for the active task profile is
reported as hard-gated ineligible and is not inserted into the ranked
recommendation set. Preferred capabilities, task weights, pricing constraints,
and evidence-adjusted score inputs apply only after that eligibility gate.
`recommend --score-profile`, repeated `--weight key=value`, and max price
constraint overrides alter only the recorded advisory run. They do not change
live routing defaults or provider credentials, and reports render the normalized
score policy for auditability.

`openclaw-policy` composes the OpenClaw-specific task profiles into a
machine-readable advisory bundle. The bundle is intended for OpenClaw planning
surfaces and future import experiments, not direct runtime mutation. It includes
profile summaries, top candidates, route-readiness groups, hard-gate
exclusions, pricing/benchmark/local-eval gaps, local eval summaries when
imported, and first-test order. The command performs no provider calls, writes
no recommendation runs, and sets explicit write flags to false for OpenClaw,
LiteLLM, Gateway, provider routes, and schedulers unless the caller only writes
the JSON policy file requested by `--output`.

`policy-lint` validates one of those advisory bundles before another local
surface consumes it. It checks the schema version, advisory/no-provider-call
guardrails, explicit live-write flags, profile/task-policy consistency,
local-eval evidence sections, and obvious private/provider payload fields. It
does not read credentials, call providers, or write OpenClaw runtime state.
Missing local eval metrics are warnings by default because an advisory bundle
can still be useful for planning while showing exactly which profile gaps
remain; `--require-local-eval` can make those gaps blocking for stricter import
lanes.

## runtime Surfaces

- `.speculoos/` is the repo-canonical workflow metadata.
- GitHub writes should go through Mergeguez after explicit approval.
- The local cockpit is cockpit/status UI owned by workflow, not by this package.

## Data Boundaries

Private model outputs, API keys, raw runtime state, and unsanitized evaluation corpora do not belong in this repo. Promote only sanitized fixtures or summaries deliberately.

Eval harness artifacts live under `.model-carte/evals/` by default. `eval-plan` writes synthetic templates, `eval-validate` checks JSONL shape, and `eval-run` invokes a local evaluator command once per case with the case JSON on stdin. These commands do not call providers themselves. `eval-run` filters key-like environment variables by default and writes per-case stdout/stderr only to ignored local artifacts. Real task cases and outputs should be sanitized local artifacts unless a fixture is deliberately safe for Git.

`eval-import` is the offline aggregate-evidence lane for OpenClaw task profiles.
It accepts the `model-carte.openclaw-eval-results.v1` JSON shape: sanitized
profile ids, eval ids, matched model ids, aggregate numeric metrics, case
counts, and notes. The command rejects obvious raw prompt/message/output and
credential fields, requires `sanitized`, `no_provider_calls`, and
`advisory_only` to be true, and writes only local eval result tables. It never
writes OpenClaw, LiteLLM, Gateway, provider routes, schedulers, or credentials.
When present for a task profile, local eval metrics take precedence over public
benchmark priors for the advisory quality score and are surfaced separately in
recommendation JSON, Markdown reports, and OpenClaw policy bundles.

Route-layer metadata is allowed to name execution surfaces such as `litellm/openkb-qwen`, `litellm/gemini-flash`, provider route IDs, env-var names, and SecretRef/profile hints. It must never store or print the underlying key values or local env-file paths.

Route-health reports may read local runtime and LiteLLM config files to verify alias wiring, but they must remain advisory and secret-safe. They can say that an alias or model ref exists; they cannot print credential values, mutate config, or update live routing defaults.

Pricing metadata may name public source URLs and env-var names, but must not store API-key values, signed URLs, private local paths, provider cookies, or raw authenticated responses.

Benchmark metadata may store normalized source identifiers, public source URLs, metric names, scores, capture timestamps, and compact source notes. It must not store raw authenticated payloads in Git; raw snapshots stay under the ignored `.model-carte/sources/` working directory unless deliberately sanitized as test fixtures.

## Source Adapters

Source adapters are secret-safe descriptors for external model metadata APIs:

- `openrouter-models`: keyed by `OPENROUTER_API_KEY`; captures model catalog and route pricing from OpenRouter.
- `openrouter-benchmarks`: keyed by `OPENROUTER_API_KEY`; captures OpenRouter benchmark aggregates.
- `artificial-analysis-language-models`: keyed by `AA_API_KEY`; captures Artificial Analysis free-tier language-model data.
- `huggingface-official-benchmarks`: public official benchmark discovery; `HF_TOKEN` is optional for gated dataset access.

`source-status` and `source-fetch --dry-run` report only env-var names, endpoints, docs URLs, request header names, and planned output paths. They never print token values. If a required key is missing, `source-fetch` reports `missing_key` with exit code 0 so automation can distinguish configuration gaps from command failures.

`source-doctor` is a no-network freshness audit over `.model-carte/sources/`. It parses source snapshot timestamps from canonical filenames, reports fresh/stale/missing status, identifies missing-key blockers, and flags whether Artificial Analysis would be skipped by the same-day free-tier quota guard.

`source-prune` is a local retention helper for ignored raw source snapshots. It reports prune candidates by source and keeps deletion opt-in through `--apply`; the daily refresh helper leaves pruning in dry-run mode unless `--apply-prune` is explicitly passed.

`source-fetch` prints import follow-up commands where a source has a known local normalizer:

- OpenRouter model catalog snapshots feed `pricing-import --source-type openrouter`.
- OpenRouter benchmark aggregate snapshots feed `benchmark-import --source-type openrouter-benchmarks`.
- Artificial Analysis language-model snapshots feed `benchmark-import --source-type artificial-analysis-language-models`.

Benchmark imports are intentionally conservative. They only write scores for source rows that match a known local model profile through route/name aliases; unmatched provider-catalog rows are reported but skipped. Recommendation runs attach the latest normalized benchmark rows per model as advisory evidence, and Markdown reports surface compact benchmark summaries next to route and pricing evidence. Reports also derive a compact action brief from existing rationale fields so first-test order, budget candidates, premium judges, open-weight candidates, and evidence gaps are visible before the detailed ranking table. Benchmark scores can adjust fit-score components when local eval evidence is absent.

`source-refresh` is the orchestration layer for local refresh runs. It can load the local `model-carte` credential profile into process-local env vars, fetch all ready adapters, and invoke the same pricing/benchmark import paths used by manual commands. Its output reports only profile presence, env-var names, request header names, row counts, paths, and import summaries. To protect the Artificial Analysis free tier, it skips a second same-day `artificial-analysis-language-models` fetch unless `--force` is supplied.

`source-refresh-schedule` and `scripts/model-carte-refresh-scheduled` provide the scheduler-safe lane without installing a scheduler. The plan command emits a cron-ready command, lock paths, and artifact paths. The wrapper writes stage outputs plus `summary.json` under `.model-carte/refresh-runs/`, defaults to dry-run, and requires `--live` for network fetches. Retention deletion remains separately guarded by `--apply-prune`.

Scheduled runs use a nonblocking local `flock` on the persistent, empty `source-refresh.flock` file. The shell and its running stage share the descriptor. Once both exit, even after a crash, the next invocation can acquire the lock and reuse the `source-refresh.lock` hard link left by the earlier run. On a normal exit the shell removes that link. A preexisting directory or unrelated file at `source-refresh.lock` still pauses refreshes. The wrapper preserves it and returns `locked`. Review any leftover directory from an older version manually before removing it.

Model aliases are explicit source-matching hints for known families rather than automatic catalog expansion. They normalize naming variants such as dotted versus dashed version numbers, provider prefixes, and dated benchmark permaslugs for the tracked GPT, Claude, Gemini, Qwen, GLM, DeepSeek, Mistral, Kimi, and MiniMax profiles.
