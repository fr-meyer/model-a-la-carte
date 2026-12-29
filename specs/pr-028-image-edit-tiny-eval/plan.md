# Plan

1. Start from clean `dev` and create `feature/pr-028-image-edit-tiny-eval`.
2. Add repo-local Speculoos task metadata.
3. Confirm current route-health for the local image aliases.
4. Generate three synthetic input images under ignored `.model-carte/`.
5. Call Qwen Image Edit Plus through the local LiteLLM DashScope handler.
6. Call Gemini 2.5 Flash Image through the comparable LiteLLM image-edit endpoint.
7. Save raw responses, headers, inputs, and outputs under ignored `.model-carte/`.
8. Inspect outputs manually and summarize quality.
9. Commit a sanitized dated report and Speculoos/spec metadata.
10. Validate with compile, unit tests, smoke script, diff check, and Speculoos validation.

## Evidence Handling

Private raw artifacts are under:

```text
.model-carte/pr-028-image-edit-tiny-eval/run-20260625T074817Z/
```

Do not commit the generated images, response JSON, response headers, or live-call helper script from `.model-carte/`.
