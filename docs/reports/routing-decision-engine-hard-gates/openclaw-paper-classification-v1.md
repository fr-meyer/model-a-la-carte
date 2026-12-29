# Model a la Carte Report - pr-032-openclaw-paper-classification-v1

- Task: OpenClaw paper classification
- Task ID: `openclaw-paper-classification-v1`
- Created: 2026-07-11T09:06:51+00:00
- Status: advisory
- Notes: PR-032 local advisory recommendation; no live provider calls.
- Score profile: `default`
- Hard gate: `required_capabilities`; eligible `10`; ineligible `34`

This is an advisory benchmark-prior recommendation. It does not replace a local task eval.

## Score Policy

- Profile: `default`
- Normalized weights: capability 0.14, cost 0.24, quality 0.52, speed 0.1
- Evidence-adjusted inputs: none used for this run
- Constraint overrides: none

## Task Benchmark Selectors

- `Artificial Analysis language models` (artificial_analysis_intelligence_index): general reasoning prior.
- `LongBench / long-context QA` (qa_accuracy, retrieval_accuracy): long-document evidence prior.
- `local eval` (label_accuracy, evidence_grounding, taxonomy_fit): highest-weight taxonomy evidence.

## Recommendation Brief

### Try First

- #1 `GLM-5.2 max` (frontier_reader, needs_key): benchmark missing; pricing missing.
- #2 `Nex-N2-Pro` (agentic_tool_coder, needs_key): benchmark missing; pricing missing.
- #3 `Gemini 3.5 Flash` (balanced_reader, runnable_now): benchmark missing; pricing missing.
- #4 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.
- #5 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.

### Budget / Cheap Extraction Candidates

- #2 `Nex-N2-Pro` (agentic_tool_coder, needs_key): benchmark missing; pricing missing.
- #4 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.
- #5 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.
- #7 `MiMo-V2.5-Pro` (low_cost_reader, needs_key): benchmark missing; pricing missing.

### Premium Judge Candidates

- #8 `GPT-5.5 high` (premium_judge, needs_key): benchmark missing; pricing missing.

### Open-Weight Watchlist

- #1 `GLM-5.2 max` (frontier_reader, needs_key): benchmark missing; pricing missing.

### Evidence Gaps

- `GLM-5.2 max`: pricing; benchmarks
- `Nex-N2-Pro`: pricing; benchmarks
- `Gemini 3.5 Flash`: pricing; benchmarks
- `Qwen3.7 Max`: pricing; benchmarks
- `Mistral Medium 3.5`: pricing; benchmarks
- `Kimi K2.6`: pricing; benchmarks
- `MiMo-V2.5-Pro`: pricing; benchmarks
- `GPT-5.5 high`: pricing; benchmarks

### Hard Gate Exclusions

- `DeepSeek V4 Flash Max` (deepseek, cheap_extractor): missing document_reasoning.
- `DeepSeek V4 Pro Max` (deepseek, low_cost_reader): missing document_reasoning.
- `GPT-5.4 mini xhigh` (openai, cheap_extractor): missing document_reasoning.
- `Gemini 3.1 Flash-Lite` (google, cheap_extractor): missing document_reasoning.
- `MiniMax-M3` (minimax, low_cost_reader): missing document_reasoning.
- `Qwen3.7 Plus` (dashscope, cheap_extractor): missing document_reasoning.
- `Bria Fibo Edit` (bria, image_cleanup_specialist): missing document_reasoning, structured_json.
- `ByteDance SeedEdit 3.0` (bytedance, image_editor): missing document_reasoning, structured_json.
- `Clipdrop Text Removal / Cleanup` (clipdrop, image_cleanup_specialist): missing document_reasoning, structured_json.
- `Codestral Embed 2505` (mistral, embedding_retriever): missing document_reasoning, structured_json.
- `Cohere Embed v4` (cohere, embedding_retriever): missing document_reasoning, structured_json.
- `FLUX.1 Kontext Max` (bfl, image_editor): missing document_reasoning, structured_json.
- `FLUX.1 Kontext Pro` (bfl, image_editor): missing document_reasoning, structured_json.
- `GPT Image 2 Edit` (openai, image_editor): missing document_reasoning, structured_json.
- `Gemini Embedding 001` (google, embedding_retriever): missing document_reasoning, structured_json.
- `HunyuanImage 3.0 Instruct` (tencent, image_editor): missing document_reasoning, structured_json.
- `Ideogram Instructional Edit` (ideogram, image_editor): missing document_reasoning, structured_json.
- `Jina Embeddings v4` (jina, embedding_retriever): missing document_reasoning, structured_json.
- `Kling / Kolors Inpainting` (kuaishou, image_cleanup_specialist): missing document_reasoning, structured_json.
- `Mistral Embed` (mistral, embedding_retriever): missing document_reasoning, structured_json.
- `Nano Banana / Gemini 2.5 Flash Image` (google, image_editor): missing document_reasoning, structured_json.
- `Nano Banana 2 / Gemini 3.1 Flash Image` (google, image_editor): missing document_reasoning, structured_json.
- `Nano Banana Pro / Gemini 3 Pro Image` (google, image_editor): missing document_reasoning, structured_json.
- `OpenAI text-embedding-3-large` (openai, embedding_retriever): missing document_reasoning, structured_json.
- `OpenAI text-embedding-3-small` (openai, embedding_retriever): missing document_reasoning, structured_json.
- `Photoroom Image Editing API` (photoroom, image_cleanup_specialist): missing document_reasoning, structured_json.
- `Qwen Image Edit Max` (dashscope, image_editor): missing document_reasoning, structured_json.
- `Qwen Image Edit Plus` (dashscope, image_editor): missing document_reasoning, structured_json.
- `Qwen text-embedding-v4` (dashscope, embedding_retriever): missing document_reasoning, structured_json.
- `Recraft V4 Image Edit` (recraft, image_editor): missing document_reasoning, structured_json.
- `Stability Stable Image Edit` (stability, image_cleanup_specialist): missing document_reasoning, structured_json.
- `Voyage 4` (voyage, embedding_retriever): missing document_reasoning, structured_json.
- `Voyage 4 Large` (voyage, embedding_retriever): missing document_reasoning, structured_json.
- `Voyage 4 Lite` (voyage, embedding_retriever): missing document_reasoning, structured_json.

