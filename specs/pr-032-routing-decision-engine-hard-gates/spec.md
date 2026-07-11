# Spec

Model a la Carte should behave like a routing decision engine for task profiles,
not merely a score list. A model that does not declare a task's required
capability is not a valid candidate for that task and must be excluded from the
ranked recommendation set.

## Behavior

- `recommend` filters out models missing any required capability before ranking.
- JSON output reports ineligible models separately with their missing required
  capabilities and profile issues.
- Recorded recommendation runs store only eligible ranked recommendations.
- Markdown reports include an ineligible-profile summary so hard-gated models do
  not disappear silently.
- Existing preferred-capability scoring still applies only after required
  capability eligibility is satisfied.

## OpenClaw Profiles

Add built-in advisory task profiles for recurring OpenClaw decisions:

- repository review;
- OCR/document extraction;
- paper classification;
- cheap subagent;
- risky-action verifier;
- translation;
- UI screenshot review.

The profiles remain advisory. They may name route aliases and evidence types, but
they must not change runtime routing defaults or store secrets.

## Evidence

Committed evidence may summarize:

- local no-secret route-health results;
- existing sanitized image-edit evaluation reports;
- existing LiteLLM route-health summaries;
- generated advisory recommendation reports from this branch.

Raw `.model-carte/` artifacts, provider responses, images, prompts, and private
corpora remain ignored.
