# Model a la Carte Report - pr-032-openclaw-ui-screenshot-review-v1

- Task: OpenClaw UI screenshot review
- Task ID: `openclaw-ui-screenshot-review-v1`
- Created: 2026-07-11T09:06:52+00:00
- Status: advisory
- Notes: PR-032 local advisory recommendation; no live provider calls.
- Score profile: `default`
- Hard gate: `required_capabilities`; eligible `5`; ineligible `39`

This is an advisory benchmark-prior recommendation. It does not replace a local task eval.

## Score Policy

- Profile: `default`
- Normalized weights: capability 0.17, cost 0.16, quality 0.57, speed 0.1
- Evidence-adjusted inputs: none used for this run
- Constraint overrides: none

## Task Benchmark Selectors

- `MMMU / visual reasoning` (accuracy): visual reasoning prior.
- `OCRBench` (ocr_accuracy): visible-text prior.
- `local eval` (layout_issue_recall, false_positive_rate, text_readability): highest-weight UI review evidence.

## Recommendation Brief

### Try First

- #1 `Gemini 3.5 Flash` (balanced_reader, runnable_now): benchmark missing; pricing missing.
- #2 `GPT-5.5 high` (premium_judge, needs_key): benchmark missing; pricing missing.
- #3 `Claude Opus 4.8 max` (premium_judge, needs_key): benchmark missing; pricing missing.
- #4 `Gemini 3.1 Flash-Lite` (cheap_extractor, runnable_now): benchmark missing; pricing missing.
- #5 `Claude Sonnet 4.6 max` (balanced_reader, needs_key): benchmark missing; pricing missing.

### Budget / Cheap Extraction Candidates

- #4 `Gemini 3.1 Flash-Lite` (cheap_extractor, runnable_now): benchmark missing; pricing missing.

### Premium Judge Candidates

- #2 `GPT-5.5 high` (premium_judge, needs_key): benchmark missing; pricing missing.
- #3 `Claude Opus 4.8 max` (premium_judge, needs_key): benchmark missing; pricing missing.

### Open-Weight Watchlist

- No open-weight candidate is in this recommendation set.

### Evidence Gaps

- `Gemini 3.5 Flash`: pricing; benchmarks
- `GPT-5.5 high`: pricing; benchmarks
- `Claude Opus 4.8 max`: pricing; benchmarks
- `Gemini 3.1 Flash-Lite`: pricing; benchmarks
- `Claude Sonnet 4.6 max`: pricing; benchmarks

### Hard Gate Exclusions

