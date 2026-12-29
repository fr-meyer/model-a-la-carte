# Model a la Carte Report - pr-032-openclaw-cheap-subagent-v1

- Task: OpenClaw cheap subagent
- Task ID: `openclaw-cheap-subagent-v1`
- Created: 2026-07-11T09:06:51+00:00
- Status: advisory
- Notes: PR-032 local advisory recommendation; no live provider calls.
- Score profile: `default`
- Hard gate: `required_capabilities`; eligible `8`; ineligible `36`

This is an advisory benchmark-prior recommendation. It does not replace a local task eval.

## Score Policy

- Profile: `default`
- Normalized weights: capability 0.12, cost 0.42, quality 0.3, speed 0.16
- Evidence-adjusted inputs: none used for this run
- Constraint overrides: none

## Task Benchmark Selectors

- `Artificial Analysis price/performance` (quality_per_dollar): budget prior.
- `local eval` (schema_validity, useful_hits_per_cost, retry_rate): highest-weight cheap subagent evidence.

## Recommendation Brief

### Try First

- #1 `Nex-N2-Pro` (agentic_tool_coder, needs_key): benchmark missing; pricing missing.
- #2 `DeepSeek V4 Flash Max` (cheap_extractor, needs_key): benchmark missing; pricing missing.
- #3 `DeepSeek V4 Pro Max` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #4 `MiniMax-M3` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #5 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.

### Budget / Cheap Extraction Candidates

- #1 `Nex-N2-Pro` (agentic_tool_coder, needs_key): benchmark missing; pricing missing.
- #2 `DeepSeek V4 Flash Max` (cheap_extractor, needs_key): benchmark missing; pricing missing.
- #3 `DeepSeek V4 Pro Max` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #4 `MiniMax-M3` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #5 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.
- #6 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.
- #7 `Qwen3.7 Plus` (cheap_extractor, needs_key): benchmark missing; pricing missing.
- #8 `MiMo-V2.5-Pro` (low_cost_reader, needs_key): benchmark missing; pricing missing.

### Premium Judge Candidates

- No premium judge candidate is in this recommendation set.

### Open-Weight Watchlist

- No open-weight candidate is in this recommendation set.

### Evidence Gaps

- `Nex-N2-Pro`: pricing; benchmarks
- `DeepSeek V4 Flash Max`: pricing; benchmarks
- `DeepSeek V4 Pro Max`: pricing; benchmarks
- `MiniMax-M3`: pricing; benchmarks
- `Mistral Medium 3.5`: pricing; benchmarks
- `Qwen3.7 Max`: pricing; benchmarks
- `Qwen3.7 Plus`: pricing; benchmarks
- `MiMo-V2.5-Pro`: pricing; benchmarks

### Hard Gate Exclusions

- `Claude Opus 4.8 max` (anthropic, premium_judge): missing low_cost.
- `Claude Sonnet 4.6 max` (anthropic, balanced_reader): missing low_cost.
- `GLM-5.2 max` (zai, frontier_reader): missing low_cost.
- `GPT-5.4 mini xhigh` (openai, cheap_extractor): missing low_cost.
- `GPT-5.5 high` (openai, premium_judge): missing low_cost.
- `Gemini 3.1 Flash-Lite` (google, cheap_extractor): missing low_cost.
- `Gemini 3.5 Flash` (google, balanced_reader): missing low_cost.
- `Kimi K2.6` (moonshot, frontier_reader): missing low_cost.
- `Bria Fibo Edit` (bria, image_cleanup_specialist): missing low_cost, structured_json.
- `ByteDance SeedEdit 3.0` (bytedance, image_editor): missing low_cost, structured_json.
- `Cohere Embed v4` (cohere, embedding_retriever): missing low_cost, structured_json.
- `FLUX.1 Kontext Max` (bfl, image_editor): missing low_cost, structured_json.
- `FLUX.1 Kontext Pro` (bfl, image_editor): missing low_cost, structured_json.
- `GPT Image 2 Edit` (openai, image_editor): missing low_cost, structured_json.
- `HunyuanImage 3.0 Instruct` (tencent, image_editor): missing low_cost, structured_json.
- `Ideogram Instructional Edit` (ideogram, image_editor): missing low_cost, structured_json.
- `Kling / Kolors Inpainting` (kuaishou, image_cleanup_specialist): missing low_cost, structured_json.
- `Nano Banana Pro / Gemini 3 Pro Image` (google, image_editor): missing low_cost, structured_json.
- `OpenAI text-embedding-3-large` (openai, embedding_retriever): missing low_cost, structured_json.
- `Photoroom Image Editing API` (photoroom, image_cleanup_specialist): missing low_cost, structured_json.
- `Qwen Image Edit Max` (dashscope, image_editor): missing low_cost, structured_json.
- `Recraft V4 Image Edit` (recraft, image_editor): missing low_cost, structured_json.
- `Stability Stable Image Edit` (stability, image_cleanup_specialist): missing low_cost, structured_json.
- `Voyage 4 Large` (voyage, embedding_retriever): missing low_cost, structured_json.
- `Clipdrop Text Removal / Cleanup` (clipdrop, image_cleanup_specialist): missing structured_json.
- `Codestral Embed 2505` (mistral, embedding_retriever): missing structured_json.
- `Gemini Embedding 001` (google, embedding_retriever): missing structured_json.
- `Jina Embeddings v4` (jina, embedding_retriever): missing structured_json.
- `Mistral Embed` (mistral, embedding_retriever): missing structured_json.
- `Nano Banana / Gemini 2.5 Flash Image` (google, image_editor): missing structured_json.
- `Nano Banana 2 / Gemini 3.1 Flash Image` (google, image_editor): missing structured_json.
- `OpenAI text-embedding-3-small` (openai, embedding_retriever): missing structured_json.
- `Qwen Image Edit Plus` (dashscope, image_editor): missing structured_json.
- `Qwen text-embedding-v4` (dashscope, embedding_retriever): missing structured_json.
- `Voyage 4` (voyage, embedding_retriever): missing structured_json.
- `Voyage 4 Lite` (voyage, embedding_retriever): missing structured_json.

