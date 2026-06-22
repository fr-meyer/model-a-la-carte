# Release Checklist

Use this checklist before promoting `dev` to `main` and publishing a release.

## Preconditions

- `dev` and `main` exist on GitHub.
- The release branch is a pull request from `dev` into `main`.
- CI passes on the release pull request.
- `pyproject.toml` has the intended release version.
- `LICENSE` and package license metadata match.
- No provider secrets, private OpenClaw memory, raw private model outputs, or local environment paths are committed.
- `.speculoos/releases/<tag>.yaml` records release evidence when a release tag is planned.

## Local Validation

Run these checks from the repository root:

```bash
python3 -m py_compile src/model_carte/cli.py tests/test_cli.py
python3 -m unittest discover -s tests -v
scripts/model-carte-smoke
```

Run the Speculoos validator when the OpenClaw workspace helper is available:

```bash
scripts/speculoos-loop validate --repo <repo> --task <task-id> --json
```

## Release Steps

1. Open a release pull request from `dev` into `main`.
2. Record the included feature PRs and validation evidence.
3. Merge the release pull request only after CI and local checks pass.
4. Create an annotated SemVer tag on the merged `main` commit.
5. Publish the GitHub Release from that tag.
6. Verify that the GitHub Release points at the intended `main` commit.

Do not move or recreate a published stable tag. Fix forward with a new version.
