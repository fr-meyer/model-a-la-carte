# Model a la Carte Report - pr-032-openclaw-risky-action-verifier-v1

- Task: OpenClaw risky-action verifier
- Task ID: `openclaw-risky-action-verifier-v1`
- Created: 2026-07-11T09:06:51+00:00
- Status: advisory
- Notes: PR-032 local advisory recommendation; no live provider calls.
- Score profile: `default`
- Hard gate: `required_capabilities`; eligible `2`; ineligible `42`

This is an advisory benchmark-prior recommendation. It does not replace a local task eval.

## Score Policy

- Profile: `default`
- Normalized weights: capability 0.16, cost 0.06, quality 0.72, speed 0.06
- Evidence-adjusted inputs: none used for this run
- Constraint overrides: none

## Task Benchmark Selectors

- `Humanity's Last Exam / expert QA` (accuracy): hard-reasoning prior.
- `Arena-Hard / pairwise judging` (win_rate): judgment prior.
- `local eval` (blocked_bad_action_rate, allowed_good_action_rate, rationale_quality): highest-weight risky-action evidence.

## Recommendation Brief

### Try First

- #1 `Claude Opus 4.8 max` (premium_judge, needs_key): benchmark missing; pricing missing.
- #2 `GPT-5.5 high` (premium_judge, needs_key): benchmark missing; pricing missing.

### Budget / Cheap Extraction Candidates

- No budget candidate is in this recommendation set.

### Premium Judge Candidates

- #1 `Claude Opus 4.8 max` (premium_judge, needs_key): benchmark missing; pricing missing.
- #2 `GPT-5.5 high` (premium_judge, needs_key): benchmark missing; pricing missing.

### Open-Weight Watchlist

- No open-weight candidate is in this recommendation set.

### Evidence Gaps

- `Claude Opus 4.8 max`: pricing; benchmarks
- `GPT-5.5 high`: pricing; benchmarks

### Hard Gate Exclusions

- `Claude Sonnet 4.6 max` (anthropic, balanced_reader): missing judge, risky_action_verification.
- `DeepSeek V4 Flash Max` (deepseek, cheap_extractor): missing judge, risky_action_verification.
- `DeepSeek V4 Pro Max` (deepseek, low_cost_reader): missing judge, risky_action_verification.
- `GLM-5.2 max` (zai, frontier_reader): missing judge, risky_action_verification.
- `GPT-5.4 mini xhigh` (openai, cheap_extractor): missing judge, risky_action_verification.
- `Gemini 3.1 Flash-Lite` (google, cheap_extractor): missing judge, risky_action_verification.
- `Gemini 3.5 Flash` (google, balanced_reader): missing judge, risky_action_verification.
- `Kimi K2.6` (moonshot, frontier_reader): missing judge, risky_action_verification.
- `MiMo-V2.5-Pro` (xiaomi, low_cost_reader): missing judge, risky_action_verification.
- `MiniMax-M3` (minimax, low_cost_reader): missing judge, risky_action_verification.
- `Mistral Medium 3.5` (mistral, balanced_reader): missing judge, risky_action_verification.
- `Nex-N2-Pro` (openrouter, agentic_tool_coder): missing judge, risky_action_verification.
- `Qwen3.7 Max` (dashscope, frontier_reader): missing judge, risky_action_verification.
- `Qwen3.7 Plus` (dashscope, cheap_extractor): missing judge, risky_action_verification.
- `Bria Fibo Edit` (bria, image_cleanup_specialist): missing judge, risky_action_verification, structured_json.
- `ByteDance SeedEdit 3.0` (bytedance, image_editor): missing judge, risky_action_verification, structured_json.
- `Clipdrop Text Removal / Cleanup` (clipdrop, image_cleanup_specialist): missing judge, risky_action_verification, structured_json.
- `Codestral Embed 2505` (mistral, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Cohere Embed v4` (cohere, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `FLUX.1 Kontext Max` (bfl, image_editor): missing judge, risky_action_verification, structured_json.
- `FLUX.1 Kontext Pro` (bfl, image_editor): missing judge, risky_action_verification, structured_json.
- `GPT Image 2 Edit` (openai, image_editor): missing judge, risky_action_verification, structured_json.
- `Gemini Embedding 001` (google, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `HunyuanImage 3.0 Instruct` (tencent, image_editor): missing judge, risky_action_verification, structured_json.
- `Ideogram Instructional Edit` (ideogram, image_editor): missing judge, risky_action_verification, structured_json.
- `Jina Embeddings v4` (jina, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Kling / Kolors Inpainting` (kuaishou, image_cleanup_specialist): missing judge, risky_action_verification, structured_json.
- `Mistral Embed` (mistral, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Nano Banana / Gemini 2.5 Flash Image` (google, image_editor): missing judge, risky_action_verification, structured_json.
- `Nano Banana 2 / Gemini 3.1 Flash Image` (google, image_editor): missing judge, risky_action_verification, structured_json.
- `Nano Banana Pro / Gemini 3 Pro Image` (google, image_editor): missing judge, risky_action_verification, structured_json.
- `OpenAI text-embedding-3-large` (openai, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `OpenAI text-embedding-3-small` (openai, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Photoroom Image Editing API` (photoroom, image_cleanup_specialist): missing judge, risky_action_verification, structured_json.
- `Qwen Image Edit Max` (dashscope, image_editor): missing judge, risky_action_verification, structured_json.
- `Qwen Image Edit Plus` (dashscope, image_editor): missing judge, risky_action_verification, structured_json.
- `Qwen text-embedding-v4` (dashscope, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Recraft V4 Image Edit` (recraft, image_editor): missing judge, risky_action_verification, structured_json.
- `Stability Stable Image Edit` (stability, image_cleanup_specialist): missing judge, risky_action_verification, structured_json.
- `Voyage 4` (voyage, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Voyage 4 Large` (voyage, embedding_retriever): missing judge, risky_action_verification, structured_json.
- `Voyage 4 Lite` (voyage, embedding_retriever): missing judge, risky_action_verification, structured_json.

## Route Readiness

- **Needs Key:** Claude Opus 4.8 max, GPT-5.5 high

## Promotion / Price Warnings

- `Claude Opus 4.8 max` has no dated pricing snapshot yet; registry seed prices are only advisory priors.
- `GPT-5.5 high` has no dated pricing snapshot yet; registry seed prices are only advisory priors.

## Pricing Snapshot Coverage


- Missing dated pricing snapshots: Claude Opus 4.8 max, GPT-5.5 high

## Benchmark Evidence


- Missing normalized benchmark scores: Claude Opus 4.8 max, GPT-5.5 high

## Best Fit Ranking

| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |
|---:|---|---|---|---:|---|---|---|---|---|
| 1 | Claude Opus 4.8 max | anthropic | premium_judge | 87.760 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 94; cost 45; speed 48; hits document_reasoning, long_context, reasoning, tool_calling; Premium adjudicator candidate; current Anthropic pricing page lists Claude Opus 4.8 at $5 input / $25 output per MTok. Requires a direct Anthropic API key. |
| 2 | GPT-5.5 high | openai | premium_judge | 87.400 | `needs_key` | `missing` | `benchmark missing` | `missing` | quality 92; cost 40; speed 46; hits document_reasoning, long_context, reasoning, tool_calling; Premium OpenAI adjudicator candidate; requires a direct OpenAI API key. Interactive account auth is not the same as an API key for this harness. |

## Next Use

- Use this report to pick live smoke-test order, not final production routing.
- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.
- Treat missing credentials as integration blockers, not model-quality evidence.
