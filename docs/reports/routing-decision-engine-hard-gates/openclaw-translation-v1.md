# Model a la Carte Report - pr-032-openclaw-translation-v1

- Task: OpenClaw translation
- Task ID: `openclaw-translation-v1`
- Created: 2026-07-11T09:06:51+00:00
- Status: advisory
- Notes: PR-032 local advisory recommendation; no live provider calls.
- Score profile: `default`
- Hard gate: `required_capabilities`; eligible `15`; ineligible `29`

This is an advisory benchmark-prior recommendation. It does not replace a local task eval.

## Score Policy

- Profile: `default`
- Normalized weights: capability 0.15, cost 0.26, quality 0.45, speed 0.14
- Evidence-adjusted inputs: none used for this run
- Constraint overrides: none

## Task Benchmark Selectors

- `WMT` (translation_quality): translation prior.
- `FLORES-200` (multilingual_accuracy): multilingual coverage prior.
- `local eval` (meaning_preservation, terminology_accuracy, tone_fit): highest-weight OpenClaw translation evidence.

## Recommendation Brief

### Try First

- #1 `GLM-5.2 max` (frontier_reader, needs_key): benchmark missing; pricing missing.
- #2 `Gemini 3.5 Flash` (balanced_reader, runnable_now): benchmark missing; pricing missing.
- #3 `DeepSeek V4 Pro Max` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #4 `MiniMax-M3` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #5 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.

### Budget / Cheap Extraction Candidates

- #3 `DeepSeek V4 Pro Max` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #4 `MiniMax-M3` (low_cost_reader, needs_key): benchmark missing; pricing missing.
- #5 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.
- #6 `DeepSeek V4 Flash Max` (cheap_extractor, needs_key): benchmark missing; pricing missing.
- #7 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.

### Premium Judge Candidates

- No premium judge candidate is in this recommendation set.

### Open-Weight Watchlist

- #1 `GLM-5.2 max` (frontier_reader, needs_key): benchmark missing; pricing missing.

### Evidence Gaps

- `GLM-5.2 max`: pricing; benchmarks
- `Gemini 3.5 Flash`: pricing; benchmarks
- `DeepSeek V4 Pro Max`: pricing; benchmarks
- `MiniMax-M3`: pricing; benchmarks
- `Qwen3.7 Max`: pricing; benchmarks
- `DeepSeek V4 Flash Max`: pricing; benchmarks
- `Mistral Medium 3.5`: pricing; benchmarks
- `Kimi K2.6`: pricing; benchmarks

### Hard Gate Exclusions

- `Bria Fibo Edit` (bria, image_cleanup_specialist): missing structured_json, translation.
- `ByteDance SeedEdit 3.0` (bytedance, image_editor): missing structured_json, translation.
- `Clipdrop Text Removal / Cleanup` (clipdrop, image_cleanup_specialist): missing structured_json, translation.
- `Codestral Embed 2505` (mistral, embedding_retriever): missing structured_json, translation.
- `Cohere Embed v4` (cohere, embedding_retriever): missing structured_json, translation.
- `FLUX.1 Kontext Max` (bfl, image_editor): missing structured_json, translation.
- `FLUX.1 Kontext Pro` (bfl, image_editor): missing structured_json, translation.
- `GPT Image 2 Edit` (openai, image_editor): missing structured_json, translation.
- `Gemini Embedding 001` (google, embedding_retriever): missing structured_json, translation.
- `HunyuanImage 3.0 Instruct` (tencent, image_editor): missing structured_json, translation.
- `Ideogram Instructional Edit` (ideogram, image_editor): missing structured_json, translation.
- `Jina Embeddings v4` (jina, embedding_retriever): missing structured_json, translation.
- `Kling / Kolors Inpainting` (kuaishou, image_cleanup_specialist): missing structured_json, translation.
- `Mistral Embed` (mistral, embedding_retriever): missing structured_json, translation.
- `Nano Banana / Gemini 2.5 Flash Image` (google, image_editor): missing structured_json, translation.
- `Nano Banana 2 / Gemini 3.1 Flash Image` (google, image_editor): missing structured_json, translation.
- `Nano Banana Pro / Gemini 3 Pro Image` (google, image_editor): missing structured_json, translation.
- `OpenAI text-embedding-3-large` (openai, embedding_retriever): missing structured_json, translation.
- `OpenAI text-embedding-3-small` (openai, embedding_retriever): missing structured_json, translation.
- `Photoroom Image Editing API` (photoroom, image_cleanup_specialist): missing structured_json, translation.
- `Qwen Image Edit Max` (dashscope, image_editor): missing structured_json, translation.
- `Qwen Image Edit Plus` (dashscope, image_editor): missing structured_json, translation.
- `Qwen text-embedding-v4` (dashscope, embedding_retriever): missing structured_json, translation.
- `Recraft V4 Image Edit` (recraft, image_editor): missing structured_json, translation.
- `Stability Stable Image Edit` (stability, image_cleanup_specialist): missing structured_json, translation.
- `Voyage 4` (voyage, embedding_retriever): missing structured_json, translation.
- `Voyage 4 Large` (voyage, embedding_retriever): missing structured_json, translation.
- `Voyage 4 Lite` (voyage, embedding_retriever): missing structured_json, translation.
- `Nex-N2-Pro` (openrouter, agentic_tool_coder): missing translation.

