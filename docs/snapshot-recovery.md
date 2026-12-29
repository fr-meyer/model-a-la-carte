# Recover and verify evidence

Use an initialized registry and a local filesystem that supports hard links.
Run the following commands from the repository root. The first two commands
inspect local state. The third can use the configured free metadata quota.

```sh
scripts/model-carte source-doctor --source artificial-analysis --pretty
scripts/model-carte source-refresh --source artificial-analysis --dry-run --pretty
scripts/model-carte source-refresh --source artificial-analysis --pretty
scripts/model-carte recommend --task coding-v1 --weight speed=0 --pretty
scripts/model-carte report coding-v1
```

## What counts as complete

The [Artificial Analysis free list](https://artificialanalysis.ai/data-api/docs/reference)
uses one-based pages. Each consumes a request. The CLI checks page order, size,
total pages, tier, index version, terminal flag and unique model IDs. It stops
at 100 pages. A partial response cannot become a daily snapshot. A saved
snapshot combines all rows with terminal pagination and a page count.
Use the generated import command to retain the capture time.

Files are written and synced in the destination directory before publication.
A colliding name gets a numeric suffix. A complete file can survive a failed
database commit. Repeat the regular refresh to import it without another
network request. An import receipt commits alongside the scores. Replaying
the same snapshot cannot add scores twice. A later UTC capture wins over a
backfill. A sequence distinguishes repeated captures at the same instant.
The cleanup command reserves the most recent valid copy when retention is
positive. Check its dry run before requesting deletion.

A scheduled refresh holds a local file lock for the running stage. It releases
on exit, including after a crash once the last holder exits. A pre-existing
manual lock directory still stops the job. Inspect the stage summary for
failures. If the authenticated OpenRouter catalog returns 404, the CLI retries
the public catalog once without authorization and labels its scope. Other
HTTP errors propagate. The public catalog excludes account-specific presets.

## How to read speed

The [provider data conventions](https://artificialanalysis.ai/data-api/docs)
distinguish a missing measurement from zero. For Performance v3 the picker
uses mean throughput, then mean first-answer latency, then first-token latency.
Only historical observations captured before 2026-12-10 without a v3 field
can supply legacy medians. A matched model with missing measurements uses its
seed prior. An omitted or ambiguously matched model keeps earlier evidence
with its original date. No alias conflict is resolved by choosing the first row.

The speed weight controls the effect on fit. Zero excludes speed, normalizes
the remaining weights and preserves the reason for the displayed value.
At least one weight must be positive. Recorded runs keep their task settings,
eligibility and scores in one SQLite transaction. Use a unique run ID and
`report --run-id ID` to reproduce a specific decision. A missing JSON summary
does not prevent rendering a newly recorded run. Legacy runs retain their
existing summary fallback.
