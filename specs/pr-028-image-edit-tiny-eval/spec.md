# Tiny Image Edit Eval For Qwen And Gemini

## Problem

PR-027 proved that the local LiteLLM image aliases are runnable and that Qwen Image Edit Plus works through the local `dashscope_image_edit` handler. The next bounded question is whether the working routes produce useful edit quality on a small set of synthetic cleanup/editing tasks.

## Scope

- Use the current `dev` branch and a clean feature branch.
- Keep the task to image-edit evaluation/reporting.
- Run three synthetic, non-sensitive image-edit cases:
  - color/object change
  - simple cleanup
  - text/shape preservation
- Compare:
  - `qwen-image-edit-plus` through `/v1/images/edits`
  - `gemini-2-5-flash-image` through `/v1/images/edits`
- Store raw images, headers, and provider responses only in ignored `.model-carte/` artifacts.
- Commit a sanitized dated report with route, latency, cost-signal, quality, and default-route recommendation.

## Non-Goals

- No generic model-selector expansion.
- No route plumbing or runtime default changes.
- No new provider keys.
- No real user images, private documents, or non-synthetic inputs.
- No committed raw model outputs or provider payloads.

## Acceptance

- `route-health` reports the Qwen and Gemini image aliases as `runnable_now`.
- Each synthetic case is attempted through Qwen and Gemini using the same `/v1/images/edits` endpoint shape.
- The report clearly separates route success from output quality.
- The report includes latency and cost evidence or caveats.
- The report recommends a provisional default for image cleanup/editing.

## Result

All six live calls returned HTTP 200. Output inspection favors Qwen Image Edit Plus as the provisional default for image cleanup/editing because it was faster, has the lower known official per-image price in the local evidence set, and fully removed the scratch marks in the cleanup case. Gemini 2.5 Flash Image remains viable as a fallback/baseline, but its cleanup result was only partial in this tiny eval.
