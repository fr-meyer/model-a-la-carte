# Broader Image Edit Eval For Qwen And Gemini

## Problem

PR-028 was deliberately tiny: three synthetic cases were enough to choose Qwen
Image Edit Plus as the provisional cleanup/edit default, but not enough to see
how stable that choice is across common edit patterns.

## Scope

- Start from current `dev` in a clean worktree.
- Keep the task to image-edit evaluation/reporting.
- Run six synthetic, non-sensitive, single-input image-edit cases:
  - dense scratch cleanup
  - object removal
  - text/badge preservation
  - background stain cleanup
  - icon recolor
  - small target edit with distractors
- Compare:
  - `qwen-image-edit-plus` through `/v1/images/edits`
  - `gemini-2-5-flash-image` through `/v1/images/edits`
- Store raw images, headers, and provider responses only in ignored
  `.model-carte/` artifacts.
- Commit a sanitized dated report with route, latency, cost-signal, quality,
  limits, and default-route recommendation.

## Non-Goals

- No generic model-selector expansion.
- No route plumbing or runtime default changes.
- No new provider keys.
- No real user images, private documents, or non-synthetic inputs.
- No committed raw model outputs or provider payloads.
- No upstream LiteLLM PR in this task.

## Acceptance

- Each synthetic case is attempted through Qwen and Gemini using the same
  `/v1/images/edits` endpoint shape.
- The report clearly separates route success from output quality.
- The report includes latency and cost evidence or caveats.
- The report says whether PR-028's provisional Qwen default still holds.
- Repository validation remains green.
