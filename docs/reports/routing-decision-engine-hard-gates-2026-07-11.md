# Routing Decision Engine Hard Gates - Evidence Summary

Created: 2026-07-11

## Scope

This PR-032 evidence note supports the hard required-capability gate and the
OpenClaw-specific task profiles added in this branch. It summarizes public model
documentation and existing local no-secret artifacts. It does not include raw
provider responses, images, private corpora, prompts from real work,
credentials, signed URLs, or runtime config files.

## Public Sources Consulted

- Google Gemini 3.5 Flash model page:
  `https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash`
  - Supports text, image, video, audio, and PDF inputs.
  - Supports function calling, structured outputs, code execution, file search,
    long context, thinking, and URL context.
  - The page positions the model for sub-agent deployment, multi-step workflows,
    long-horizon tasks, and coding cycles.
- Google Gemini 3.1 Flash-Lite Preview model page:
  `https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite-preview`
  - Supports text, image, video, audio, and PDF inputs plus function calling and
    structured outputs.
  - The preview page says that specific preview model was shut down on
    2026-05-25 and points users to Gemini 3.1 Flash-Lite. The registry keeps
    the local seed as a cheap extractor candidate pending exact route
    verification.
- Google Gemini 3.1 Flash Image page:
  `https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-image`
  - Confirms the `gemini-3.1-flash-image` model code, text/image/PDF inputs,
    image/text outputs, and image generation/editing positioning for Nano
    Banana 2.
- Alibaba Cloud Qwen Image Edit API:
  `https://help.aliyun.com/en/model-studio/qwen-image-edit-api`
  - Confirms Qwen image edit request content as one to three images plus exactly
    one text instruction.
  - Confirms image requirements, output PNG behavior, and one-to-six output
    images for the `qwen-image-edit-plus` and `qwen-image-edit-max` series.
- Anthropic pricing page:
  `https://platform.claude.com/docs/en/about-claude/pricing`
  - Confirms Claude Opus 4.8 standard API seed pricing at `$5` input and `$25`
    output per million tokens.
  - Confirms Claude Sonnet 4.6 standard API seed pricing at `$3` input and
    `$15` output per million tokens.
  - Confirms Claude Opus 4.8 and Sonnet 4.6 are in the long-context pricing set.
- Anthropic vision page:
  `https://platform.claude.com/docs/en/build-with-claude/vision`
  - Confirms Claude image inputs in examples for `claude-opus-4-8`, including
    base64, URL, Files API, and multiple-image workflows.

## Registry And Alias Changes

- Added explicit advisory capabilities for recurring OpenClaw gates:
  `repo_review`, `risky_action_verification`, `vision`, `ocr`,
  `screenshot_review`, `translation`, and `multilingual`.
- Added OpenClaw-specific task profiles:
  - `openclaw-repo-review-v1`
  - `openclaw-ocr-doc-extraction-v1`
  - `openclaw-paper-classification-v1`
  - `openclaw-cheap-subagent-v1`
  - `openclaw-risky-action-verifier-v1`
  - `openclaw-translation-v1`
  - `openclaw-ui-screenshot-review-v1`
- Expanded alias matching for dotted/dashed and provider-prefixed model names:
  Gemini 3.5, Gemini image models, Qwen 3.7, Qwen Image Edit Plus date-stamped
  variants, Claude Opus/Sonnet variants, GLM 5.2, Kimi K2.6, and GPT 5.5.
- Corrected Anthropic seed prices for Claude Opus 4.8 and Claude Sonnet 4.6
  from the public pricing page. These remain seed priors until a dated pricing
  snapshot is imported.

## Local No-Secret Evidence

Existing ignored artifacts reviewed:

- `.model-carte/route-health-pr027-after-runtime-config.json`
- `.model-carte/live-smoke-20260625/report.md`
- `.model-carte/pr-028-image-edit-tiny-eval/run-20260625T074817Z/summary.json`
- `.model-carte/pr-030-broader-image-edit-eval/run-20260625T115129Z/summary.json`

Retained facts:

- PR-027 route-health after runtime wiring reported these image routes as
  `runnable_now`: `gemini-2-5-flash-image-edit`,
  `gemini-3-1-flash-image-edit`, and `qwen-image-edit-plus`.
- The PR-027 live smoke showed Gemini image generation worked through LiteLLM;
  Qwen Image Edit Plus initially reached DashScope but failed through native
  LiteLLM image edit support.
- PR-028 and PR-030 later showed Qwen Image Edit Plus working through the local
  `dashscope_image_edit` handler and `/v1/images/edits`.
- PR-028 tiny eval: Qwen Image Edit Plus and Gemini 2.5 Flash Image both
  returned HTTP 200 for all three synthetic cases; Qwen averaged `6.721s`,
  Gemini averaged `12.453s`, and Qwen was the provisional cleanup default.
- PR-030 broader eval: both compared routes returned HTTP 200 for all six
  synthetic cases; Qwen averaged `7.466s`, Gemini averaged `10.880s`; Qwen
  remained the default, with Gemini better on one background stain/noise case.
- Gemini returned a `$0.039` LiteLLM response-cost header in the synthetic image
  edit evals; Qwen did not return a response-cost header through the custom
  handler, so Qwen cost should be checked through provider/LiteLLM accounting
  before precise budget decisions.

## Generated Advisory Reports

The branch generated these committed reports from `scripts/model-carte` after
the hard gate and profile updates:

- `docs/reports/routing-decision-engine-hard-gates/openclaw-repo-review-v1.md`
- `docs/reports/routing-decision-engine-hard-gates/openclaw-ocr-doc-extraction-v1.md`
- `docs/reports/routing-decision-engine-hard-gates/openclaw-paper-classification-v1.md`
- `docs/reports/routing-decision-engine-hard-gates/openclaw-cheap-subagent-v1.md`
- `docs/reports/routing-decision-engine-hard-gates/openclaw-risky-action-verifier-v1.md`
- `docs/reports/routing-decision-engine-hard-gates/openclaw-translation-v1.md`
- `docs/reports/routing-decision-engine-hard-gates/openclaw-ui-screenshot-review-v1.md`

The reports are advisory rankings only. They expose hard-gated ineligible
models separately and do not change live OpenClaw or LiteLLM routing.

## Limits

- Public source checks were used for metadata and seed-pricing corrections, not
  as proof of local provider availability.
- Local route-health is diagnostic evidence; it is not used as fit-score input.
- No live source refresh, paid model call, benchmark import, runtime config
  write, GitHub write, release, or tag was performed in this branch.
