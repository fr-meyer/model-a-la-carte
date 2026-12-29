# Import local evaluation evidence

Start with an initialized registry and a sanitized aggregate file that follows
the [v1 schema](schemas/openclaw-eval-results.schema.json). Keep private cases,
inputs, outputs and credentials outside Git. The importer runs offline.

```sh
scripts/model-carte eval-import --file .model-carte/evals/aggregate.json --dry-run
scripts/model-carte eval-import --file .model-carte/evals/aggregate.json
scripts/model-carte openclaw-policy --profile openclaw-repo-review-v1 --output .model-carte/policy.json
scripts/model-carte policy-lint --file .model-carte/policy.json --require-local-eval
```

Use the exact task and registry model IDs for the measured run. An unambiguous
registered alias also works. Check `unmatched` and `unknown_profiles` before
importing. These rows are skipped. Conflicting identifiers or invalid data
reject the entire batch. Counts are optional non-negative integers. When both
are known, `pass_count` cannot exceed the effective `case_count`.

Supply a public HTTP(S) URL without credentials, query or fragment, or a
repository-relative report path, via `source.url` or `--source-url`. Set
`source.type` to a public label that describes the actual origin. Keep
`sanitized_fixture` examples in a disposable registry. Source labels are
self-reported. A passing lint result cannot verify that a run took place.

Include an ISO timestamp with a UTC offset and at most six fractional digits.
A profile's `captured_at` takes precedence over `--captured-at`, then the file
timestamp. Undated runs use the first import time for that profile, evaluation
ID and source. Use a distinct ID for each run. Replaying identical evidence
increments `unchanged_scores`. Conflicting measurements for one profile, model,
metric and UTC instant roll back the import. The latest instant wins per metric.

Only quality metrics in the task's `local eval` selector contribute to fit.
Use `unit` of `fraction` (0–1) or `percent` (0–100). With no unit, values up to
1 are fractions and larger values are percentages. A zero score counts as
evidence. Zero cases, unscored diagnostics and irrelevant metrics remain
visible but cannot qualify a profile. Strict lint requires at least one ranked
candidate per profile with local quality used at positive weight. Check each
candidate's evidence before considering any routing change.
