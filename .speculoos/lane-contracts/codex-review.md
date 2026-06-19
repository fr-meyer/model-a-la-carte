# Codex Review Lane

Codex may implement and review local package changes, run tests, and update repo-local Speculoos metadata.

Codex must not:

- push to GitHub without explicit approval;
- deploy or restart host Docker/Vibe without explicit approval;
- commit secrets, raw private outputs, or OpenClaw memory exports;
- change live OpenClaw routing defaults.

