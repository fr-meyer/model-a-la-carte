# Plan

1. Create a Speculoos task for the image evidence refresh.
2. Add the missing Gemini 3.1 Flash Image model profile and aliases.
3. Import dated official image-pricing snapshots for Gemini, Qwen, FLUX, and GPT Image 2 into the ignored local registry.
4. Import curated image-editing benchmark snapshots into the ignored local registry.
5. Record a recommendation run for `image-cleanup-inpainting-v1`.
6. Move latest pricing/benchmark lookup ahead of scoring so imported evidence can affect fit-score components.
7. Normalize official image pricing against task cost constraints and normalize benchmark metrics into quality/speed components.
8. Keep benchmark-only per-image cost estimates out of cost scoring unless a dated official pricing snapshot exists for the same model.
9. Regenerate the Markdown report from that recorded run.
10. Fix report rendering if imported evidence is contradicted by stale seed-profile issue wording or vague missing-evidence labels.
11. Fix source aliasing where a distinct provider SKU could be accidentally attached to a different local profile.
12. Validate with compile checks, unit tests, smoke test, diff check, and Speculoos validation.

## Evidence Boundary

Committed files may reference source families, run IDs, and ignored artifact paths. They must not include provider keys, raw authenticated payloads, private image inputs, generated image outputs, or user-specific use-case details.
