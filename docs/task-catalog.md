# Task and candidate catalog

Run `scripts/model-carte init` to seed the registry and create missing task files.
Existing task files are preserved. Use `scripts/model-carte task-profiles --pretty` to
inspect each profile’s capabilities, weights, price constraints and benchmark selectors.
Price constraints inform advisory scoring. They do not enforce a spending limit on a provider.

## Choosing a task

| Task | Profile |
| --- | --- |
| Sustain a long conversation with memory and tools | `openclaw-main-agent-v1` |
| Run bounded background extraction or triage | `openclaw-cheap-subagent-v1` |
| Orchestrate tools and recover from errors | `openclaw-tool-agent-v1` |
| Implement a change and check the patch | `repo-coding-v1` |
| Review a diff for regressions | `repo-review-v1` |
| Check claims and citations against sources | `adjudication-factual-v1` |
| Identify actions that require human review | `adjudication-risky-action-v1` |
| Review sanitized action sequences offline | `trajectory-verifier-v1` |
| Extract document fields, tables and provenance | `ocr-doc-extraction-v1` |
| Classify a paper after extracting its evidence | `paper-classification-v2` |
| Inspect a screenshot for layout and text defects | `vision-ui-screenshot-v1` |
| Evaluate image cleanup and inpainting | `image-editing-v1` |
| Localize administrative or hospitality text | `translation-localization-v1` |
| Prepare a source-grounded briefing | `summarization-briefing-v1` |

Use the exact profile ID when importing local evaluation results. Each task
retains its own evidence even where benchmark selectors and budgets are shared.
Use [curated benchmark snapshots](curated-benchmarks.md) for offline,
version-specific comparisons alongside local evaluations.

```bash
scripts/model-carte recommend --task openclaw-main-agent-v1 --pretty
scripts/model-carte report openclaw-main-agent-v1
scripts/model-carte route-health --pretty
```

## Unverified candidates

The `benchmark_only` group includes Claude Sonnet 5, MiMo V2.5, Grok Build 0.1,
Kimi K2.7 Code, Step 3.7 Flash, Tencent Hy3 Preview, the dated Qwen3.7 Max
2026-06-08 snapshot, and the OpenAI references `gpt-6.1-sol`, `gpt-6-sol` and
`gpt-5.6-sol`. The dated Qwen snapshot and the moving alias have separate IDs
so their pricing and benchmark evidence stay separate.

These identities accept evidence imports. They have no seeded capabilities,
prices or executable routes. A provider key by itself cannot promote them.
Recommendations list them as unverified exclusions with a null diagnostic score.
The legacy SQLite prior columns require numbers, so the registry reserves
`-1` for these unscored rows and excludes them before calculating fit.
