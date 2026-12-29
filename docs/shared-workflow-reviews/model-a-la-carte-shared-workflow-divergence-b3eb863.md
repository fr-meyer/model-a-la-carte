# Shared workflow divergence review for `fr-meyer/model-a-la-carte`

Shared source: `fr-meyer/agent-toolkit` at `b3eb863a5f5a21e31a5d9a0cadb7d542bff30a3a`
Target branch: `dev`

## 1. Scope

The comparison covers these workflow files.

- `templates/starter-workflows/pullfrog.yml` -> `.github/workflows/pullfrog.yml`

## 2. Verified diff facts

### `.github/workflows/pullfrog.yml`
- Pinned action or workflow refs differ: current=[], candidate=['d23441a48e516b6c34aea4fa41551a30e30af803', '25a837a2b078177c3acdce790506d1fd1acedd82'].
- The starter explicitly sets `persist-credentials: false`. The current file omits this literal setting.
- The starter explicitly sets `push: disabled`. The current file omits this literal setting.
- The starter explicitly sets `shell: restricted`. The current file omits this literal setting.
- The starter explicitly sets `progress_comments: disabled`. The current file omits this literal setting.

## 3. Decision for maintainers

The current files differ from every revision of the listed starter paths in the selected source history.
The comparison checks literal settings. Runtime defaults and repository policy may differ.

Which settings should this repository keep? Would any of the starter settings warrant a separate proposal?
This manual comparison leaves workflows unchanged. It does not enable automatic updates.
