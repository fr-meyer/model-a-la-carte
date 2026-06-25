# Plan

1. Start from current `dev` in a clean worktree, preserving the superseded dirty PR-025 checkout.
2. Add repo-local Speculoos metadata for the bounded route-health task.
3. Patch image-editing route metadata to prefer `local_litellm_alias`.
4. Add regression tests for image route-health behavior.
5. Run dry route-health checks against current OpenClaw/LiteLLM config.
6. Prepare no-secret LiteLLM/OpenClaw config diffs for missing image aliases.
7. Apply runtime alias wiring only after the dry checks identify exact aliases and providers.
8. Restart or reload only the LiteLLM sidecar if needed.
9. Run tiny live smokes using synthetic non-sensitive inputs.
10. Validate with focused tests, full tests, smoke script, diff check, and Speculoos validation.

## Runtime Alias Targets

- `litellm/gemini-2-5-flash-image` -> `gemini/gemini-2.5-flash-image`
- `litellm/gemini-3-1-flash-image` -> `gemini/gemini-3.1-flash-image`
- `litellm/qwen-image-edit-plus` -> `dashscope/qwen-image-edit-plus`

## Evidence Handling

Generated route-health JSON, no-secret config diffs, and live smoke payload/result summaries must stay under ignored `.model-carte/` or `tmp/` paths. Commit only source, tests, and concise Speculoos metadata.

## Closeout Notes

- Keep `gemini-2-5-flash-image` as the first live image-generation baseline; its synthetic generation smoke returned HTTP 200.
- Treat `qwen-image-edit-plus` as configured/provider-reachable through the local LiteLLM alias. The built-in LiteLLM DashScope image-edit path did not support it, but a follow-up runtime shim now forwards the alias to DashScope's native multimodal-generation endpoint.
- Use the private LiteLLM Qwen image-edit smoke helper after sidecar/image updates before trusting the route for a new eval batch.