## Route Readiness

- **Runnable Now:** Gemini 3.5 Flash, Qwen3.7 Max
- **Needs Key:** GLM-5.2 max, DeepSeek V4 Pro Max, MiniMax-M3, DeepSeek V4 Flash Max, Mistral Medium 3.5, Kimi K2.6

## Promotion / Price Warnings

- `DeepSeek V4 Flash Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `DeepSeek V4 Pro Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `GLM-5.2 max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Gemini 3.5 Flash` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Kimi K2.6` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `MiniMax-M3` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Mistral Medium 3.5` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Qwen3.7 Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.

## Pricing Snapshot Coverage


- Missing dated pricing snapshots: GLM-5.2 max, Gemini 3.5 Flash, DeepSeek V4 Pro Max, MiniMax-M3, Qwen3.7 Max, DeepSeek V4 Flash Max, Mistral Medium 3.5, Kimi K2.6

## Benchmark Evidence


- Missing normalized benchmark scores: GLM-5.2 max, Gemini 3.5 Flash, DeepSeek V4 Pro Max, MiniMax-M3, Qwen3.7 Max, DeepSeek V4 Flash Max, Mistral Medium 3.5, Kimi K2.6

## Best Fit Ranking

| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |
|---:|---|---|---|---:|---|---|---|---|---|
| 1 | GLM-5.2 max | zai | frontier_reader | 87.600 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 88; cost 86; speed 76; hits document_reasoning, multilingual; Best open-weight/current AA signal in the June 19 report, but no direct provider key is wired yet. |
| 2 | Gemini 3.5 Flash | google | balanced_reader | 85.020 | `local_litellm_alias: litellm/gemini-flash (ready)` | `missing` | `benchmark missing` | `env:GEMINI_API_KEY` | quality 86; cost 72; speed 90; hits document_reasoning, fast, multilingual; Strong value candidate from AA/Arena/Terminal-Bench; local route-health sees litellm/gemini-flash runnable and Google docs position Gemini 3.5 Flash for agentic/coding loops. |
| 3 | DeepSeek V4 Pro Max | deepseek | low_cost_reader | 84.580 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 78; cost 96; speed 68; hits low_cost, multilingual; Very attractive price/performance; requires a direct provider key. |
| 4 | MiniMax-M3 | minimax | low_cost_reader | 82.770 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 77; cost 94; speed 62; hits low_cost, multilingual; Cheap challenger with good broad benchmark signal; requires a direct provider key. |
| 5 | Qwen3.7 Max | dashscope | frontier_reader | 82.710 | `local_litellm_alias: litellm/openkb-qwen (ready)` | `missing` | `benchmark missing` | `missing` | quality 83; cost 78; speed 72; hits document_reasoning, low_cost, multilingual; Prefer the local LiteLLM alias openkb-qwen for execution. |
| 6 | DeepSeek V4 Flash Max | deepseek | cheap_extractor | 82.520 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 68; cost 100; speed 78; hits low_cost, multilingual; Cheap extractor candidate; requires a direct provider key. |
| 7 | Mistral Medium 3.5 | mistral | balanced_reader | 82.120 | `needs_key` | `missing` | `benchmark missing` | `secretref:local-private` | quality 80; cost 82; speed 70; hits document_reasoning, low_cost, multilingual; Mistral benchmark/pricing profile added for source matching; local route readiness should be verified before live task evals. |
| 8 | Kimi K2.6 | moonshot | frontier_reader | 81.200 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 84; cost 78; speed 58; hits document_reasoning, multilingual; Moonshot Kimi profile added for benchmark/pricing source matching; direct route remains unverified. |

## Next Use

- Use this report to pick live smoke-test order, not final production routing.
- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.
- Treat missing credentials as integration blockers, not model-quality evidence.
