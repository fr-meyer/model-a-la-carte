# Model a la Carte Report - pr-032-openclaw-repo-review-v1

- Task: OpenClaw repository review
- Task ID: `openclaw-repo-review-v1`
- Created: 2026-07-11T09:06:50+00:00
- Status: advisory
- Notes: PR-032 local advisory recommendation; no live provider calls.
- Score profile: `default`
- Hard gate: `required_capabilities`; eligible `9`; ineligible `35`

This is an advisory benchmark-prior recommendation. It does not replace a local task eval.

## Score Policy

- Profile: `default`
- Normalized weights: capability 0.18, cost 0.14, quality 0.58, speed 0.1
- Evidence-adjusted inputs: none used for this run
- Constraint overrides: none

## Task Benchmark Selectors

- `SWE-bench Verified` (pass_rate): coding-fix prior.
- `Terminal-Bench` (success_rate): shell/repo workflow prior.
- `local eval` (finding_precision, false_positive_rate, merge_safety): highest-weight OpenClaw review evidence.

## Recommendation Brief

### Try First

- #1 `Gemini 3.5 Flash` (balanced_reader, runnable_now): benchmark missing; pricing missing.
- #2 `Nex-N2-Pro` (agentic_tool_coder, needs_key): benchmark missing; pricing missing.
- #3 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.
- #4 `Kimi K2.6` (frontier_reader, needs_key): benchmark missing; pricing missing.
- #5 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.

### Budget / Cheap Extraction Candidates

- #2 `Nex-N2-Pro` (agentic_tool_coder, needs_key): benchmark missing; pricing missing.
- #3 `Qwen3.7 Max` (frontier_reader, runnable_now): benchmark missing; pricing missing.
- #5 `Mistral Medium 3.5` (balanced_reader, needs_key): benchmark missing; pricing missing.
- #8 `GPT-5.4 mini xhigh` (cheap_extractor, needs_key): benchmark missing; pricing missing.

### Premium Judge Candidates

- #6 `GPT-5.5 high` (premium_judge, needs_key): benchmark missing; pricing missing.
- #7 `Claude Opus 4.8 max` (premium_judge, needs_key): benchmark missing; pricing missing.

### Open-Weight Watchlist

- No open-weight candidate is in this recommendation set.

### Evidence Gaps

- `Gemini 3.5 Flash`: pricing; benchmarks
- `Nex-N2-Pro`: pricing; benchmarks
- `Qwen3.7 Max`: pricing; benchmarks
- `Kimi K2.6`: pricing; benchmarks
- `Mistral Medium 3.5`: pricing; benchmarks
- `GPT-5.5 high`: pricing; benchmarks
- `Claude Opus 4.8 max`: pricing; benchmarks
- `GPT-5.4 mini xhigh`: pricing; benchmarks

### Hard Gate Exclusions

- `DeepSeek V4 Flash Max` (deepseek, cheap_extractor): missing coding, repo_review.
- `DeepSeek V4 Pro Max` (deepseek, low_cost_reader): missing coding, repo_review.
- `GLM-5.2 max` (zai, frontier_reader): missing coding, repo_review.
- `Gemini 3.1 Flash-Lite` (google, cheap_extractor): missing coding, repo_review.
- `MiMo-V2.5-Pro` (xiaomi, low_cost_reader): missing coding, repo_review.
- `MiniMax-M3` (minimax, low_cost_reader): missing coding, repo_review.
- `Qwen3.7 Plus` (dashscope, cheap_extractor): missing coding, repo_review.
- `Bria Fibo Edit` (bria, image_cleanup_specialist): missing coding, repo_review, structured_json.
- `ByteDance SeedEdit 3.0` (bytedance, image_editor): missing coding, repo_review, structured_json.
- `Clipdrop Text Removal / Cleanup` (clipdrop, image_cleanup_specialist): missing coding, repo_review, structured_json.
- `Codestral Embed 2505` (mistral, embedding_retriever): missing coding, repo_review, structured_json.
- `Cohere Embed v4` (cohere, embedding_retriever): missing coding, repo_review, structured_json.
- `FLUX.1 Kontext Max` (bfl, image_editor): missing coding, repo_review, structured_json.
- `FLUX.1 Kontext Pro` (bfl, image_editor): missing coding, repo_review, structured_json.
- `GPT Image 2 Edit` (openai, image_editor): missing coding, repo_review, structured_json.
- `Gemini Embedding 001` (google, embedding_retriever): missing coding, repo_review, structured_json.
- `HunyuanImage 3.0 Instruct` (tencent, image_editor): missing coding, repo_review, structured_json.
- `Ideogram Instructional Edit` (ideogram, image_editor): missing coding, repo_review, structured_json.
- `Jina Embeddings v4` (jina, embedding_retriever): missing coding, repo_review, structured_json.
- `Kling / Kolors Inpainting` (kuaishou, image_cleanup_specialist): missing coding, repo_review, structured_json.
- `Mistral Embed` (mistral, embedding_retriever): missing coding, repo_review, structured_json.
- `Nano Banana / Gemini 2.5 Flash Image` (google, image_editor): missing coding, repo_review, structured_json.
- `Nano Banana 2 / Gemini 3.1 Flash Image` (google, image_editor): missing coding, repo_review, structured_json.
- `Nano Banana Pro / Gemini 3 Pro Image` (google, image_editor): missing coding, repo_review, structured_json.
- `OpenAI text-embedding-3-large` (openai, embedding_retriever): missing coding, repo_review, structured_json.
- `OpenAI text-embedding-3-small` (openai, embedding_retriever): missing coding, repo_review, structured_json.
- `Photoroom Image Editing API` (photoroom, image_cleanup_specialist): missing coding, repo_review, structured_json.
- `Qwen Image Edit Max` (dashscope, image_editor): missing coding, repo_review, structured_json.
- `Qwen Image Edit Plus` (dashscope, image_editor): missing coding, repo_review, structured_json.
- `Qwen text-embedding-v4` (dashscope, embedding_retriever): missing coding, repo_review, structured_json.
- `Recraft V4 Image Edit` (recraft, image_editor): missing coding, repo_review, structured_json.
- `Stability Stable Image Edit` (stability, image_cleanup_specialist): missing coding, repo_review, structured_json.
- `Voyage 4` (voyage, embedding_retriever): missing coding, repo_review, structured_json.
- `Voyage 4 Large` (voyage, embedding_retriever): missing coding, repo_review, structured_json.
- `Voyage 4 Lite` (voyage, embedding_retriever): missing coding, repo_review, structured_json.

