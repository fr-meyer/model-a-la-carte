# DashScope Image Edit Handler Durability Notes

## Problem

PR-027 showed that LiteLLM's built-in DashScope route reached DashScope but did
not support `/v1/images/edits`. PR-028 then proved that the local
`dashscope_image_edit` custom handler works for Qwen Image Edit Plus and beats
Gemini in a tiny synthetic cleanup/edit eval.

The remaining bounded task is to make that local Qwen path easier to maintain:
record the upstream LiteLLM gap, document the DashScope API contract the shim
depends on, and add a no-live regression check before future paid smokes.

## Scope

- Start from current `dev` in a clean worktree.
- Audit upstream LiteLLM docs/source for native DashScope image-edit support.
- Capture Alibaba Qwen Image Edit limits relevant to the local handler.
- Record the workspace ops patch that hardens the local handler and adds a
  no-live self-test.
- Commit only sanitized Model a la Carte docs/Speculoos metadata.

## Non-Goals

- No upstream LiteLLM PR without separate explicit approval.
- No generic model-selector expansion.
- No new provider keys or route defaults.
- No new paid image-edit calls.
- No raw provider payloads, smoke outputs, or private sidecar config in Git.

## Acceptance

- The report distinguishes local route success from upstream native support.
- The report gives a concrete future upstream path.
- Future re-checks run the no-live handler self-test before any live smoke.
- Repository validation remains green.

## Result

The local Qwen route remains the provisional default for image cleanup/editing,
but it depends on the workspace-mounted `dashscope_image_edit` handler. Upstream
LiteLLM still appears to lack native DashScope `/v1/images/edits` support at
the audited commit. The next technical step is an explicit upstream/generalize
task if Franck wants to stop carrying the local shim.
