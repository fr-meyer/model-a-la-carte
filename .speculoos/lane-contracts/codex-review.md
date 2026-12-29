# Codex Review Lane

Codex may implement and review local package changes, run tests, and update repo-local Speculoos metadata.

Codex must not:

- push to GitHub without explicit approval;
- deploy or restart host Docker/local cockpit without explicit approval;
- commit secrets, raw outputs, or runtime state exports;
- change live runtime routing defaults.

