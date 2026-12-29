# Plan

1. Start from clean `dev` and create
   `feature/pr-029-dashscope-image-edit-durability`.
2. Audit upstream LiteLLM docs and source for DashScope image-edit support.
3. Cross-check Alibaba Qwen Image Edit API limits used by the local handler.
4. Harden the workspace-mounted handler with explicit input/byte limits.
5. Add a no-live handler self-test in the workspace ops tree.
6. Update the LiteLLM runbook with the self-test-before-live-smoke workflow.
7. Commit sanitized Model a la Carte Speculoos metadata and report.
8. Validate compile, unit tests, smoke script, diff check, and Speculoos task
   metadata.
9. Publish a PR to `dev` if validation is green.

## Evidence Handling

No new live provider calls are part of this task. The only local runtime changes
are in the OpenClaw workspace ops tree:

```text
/home/node/.openclaw/workspace-franck/docker/openclaw-litellm/
```

Do not commit raw LiteLLM sidecar config, provider keys, provider responses, or
generated image artifacts to Model a la Carte.
