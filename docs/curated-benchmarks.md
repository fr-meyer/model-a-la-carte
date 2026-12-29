# Curated benchmark snapshots

Use `benchmark-import` for a local JSON snapshot of one benchmark version.
The example below uses synthetic data. Supply a public source URL without
credentials, a query or a fragment. The CLI does not fetch it.

```json
{
  "benchmark_version": "v1",
  "source_date": "2026-06-10",
  "health": "unreviewed",
  "data": [{"model_id": "qwen/qwen3.7-max", "pass_rate": 0.5}]
}
```

```bash
scripts/model-carte benchmark-import --source-type swe-bench-verified \
  --file snapshot.json --source-url https://example.invalid/benchmark \
  --captured-at 2026-06-11T09:00:00Z --dry-run
```

Remove `--dry-run` to store matching scores. Use `score` or the metric below,
normalized to a fraction from 0 to 1. Unknown or ambiguous model aliases are
reported under `unmatched`. Repeated rows for the same model fail the import.

| Source type | Metric |
| --- | --- |
| `bridgebench`, `terminal-bench` | `success_rate` |
| `swe-bench`, `swe-bench-verified`, `swe-bench-pro` | `pass_rate` |
| `bfcl` | `function_call_accuracy` |
| `tau-bench` | `task_success` |
| `ocrbench` | `ocr_accuracy` |
| `docvqa` | `answer_accuracy` |
| `mmmu-visual-reasoning`, `mmbench` | `accuracy` |

The newest capture per model, benchmark, version and metric is shown only
for tasks with the matching selector ID and metric. Existing custom task
files retain their selectors. The optional `health` field accepts `unreviewed`
(default), `reviewed`, `disputed` or `contamination`. SWE-bench Pro always
shows the project's task-validity audit warning. Evidence older than 90 days
by source date is marked stale when recommendations are generated.
These scores provide context only. They do not affect fit or replace local evaluations.
