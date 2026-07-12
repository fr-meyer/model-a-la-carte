# OpenClaw Policy Eval Evidence

## Goal

Make OpenClaw advisory policy bundles less theoretical by allowing Model a la
Carte to import small sanitized local eval summaries for OpenClaw task profiles.

The feature remains advisory-only. It must not call providers or write
OpenClaw, LiteLLM, Gateway, provider routes, schedulers, credentials, or live
runtime defaults.

## Requirements

- Define a tiny eval-result JSON contract for OpenClaw task profiles.
- Add `model-carte eval-import` for offline aggregate eval metrics.
- Store eval evidence separately from public benchmark snapshots.
- Use imported local eval metrics as fit-score evidence for the matching task
  profile.
- Include local eval summaries and gaps in `openclaw-policy` output.
- Add tiny committed sanitized fixtures only; no private corpora, raw prompts,
  model outputs, signed URLs, secrets, or provider payloads.
- Add tests proving local eval evidence can change/annotate recommendations
  without live route writes.
- Regenerate a committed advisory policy artifact with eval-evidence sections.

## Non-Goals

- No provider/API calls.
- No live eval execution against private cases.
- No OpenClaw/LiteLLM/Gateway config writes.
- No runtime default or route changes.
- No release, tag, or `main` promotion.