## Route Readiness

- **Runnable Now:** Qwen3.7 Max
- **Needs Key:** Nex-N2-Pro, DeepSeek V4 Flash Max, DeepSeek V4 Pro Max, MiniMax-M3, Mistral Medium 3.5, Qwen3.7 Plus, MiMo-V2.5-Pro

## Promotion / Price Warnings

- `DeepSeek V4 Flash Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `DeepSeek V4 Pro Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `MiMo-V2.5-Pro` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `MiniMax-M3` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Mistral Medium 3.5` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Nex-N2-Pro` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Qwen3.7 Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Qwen3.7 Plus` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `openrouter/nex-agi/nex-n2-pro:free` promo/temporary pricing should be rechecked after `2026-06-22`.

## Pricing Snapshot Coverage


- Missing dated pricing snapshots: Nex-N2-Pro, DeepSeek V4 Flash Max, DeepSeek V4 Pro Max, MiniMax-M3, Mistral Medium 3.5, Qwen3.7 Max, Qwen3.7 Plus, MiMo-V2.5-Pro

## Benchmark Evidence


- Missing normalized benchmark scores: Nex-N2-Pro, DeepSeek V4 Flash Max, DeepSeek V4 Pro Max, MiniMax-M3, Mistral Medium 3.5, Qwen3.7 Max, Qwen3.7 Plus, MiMo-V2.5-Pro

## Best Fit Ranking

| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |
|---:|---|---|---|---:|---|---|---|---|---|
| 1 | Nex-N2-Pro | openrouter | agentic_tool_coder | 88.480 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 84; cost 100; speed 58; hits long_context; Official Nex page links OpenRouter; route nex-agi/nex-n2-pro:free has 262K context, reasoning, function calling, structured outputs, and free pricing flagged by OpenRouter as temporary through 2026-06-22. |
| 2 | DeepSeek V4 Flash Max | deepseek | cheap_extractor | 86.880 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 68; cost 100; speed 78; hits cheap_extraction, long_context, translation; Cheap extractor candidate; requires a direct provider key. |
| 3 | DeepSeek V4 Pro Max | deepseek | low_cost_reader | 86.600 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 78; cost 96; speed 68; hits long_context, translation; Very attractive price/performance; requires a direct provider key. |
| 4 | MiniMax-M3 | minimax | low_cost_reader | 84.500 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 77; cost 94; speed 62; hits long_context, translation; Cheap challenger with good broad benchmark signal; requires a direct provider key. |
| 5 | Mistral Medium 3.5 | mistral | balanced_reader | 81.640 | `needs_key` | `missing` | `benchmark missing` | `secretref:local-private` | quality 80; cost 82; speed 70; hits long_context, translation; Mistral benchmark/pricing profile added for source matching; local route readiness should be verified before live task evals. |
| 6 | Qwen3.7 Max | dashscope | frontier_reader | 81.180 | `local_litellm_alias: litellm/openkb-qwen (ready)` | `missing` | `benchmark missing` | `missing` | quality 83; cost 78; speed 72; hits long_context, translation; Prefer the local LiteLLM alias openkb-qwen for execution. |
| 7 | Qwen3.7 Plus | dashscope | cheap_extractor | 81.140 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 69; cost 94; speed 56; hits cheap_extraction, long_context, translation; Cheap Qwen extractor candidate; direct DashScope/Qwen provider route needs credential wiring. |
| 8 | MiMo-V2.5-Pro | xiaomi | low_cost_reader | 80.260 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 75; cost 88; speed 55; hits long_context, translation; Official Xiaomi MiMo API uses MIMO_API_KEY with OpenAI/Anthropic-compatible endpoints; OpenRouter route is xiaomi/mimo-v2.5-pro. Direct key missing. |

## Next Use

- Use this report to pick live smoke-test order, not final production routing.
- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.
- Treat missing credentials as integration blockers, not model-quality evidence.
