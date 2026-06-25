# LiteLLM Image Route Health And Smoke Checks

## Problem

Model a la Carte's image cleanup profile should recommend executable routes through the local LiteLLM control plane. The live `dev` state still allowed Gemini image-editing candidates to appear runnable through direct provider environment variables, while Qwen Image Edit Plus appeared blocked on a direct provider key. That conflicts with the LiteLLM-first execution policy.

## Scope

- Normalize image-editing model route metadata so executable routes use local LiteLLM aliases.
- Keep provider-native route IDs as `provider_reference` metadata for pricing, benchmark, and documentation evidence.
- Dry-check route health for:
  - `gemini-2-5-flash-image-edit`
  - `gemini-3-1-flash-image-edit`
  - `qwen-image-edit-plus`
- Prepare and apply no-secret runtime alias wiring only for the selected local LiteLLM aliases.
- Run tiny live image-route smokes with non-sensitive synthetic inputs if the runtime route is healthy.

## Non-Goals

- Do not add new provider API keys.
- Do not change text/chat fallback defaults.
- Do not broaden the model-selection architecture.
- Do not commit raw generated images, masks, prompt payloads, provider responses, or paid-call artifacts.
- Do not expose LiteLLM endpoints, credential material, credential-reference paths, or provider secrets.

## Acceptance

- Image API candidates expose `local_litellm_alias` execution routes first.
- Provider-native image routes are represented as metadata-only `provider_reference` routes.
- `route-health` reports image candidates as `needs_route` until the matching LiteLLM alias is configured.
- `route-health` reports Qwen/Gemini image candidates as `runnable_now` once their LiteLLM aliases are configured.
- Runtime config changes are documented as a no-secret diff before live smokes.
- Live smoke artifacts stay private/ignored and use only synthetic non-sensitive inputs.

## Live Smoke Finding

Dry route-health is configuration-level: after the runtime aliases were added, all three target image models became `runnable_now` through local LiteLLM aliases. The live smoke layer found a narrower provider-support boundary: Gemini image generation worked through LiteLLM, while Qwen Image Edit Plus reached DashScope but LiteLLM returned `image edit is not supported for dashscope` for `/v1/images/edits`.