- `Bria Fibo Edit` (bria, image_cleanup_specialist): missing screenshot_review, structured_json, vision.
- `ByteDance SeedEdit 3.0` (bytedance, image_editor): missing screenshot_review, structured_json, vision.
- `Clipdrop Text Removal / Cleanup` (clipdrop, image_cleanup_specialist): missing screenshot_review, structured_json, vision.
- `Codestral Embed 2505` (mistral, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Cohere Embed v4` (cohere, embedding_retriever): missing screenshot_review, structured_json, vision.
- `FLUX.1 Kontext Max` (bfl, image_editor): missing screenshot_review, structured_json, vision.
- `FLUX.1 Kontext Pro` (bfl, image_editor): missing screenshot_review, structured_json, vision.
- `GPT Image 2 Edit` (openai, image_editor): missing screenshot_review, structured_json, vision.
- `Gemini Embedding 001` (google, embedding_retriever): missing screenshot_review, structured_json, vision.
- `HunyuanImage 3.0 Instruct` (tencent, image_editor): missing screenshot_review, structured_json, vision.
- `Ideogram Instructional Edit` (ideogram, image_editor): missing screenshot_review, structured_json, vision.
- `Jina Embeddings v4` (jina, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Kling / Kolors Inpainting` (kuaishou, image_cleanup_specialist): missing screenshot_review, structured_json, vision.
- `Mistral Embed` (mistral, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Nano Banana / Gemini 2.5 Flash Image` (google, image_editor): missing screenshot_review, structured_json, vision.
- `Nano Banana 2 / Gemini 3.1 Flash Image` (google, image_editor): missing screenshot_review, structured_json, vision.
- `Nano Banana Pro / Gemini 3 Pro Image` (google, image_editor): missing screenshot_review, structured_json, vision.
- `OpenAI text-embedding-3-large` (openai, embedding_retriever): missing screenshot_review, structured_json, vision.
- `OpenAI text-embedding-3-small` (openai, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Photoroom Image Editing API` (photoroom, image_cleanup_specialist): missing screenshot_review, structured_json, vision.
- `Qwen Image Edit Max` (dashscope, image_editor): missing screenshot_review, structured_json, vision.
- `Qwen Image Edit Plus` (dashscope, image_editor): missing screenshot_review, structured_json, vision.
- `Qwen text-embedding-v4` (dashscope, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Recraft V4 Image Edit` (recraft, image_editor): missing screenshot_review, structured_json, vision.
- `Stability Stable Image Edit` (stability, image_cleanup_specialist): missing screenshot_review, structured_json, vision.
- `Voyage 4` (voyage, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Voyage 4 Large` (voyage, embedding_retriever): missing screenshot_review, structured_json, vision.
- `Voyage 4 Lite` (voyage, embedding_retriever): missing screenshot_review, structured_json, vision.
- `DeepSeek V4 Flash Max` (deepseek, cheap_extractor): missing screenshot_review, vision.
- `DeepSeek V4 Pro Max` (deepseek, low_cost_reader): missing screenshot_review, vision.
- `GLM-5.2 max` (zai, frontier_reader): missing screenshot_review, vision.
- `GPT-5.4 mini xhigh` (openai, cheap_extractor): missing screenshot_review, vision.
- `Kimi K2.6` (moonshot, frontier_reader): missing screenshot_review, vision.
- `MiMo-V2.5-Pro` (xiaomi, low_cost_reader): missing screenshot_review, vision.
- `MiniMax-M3` (minimax, low_cost_reader): missing screenshot_review, vision.
- `Mistral Medium 3.5` (mistral, balanced_reader): missing screenshot_review, vision.
- `Nex-N2-Pro` (openrouter, agentic_tool_coder): missing screenshot_review, vision.
- `Qwen3.7 Max` (dashscope, frontier_reader): missing screenshot_review, vision.
- `Qwen3.7 Plus` (dashscope, cheap_extractor): missing screenshot_review, vision.

## Route Readiness

- **Runnable Now:** Gemini 3.5 Flash, Gemini 3.1 Flash-Lite
- **Needs Key:** GPT-5.5 high, Claude Opus 4.8 max, Claude Sonnet 4.6 max

## Promotion / Price Warnings

- `Claude Opus 4.8 max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Claude Sonnet 4.6 max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `GPT-5.5 high` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Gemini 3.1 Flash-Lite` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Gemini 3.5 Flash` has no dated pricing snapshot yet; registry seed prices are only advisory priors.

## Pricing Snapshot Coverage


- Missing dated pricing snapshots: Gemini 3.5 Flash, GPT-5.5 high, Claude Opus 4.8 max, Gemini 3.1 Flash-Lite, Claude Sonnet 4.6 max

## Benchmark Evidence


- Missing normalized benchmark scores: Gemini 3.5 Flash, GPT-5.5 high, Claude Opus 4.8 max, Gemini 3.1 Flash-Lite, Claude Sonnet 4.6 max

## Best Fit Ranking

| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |
|---:|---|---|---|---:|---|---|---|---|---|
| 1 | Gemini 3.5 Flash | google | balanced_reader | 86.540 | `local_litellm_alias: litellm/gemini-flash (ready)` | `missing` | `benchmark missing` | `env:GEMINI_API_KEY` | quality 86; cost 72; speed 90; hits document_reasoning, fast, ocr; Strong value candidate from AA/Arena/Terminal-Bench; local route-health sees litellm/gemini-flash runnable and Google docs position Gemini 3.5 Flash for agentic/coding loops. |
| 2 | GPT-5.5 high | openai | premium_judge | 80.440 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 92; cost 40; speed 46; hits document_reasoning, judge, ocr; Premium OpenAI adjudicator candidate; requires a direct OpenAI API key. Interactive account auth is not the same as an API key for this harness. |
| 3 | Claude Opus 4.8 max | anthropic | premium_judge | 78.580 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 94; cost 45; speed 48; hits document_reasoning, judge, ocr; Premium adjudicator candidate; current Anthropic pricing page lists Claude Opus 4.8 at $5 input / $25 output per MTok. Requires a direct Anthropic API key. |
| 4 | Gemini 3.1 Flash-Lite | google | cheap_extractor | 77.040 | `direct_provider: google/gemini-3.1-flash-lite (ready)` | `missing` | `benchmark missing` | `env:GEMINI_API_KEY` | quality 62; cost 95; speed 95; hits fast, ocr; Cheap Gemini baseline; the live runtime resolver previously had issues with this alias, so provider route must be verified. |
| 5 | Claude Sonnet 4.6 max | anthropic | balanced_reader | 74.540 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 82; cost 60; speed 52; hits document_reasoning, ocr; Balanced Anthropic candidate; current Anthropic pricing page lists Claude Sonnet 4.6 at $3 input / $15 output per MTok. Requires a direct provider key. |

## Next Use

- Use this report to pick live smoke-test order, not final production routing.
- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.
- Treat missing credentials as integration blockers, not model-quality evidence.
