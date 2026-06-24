# Image Evidence Refresh, Provider Pricing, and Evidence-Adjusted Ranking

## Goal

Make the image cleanup/inpainting recommendation rely on local Model a la Carte evidence for the current image-editing candidates, instead of a manual external summary or seed-only rank.

## Problem

The image cleanup task profile existed, but the latest all-around Gemini image route was missing from the local registry. The earlier report also lacked dated provider-neutral pricing evidence for Qwen, FLUX, and OpenAI candidates, which made the recommendation too dependent on route readiness and manual interpretation.

After importing the evidence, the rank still used seed priors only. That meant pricing and benchmark snapshots were visible in the report but could not actually move the recommendation order.

## Scope

- Add a model profile and source aliases for Gemini 3.1 Flash Image / Nano Banana 2 image editing.
- Import dated official Gemini image-pricing rows into the local ignored registry.
- Import dated official Qwen, FLUX, and GPT Image 2 pricing rows into the local ignored registry.
- Import curated image-editing benchmark rows into the local ignored registry.
- Regenerate the image cleanup/inpainting report from the local database.
- Use imported official pricing snapshots as cost fit-score inputs.
- Use imported benchmark scores as quality and speed fit-score inputs.
- Fix source matching so the distinct base `qwen-image-edit` price cannot be attached to Qwen Image Edit Plus.
- Keep official OpenAI GPT Image 2 token pricing separate from per-image benchmark cost estimates.
- Use benchmark per-image cost estimates only as fallback when the model has a dated official pricing snapshot but no official per-image unit.
- Render score-component sources in the Markdown report so seed priors, pricing snapshots, and benchmark metrics are distinguishable.
- Keep provider snapshots, generated reports, and real eval assets out of Git.

## Non-Goals

- Do not add or expose provider credentials.
- Do not run paid image model calls.
- Do not change live runtime routing defaults.
- Do not commit raw source snapshots, reports, or private evaluation images.
- Do not invent Qwen Image Edit Plus benchmark scores without a clean dated source.
- Do not treat benchmark-only price estimates as official provider pricing.

## Acceptance Criteria

- Gemini 3.1 Flash Image is present as an image-editing candidate with aliases used by source imports.
- Official Gemini image-pricing rows match local model IDs for Gemini 2.5 Flash Image, Gemini 3.1 Flash Image, and Gemini 3 Pro Image.
- Official Qwen, FLUX, and GPT Image 2 pricing rows match their local model IDs.
- Curated image-editing benchmark rows match known local model IDs without unmatched rows for the curated set.
- The regenerated report shows dated pricing and benchmark evidence for matched rows.
- Imported official pricing affects cost fit-score components when available.
- Imported benchmark metrics affect quality/speed fit-score components when available.
- Benchmark-only per-image estimates do not drive cost scoring unless the model also has a dated official pricing snapshot.
- The regenerated report shows score-component sources for quality, cost, and speed.
- Report wording does not claim `missing_price` for rows that have a dated pricing snapshot.
- Qwen Image Edit Plus is not used as an alias for the distinct base `qwen-image-edit` model price row.
- Existing CLI tests and smoke checks pass.