## Route Readiness

- **Runnable Now:** Gemini 3.5 Flash, Qwen3.7 Max
- **Needs Key:** GLM-5.2 max, Nex-N2-Pro, Mistral Medium 3.5, Kimi K2.6, MiMo-V2.5-Pro, GPT-5.5 high

## Promotion / Price Warnings

- `GLM-5.2 max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `GPT-5.5 high` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Gemini 3.5 Flash` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Kimi K2.6` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `MiMo-V2.5-Pro` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Mistral Medium 3.5` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Nex-N2-Pro` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Qwen3.7 Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `openrouter/nex-agi/nex-n2-pro:free` promo/temporary pricing should be rechecked after `2026-06-22`.

## Pricing Snapshot Coverage


- Missing dated pricing snapshots: GLM-5.2 max, Nex-N2-Pro, Gemini 3.5 Flash, Qwen3.7 Max, Mistral Medium 3.5, Kimi K2.6, MiMo-V2.5-Pro, GPT-5.5 high

## Benchmark Evidence


- Missing normalized benchmark scores: GLM-5.2 max, Nex-N2-Pro, Gemini 3.5 Flash, Qwen3.7 Max, Mistral Medium 3.5, Kimi K2.6, MiMo-V2.5-Pro, GPT-5.5 high

## Best Fit Ranking

| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |
|---:|---|---|---|---:|---|---|---|---|---|
| 1 | GLM-5.2 max | zai | frontier_reader | 88.000 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 88; cost 86; speed 76; hits long_context, multilingual; Best open-weight/current AA signal in the June 19 report, but no direct provider key is wired yet. |
| 2 | Nex-N2-Pro | openrouter | agentic_tool_coder | 87.480 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 84; cost 100; speed 58; hits long_context, low_cost; Official Nex page links OpenRouter; route nex-agi/nex-n2-pro:free has 262K context, reasoning, function calling, structured outputs, and free pricing flagged by OpenRouter as temporary through 2026-06-22. |
| 3 | Gemini 3.5 Flash | google | balanced_reader | 85.000 | `local_litellm_alias: litellm/gemini-flash (ready)` | `missing` | `benchmark missing` | `env:GEMINI_API_KEY` | quality 86; cost 72; speed 90; hits long_context, multilingual; Strong value candidate from AA/Arena/Terminal-Bench; local route-health sees litellm/gemini-flash runnable and Google docs position Gemini 3.5 Flash for agentic/coding loops. |
| 4 | Qwen3.7 Max | dashscope | frontier_reader | 83.080 | `local_litellm_alias: litellm/openkb-qwen (ready)` | `missing` | `benchmark missing` | `missing` | quality 83; cost 78; speed 72; hits long_context, low_cost, multilingual; Prefer the local LiteLLM alias openkb-qwen for execution. |
| 5 | Mistral Medium 3.5 | mistral | balanced_reader | 82.280 | `needs_key` | `missing` | `benchmark missing` | `secretref:local-private` | quality 80; cost 82; speed 70; hits long_context, low_cost, multilingual; Mistral benchmark/pricing profile added for source matching; local route readiness should be verified before live task evals. |
| 6 | Kimi K2.6 | moonshot | frontier_reader | 82.200 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 84; cost 78; speed 58; hits long_context, multilingual; Moonshot Kimi profile added for benchmark/pricing source matching; direct route remains unverified. |
| 7 | MiMo-V2.5-Pro | xiaomi | low_cost_reader | 79.620 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 75; cost 88; speed 55; hits long_context, low_cost, multilingual; Official Xiaomi MiMo API uses MIMO_API_KEY with OpenAI/Anthropic-compatible endpoints; OpenRouter route is xiaomi/mimo-v2.5-pro. Direct key missing. |
| 8 | GPT-5.5 high | openai | premium_judge | 76.040 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 92; cost 40; speed 46; hits judge, long_context, multilingual; Premium OpenAI adjudicator candidate; requires a direct OpenAI API key. Interactive account auth is not the same as an API key for this harness. |

## Next Use

- Use this report to pick live smoke-test order, not final production routing.
- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.
- Treat missing credentials as integration blockers, not model-quality evidence.