## Route Readiness

- **Runnable Now:** Gemini 3.5 Flash, Qwen3.7 Max
- **Needs Key:** Nex-N2-Pro, Kimi K2.6, Mistral Medium 3.5, GPT-5.5 high, Claude Opus 4.8 max, GPT-5.4 mini xhigh

## Promotion / Price Warnings

- `Claude Opus 4.8 max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `GPT-5.4 mini xhigh` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `GPT-5.5 high` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Gemini 3.5 Flash` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Kimi K2.6` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Mistral Medium 3.5` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Nex-N2-Pro` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `Qwen3.7 Max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `openrouter/nex-agi/nex-n2-pro:free` promo/temporary pricing should be rechecked after `2026-06-22`.

## Pricing Snapshot Coverage


- Missing dated pricing snapshots: Gemini 3.5 Flash, Nex-N2-Pro, Qwen3.7 Max, Kimi K2.6, Mistral Medium 3.5, GPT-5.5 high, Claude Opus 4.8 max, GPT-5.4 mini xhigh

## Benchmark Evidence


- Missing normalized benchmark scores: Gemini 3.5 Flash, Nex-N2-Pro, Qwen3.7 Max, Kimi K2.6, Mistral Medium 3.5, GPT-5.5 high, Claude Opus 4.8 max, GPT-5.4 mini xhigh

## Best Fit Ranking

| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |
|---:|---|---|---|---:|---|---|---|---|---|
| 1 | Gemini 3.5 Flash | google | balanced_reader | 86.960 | `local_litellm_alias: litellm/gemini-flash (ready)` | `missing` | `benchmark missing` | `env:GEMINI_API_KEY` | quality 86; cost 72; speed 90; hits long_context, tool_calling; Strong value candidate from AA/Arena/Terminal-Bench; local route-health sees litellm/gemini-flash runnable and Google docs position Gemini 3.5 Flash for agentic/coding loops. |
| 2 | Nex-N2-Pro | openrouter | agentic_tool_coder | 86.520 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 84; cost 100; speed 58; hits long_context, reasoning, tool_calling; Official Nex page links OpenRouter; route nex-agi/nex-n2-pro:free has 262K context, reasoning, function calling, structured outputs, and free pricing flagged by OpenRouter as temporary through 2026-06-22. |
| 3 | Qwen3.7 Max | dashscope | frontier_reader | 84.260 | `local_litellm_alias: litellm/openkb-qwen (ready)` | `missing` | `benchmark missing` | `missing` | quality 83; cost 78; speed 72; hits long_context, tool_calling; Prefer the local LiteLLM alias openkb-qwen for execution. |
| 4 | Kimi K2.6 | moonshot | frontier_reader | 83.440 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 84; cost 78; speed 58; hits long_context, reasoning; Moonshot Kimi profile added for benchmark/pricing source matching; direct route remains unverified. |
| 5 | Mistral Medium 3.5 | mistral | balanced_reader | 82.880 | `needs_key` | `missing` | `benchmark missing` | `secretref:local-private` | quality 80; cost 82; speed 70; hits long_context; Mistral benchmark/pricing profile added for source matching; local route readiness should be verified before live task evals. |
| 6 | GPT-5.5 high | openai | premium_judge | 81.560 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 92; cost 40; speed 46; hits judge, long_context, reasoning, tool_calling; Premium OpenAI adjudicator candidate; requires a direct OpenAI API key. Interactive account auth is not the same as an API key for this harness. |
| 7 | Claude Opus 4.8 max | anthropic | premium_judge | 80.120 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 94; cost 45; speed 48; hits judge, long_context, reasoning, tool_calling; Premium adjudicator candidate; current Anthropic pricing page lists Claude Opus 4.8 at $5 input / $25 output per MTok. Requires a direct Anthropic API key. |
| 8 | GPT-5.4 mini xhigh | openai | cheap_extractor | 79.160 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 70; cost 84; speed 88; hits tool_calling; OpenAI cheap extractor baseline; requires a direct provider key. |

## Next Use

- Use this report to pick live smoke-test order, not final production routing.
- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.
- Treat missing credentials as integration blockers, not model-quality evidence.
