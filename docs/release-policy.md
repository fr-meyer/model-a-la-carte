# Release Policy

Model a la Carte uses a two-step branch and release gate.

## Branch Model

- `dev` is the integration branch and default development target.
- `main` is the stable release branch.
- Feature work starts from current `origin/dev` on a separate branch.
- Agent or parallel work should use a separate Git worktree by default to avoid dirty-tree collisions.
- Human solo work may use a normal branch in the existing clone when the worktree is clean.

Suggested branch names:

- `feat/<short-topic>`
- `fix/<short-topic>`
- `docs/<short-topic>`
- `chore/<short-topic>`
- `speculoos/pr-XXX-<short-topic>`

## Pull Request Model

1. Feature branches open PRs into `dev`.
2. Release promotion opens a separate PR from `dev` into `main`.
3. Every PR into `main` is a release promotion and must include a release plan.
4. Tags are created only after the promotion PR lands on `main`.

## Versioning

Use SemVer-style annotated Git tags:

- `v0.MINOR.0` for meaningful new features or milestones.
- `v0.MINOR.PATCH` for bugfixes, hardening, documentation that affects use, or release-process fixes.
- `v1.0.0` only once the CLI/API, route policy, and evaluation workflow are stable enough for broader reuse.

The first stable tag should wait until there is a useful feature beyond the package baseline, likely after the route smoke harness and basic CI are in place.

## Release Evidence

A release promotion must record:

- source and target branches;
- proposed version/tag and previous tag;
- merged feature PRs included in the release;
- validation commands and results;
- release notes source;
- final `main` target SHA;
- annotated tag object SHA;
- GitHub Release URL.

Stable release tags are immutable in practice. If a release is wrong, fix forward with a new version.
