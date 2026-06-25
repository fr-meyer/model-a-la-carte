# DashScope Image Edit Handler Durability Audit

Created: 2026-06-25

## Scope

This is a bounded follow-up to PR-027 and PR-028. It does not run new paid image
calls and does not change Model a la Carte routing code. It records the current
Qwen Image Edit Plus maintenance state and the no-live regression path for the
workspace-mounted LiteLLM handler.

## Current State

| Question | Result |
| --- | --- |
| Does Qwen Image Edit Plus work locally? | Yes, through the custom `dashscope_image_edit` handler mounted into the OpenClaw LiteLLM sidecar. |
| Is this native LiteLLM DashScope `/v1/images/edits` support? | No. The local handler adapts LiteLLM's OpenAI-compatible edit call to DashScope's native multimodal-generation endpoint. |
| Is Qwen still the image cleanup/edit default from PR-028? | Yes. Qwen won the tiny eval; Gemini remains the fallback/baseline. |
| Did this task make new paid provider calls? | No. Validation is static/no-live. |

## Upstream LiteLLM Audit

Audited upstream LiteLLM commit:

```text
c712c20d0f24e99ba4f1f063e4eab0903be9d116
```

Findings:

- LiteLLM's public `/images/edits` docs list providers including OpenAI,
  Gemini, Vertex AI, Stability, Black Forest Labs, and OpenRouter.
- The docs did not show a DashScope image-edit route in the audited snapshot.
- Upstream source contains DashScope image-generation support under
  `litellm/llms/dashscope/image_generation/`.
- Targeted grep across upstream source/docs did not find a native DashScope
  image-edit adapter such as `DashScopeImageEdit` or
  `get_dashscope_image_edit`.

Interpretation: the local Qwen route is working, but it is still a maintained
local shim rather than native upstream LiteLLM behavior.

## DashScope API Contract

Alibaba Cloud Qwen Image Edit docs for `qwen-image-edit-plus` confirm the
contract the local handler depends on:

- Native endpoint path:
  `/api/v1/services/aigc/multimodal-generation/generation`
- Input: one to three images.
- Per-input-image size: no more than 10 MB.
- Prompt content: exactly one text item in the message content.
- Output count: `parameters.n` can request one to six images for
  `qwen-image-edit-plus`.
- Output size: `parameters.size` uses `width*height`, for example
  `1024*1536`.

The local handler now fails fast on unsupported image counts and oversized
local byte/file inputs before making a provider request.

## No-Live Regression Path

Workspace ops patch:

```text
docker/openclaw-litellm/qwen_dashscope_image_edit.py
docker/openclaw-litellm/qwen-image-edit-handler-selftest.py
docker/openclaw-litellm/RUNBOOK.md
docker/openclaw-litellm/README.md
```

No-live command:

```bash
python3 docker/openclaw-litellm/qwen-image-edit-handler-selftest.py
```

The self-test covers:

- DashScope endpoint normalization from compatible-mode and native API bases.
- `n`, `watermark`, `prompt_extend`, `seed`, and `size` parameter mapping.
- Form-style boolean parsing.
- Empty and over-10-MB image rejection.
- Local file to data-URI conversion.
- One-to-three input image validation before network calls.
- Nested DashScope output URL extraction.

This should run before the existing opt-in live smoke. The live smoke still
makes one real provider image-edit call and should stay deliberate.

## Future Upstream Path

If the goal is to stop carrying the local shim, create a separate explicitly
approved upstream/generalization task:

1. Build a native LiteLLM DashScope image-edit provider using the existing
   DashScope image-generation transform as the closest local pattern.
2. Preserve the OpenAI-compatible `/v1/images/edits` surface.
3. Map input images plus prompt into DashScope multimodal message content.
4. Map `n`, `negative_prompt`, `prompt_extend`, `seed`, `watermark`, and
   `size` to DashScope parameters.
5. Parse `output.choices[].message.content[].image` URLs.
6. Add no-key unit tests and a clearly opt-in live smoke.

## Recommendation

Keep using Qwen Image Edit Plus as the provisional default for image
cleanup/editing in Model a la Carte guidance, with Gemini as fallback. Treat
the local Qwen route as operationally healthy but locally shimmed until
LiteLLM grows native DashScope image-edit support.
