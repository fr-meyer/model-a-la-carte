# Tiny Image Edit Eval: Qwen Image Edit Plus vs Gemini 2.5 Flash Image

Created: 2026-06-25

## Scope

This is a bounded synthetic smoke/eval for the current local LiteLLM image-edit routes. It does not change runtime defaults and does not commit raw model outputs.

Private ignored artifacts:

```text
.model-carte/pr-028-image-edit-tiny-eval/run-20260625T074817Z/
```

## Routes

| Model | Route | Endpoint | Result |
| --- | --- | --- | --- |
| Qwen Image Edit Plus | `litellm/qwen-image-edit-plus` via `dashscope_image_edit/qwen-image-edit-plus` | `/v1/images/edits` | 3/3 HTTP 200 |
| Gemini 2.5 Flash Image | `litellm/gemini-2-5-flash-image` | `/v1/images/edits` | 3/3 HTTP 200 |

## Cases

| Case | Target behavior |
| --- | --- |
| `color_object_change` | Change a red circle into a blue square; preserve the white background and black label. |
| `simple_cleanup` | Remove black scratch marks; preserve the green rectangle. |
| `text_shape_preservation` | Change only a red dot to blue; preserve the black border and `OK` block letters. |

## Route, Latency, And Cost

| Case | Qwen route | Qwen latency | Qwen cost signal | Gemini route | Gemini latency | Gemini cost signal |
| --- | --- | ---: | --- | --- | ---: | --- |
| `color_object_change` | HTTP 200 | 8.436s | no response-cost header | HTTP 200 | 13.070s | `$0.039` header |
| `simple_cleanup` | HTTP 200 | 5.324s | no response-cost header | HTTP 200 | 11.578s | `$0.039` header |
| `text_shape_preservation` | HTTP 200 | 6.402s | no response-cost header | HTTP 200 | 12.712s | `$0.039` header |

Average latency:

- Qwen Image Edit Plus: `6.721s`
- Gemini 2.5 Flash Image: `12.453s`

Cost caveat:

- Gemini returned a LiteLLM response-cost header of `$0.039` per image, `$0.117` for the three-call batch.
- Qwen did not return a LiteLLM response-cost header through the custom handler. The local imported official pricing evidence has Qwen Image Edit Plus at `$0.03/image`, so the expected three-call provider cost is about `$0.09`, but exact spend should be verified from LiteLLM spend logs if accounting precision matters.

## Output Quality

| Case | Qwen Image Edit Plus | Gemini 2.5 Flash Image | Read |
| --- | --- | --- | --- |
| `color_object_change` | Passed. Red circle became a blue square; black label remained. Output was clean and sharp. | Passed. Same edit succeeded, with slightly softer rendering. | Both usable. |
| `simple_cleanup` | Passed. Removed the diagonal and wavy black scratch marks; green rectangle remained. | Partial. Removed the diagonal marks but kept the black wavy mark inside the rectangle. | Qwen clearly better for cleanup. |
| `text_shape_preservation` | Passed. Red dot became blue and the border/letters stayed sharp. | Passed. Red dot became blue and the border/letters stayed recognizable, with mild softening/faint vertical artifacts. | Both usable; Qwen cleaner. |

## Recommendation

Use **Qwen Image Edit Plus** as the provisional default for image cleanup/editing through the local LiteLLM route.

Why:

- It worked through `/v1/images/edits` for all three synthetic cases.
- It was materially faster in this run: `6.721s` average vs `12.453s` for Gemini.
- It has the lower expected official per-image cost in the current local evidence set.
- It produced the stronger cleanup result, especially on scratch removal.

Keep **Gemini 2.5 Flash Image** as a fallback and image-generation baseline. It is route-healthy and can perform edits, but this tiny eval does not support making it the default for cleanup/editing.

## Limits

- Only three synthetic cases were tested.
- No human photos, real documents, natural scenes, or UI screenshots were evaluated.
- No automated perceptual metric was used; quality notes are visual inspection.
- The recommendation should be revisited after a broader eval or after LiteLLM/Gemini/Qwen image-route updates.
