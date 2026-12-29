# Release Checklist

Use this checklist before promoting `dev` to `main` and publishing a release.

## Preconditions

- `dev` and `main` exist on GitHub.
- The release branch is a pull request from `dev` into `main`.
- CI passes on the release pull request.
- `pyproject.toml` has the intended release version.
- `LICENSE` and package license metadata match.
- No provider secrets, non-committed corpora, raw model outputs, or local environment paths are committed.
- `.speculoos/releases/<tag>.yaml` records release evidence when a release tag is planned.

## Local Validation

Run these checks from the repository root:

```bash
python3 -m py_compile src/model_carte/cli.py tests/test_cli.py
python3 -m unittest discover -s tests -v
scripts/model-carte-smoke
```

Build the distribution archives with the Python `build` frontend installed.
Run the tests from the extracted source archive to catch missing files that
are present in the Git checkout. Use an isolated environment for each supported
CI runtime.

```bash
out=$(mktemp -d)
python3 -m build --outdir "$out"
tar -xzf "$out"/model_a_la_carte-*.tar.gz -C "$out"
(
  set -e
  cd "$out"/model_a_la_carte-*/
  PYTHONPATH=src python3 -m unittest discover -s tests -v
  scripts/model-carte-smoke
)
python3 -m venv "$out/venv"
"$out/venv/bin/python" -m pip install --no-deps "$out"/*.whl
"$out/venv/bin/model-carte" --version
```

Run the Speculoos validator when the workspace helper is available:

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
