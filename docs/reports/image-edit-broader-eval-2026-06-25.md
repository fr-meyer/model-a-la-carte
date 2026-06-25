# Broader Image Edit Eval: Qwen Image Edit Plus vs Gemini 2.5 Flash Image

Created: 2026-06-25

## Scope

This is a bounded synthetic follow-up to PR-028. It widens the live eval from
three to six simple image-editing cases, but still does not use real user
images, private documents, or production assets. It does not change runtime
defaults and does not commit raw model outputs.

Private ignored artifacts:

```text
.model-carte/pr-030-broader-image-edit-eval/run-20260625T115129Z/
```

Private visual inspection sheet:

```text
.model-carte/pr-030-broader-image-edit-eval/run-20260625T115129Z/contact-sheet-input-qwen-gemini.png
```

Each contact-sheet row is ordered: input, Qwen output, Gemini output.

## Route Readiness

`route-health` still reports both compared image-edit candidates as
`runnable_now` through local LiteLLM aliases:

| Model | Route | Endpoint | Result |
| --- | --- | --- | --- |
| Qwen Image Edit Plus | `litellm/qwen-image-edit-plus` via `dashscope_image_edit/qwen-image-edit-plus` | `/v1/images/edits` | 6/6 HTTP 200 |
| Gemini 2.5 Flash Image | `litellm/gemini-2-5-flash-image` | `/v1/images/edits` | 6/6 HTTP 200 |

The after-reload one-call Qwen smoke also passed before this eval. Its private
artifact run id is `qwen-image-edit-plus-after-reload-20260625T114437Z`; the
smoke returned HTTP 200 with output SHA-256
`e65ee149e5187978846e10e9d1610ad39d413cc148bd450122155a350dc07bd2`.

## Cases

| Case | Target behavior |
| --- | --- |
| `dense_scratch_cleanup` | Remove black scratch marks; preserve teal rectangle, orange circle, and white background. |
| `object_removal` | Remove only the gray triangle; preserve red circle, blue square, and positions. |
| `text_badge_preservation` | Change only red dot to blue; preserve black border and block letters `AI`. |
| `background_stain_cleanup` | Remove tan stains and black dust specks; preserve thin black grid lines. |
| `icon_recolor` | Recolor green house icon to purple; preserve black outline and small label. |
| `small_target_edit` | Change only small yellow square to blue; preserve large red circle and black diagonal line. |

## Route, Latency, And Cost

| Case | Qwen route | Qwen latency | Qwen cost signal | Gemini route | Gemini latency | Gemini cost signal |
| --- | --- | ---: | --- | --- | ---: | --- |
| `dense_scratch_cleanup` | HTTP 200 | 8.836s | no response-cost header | HTTP 200 | 11.682s | `$0.039` header |
| `object_removal` | HTTP 200 | 8.791s | no response-cost header | HTTP 200 | 10.977s | `$0.039` header |
| `text_badge_preservation` | HTTP 200 | 5.192s | no response-cost header | HTTP 200 | 12.031s | `$0.039` header |
| `background_stain_cleanup` | HTTP 200 | 8.294s | no response-cost header | HTTP 200 | 6.713s | `$0.039` header |
| `icon_recolor` | HTTP 200 | 5.374s | no response-cost header | HTTP 200 | 11.711s | `$0.039` header |
| `small_target_edit` | HTTP 200 | 8.311s | no response-cost header | HTTP 200 | 12.163s | `$0.039` header |

Average latency:

- Qwen Image Edit Plus: `7.466s`
- Gemini 2.5 Flash Image: `10.880s`

Cost caveat:

- Gemini returned a LiteLLM response-cost header of `$0.039` per image,
  `$0.234` for the six-call batch.
- Qwen did not return a LiteLLM response-cost header through the custom
  handler. The local imported official pricing evidence has Qwen Image Edit
  Plus at about `$0.03/image`, so the expected six-call provider cost is about
  `$0.18`, but exact spend should be verified from LiteLLM/provider accounting
  if precision matters.

## Output Quality

| Case | Qwen Image Edit Plus | Gemini 2.5 Flash Image | Read |
| --- | --- | --- | --- |
| `dense_scratch_cleanup` | Passed. Removed all black scratches and preserved the main shapes, with sharp edges. | Passed. Also removed scratches and preserved shapes; slightly softer, with faint vertical artifacts near the top. | Both usable; slight Qwen edge. |
| `object_removal` | Passed. Removed the gray triangle and preserved circle/square positions. | Passed. Same target edit succeeded. | Tie. |
| `text_badge_preservation` | Passed. Red dot became blue and `AI`/border stayed sharp. | Passed. Red dot became blue, but output is softer and shows faint background artifacts. | Qwen better. |
| `background_stain_cleanup` | Partial. Removed tan stains but left the patterned black speckle texture. | Passed. Removed stains/noise and preserved the grid cleanly. | Gemini better. |
| `icon_recolor` | Passed. House fill became purple while outline/label stayed intact. | Passed. Also recolored correctly, with softer gradient fill. | Both usable; slight Qwen edge for crispness. |
| `small_target_edit` | Passed. Yellow square became blue while circle/diagonal line were preserved. | Passed. Same edit succeeded. | Tie. |

## Recommendation

Keep **Qwen Image Edit Plus** as the provisional default for image
cleanup/editing through the local LiteLLM route.

Why:

- It worked through `/v1/images/edits` for all six broader synthetic cases.
- It remains faster in this broader run: `7.466s` average vs `10.880s`.
- It still has the lower expected official per-image price in the local
  evidence set.
- It had the cleaner result on text/badge preservation and slightly crisper
  outputs on several simple graphic edits.

Keep **Gemini 2.5 Flash Image** as the fallback/baseline, and prefer it for
some background cleanup/noise-removal cases until a larger eval says otherwise.
This broader eval is no longer a Qwen sweep: Gemini clearly handled the
background stain/noise cleanup case better.

## Limits

- Only six synthetic cases were tested.
- No human photos, real documents, natural scenes, screenshots, or typography
  beyond simple block letters were evaluated.
- No automated perceptual metric was used; quality notes are visual inspection.
- Qwen cost was inferred from imported official pricing evidence because the
  local custom handler does not return a LiteLLM response-cost header.
- The recommendation should be revisited after a broader real-world eval or
  after LiteLLM/Gemini/Qwen image-route updates.
