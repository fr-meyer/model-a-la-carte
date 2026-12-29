# Compare observed routes

Use `route-import` to store dated aggregates in an initialized registry, then
`route-advisory` to compare routes without reading local credentials, polling a
provider or changing any runtime settings. Use a disposable registry for this
synthetic example.

```sh
tmp=$(mktemp -d)
run_picker() { scripts/model-carte --root "$tmp" --db "$tmp/registry.sqlite" "$@"; }
run_picker init
run_picker eval-import --file tests/fixtures/openclaw_eval_results/openclaw-policy-eval-results.json
run_picker route-import --input tests/fixtures/route-observations.json --dry-run
run_picker route-import --input tests/fixtures/route-observations.json
run_picker route-advisory --role reviewer --as-of 2026-07-13T12:00:00Z
run_picker route-advisory --as-of 2026-07-13T12:00:00Z --format markdown --output "$tmp/routes.md"
```

## Input

Copy the [synthetic batch](../tests/fixtures/route-observations.json). Use public
identifiers and sanitized aggregates only. Remove raw prompts, responses,
account names, endpoints, and credential material before creating the file.
The importer rejects unknown fields and duplicate keys. It cannot establish
whether a label or privacy classification is trustworthy.

Each batch needs a timestamp with UTC offset and the three true safety flags.
Use an exact registry `model_id`, stable `route` label, actual serving `provider`,
`ready` (true, false or null), and highest approved `privacy` class. Optional
`failure_domain` and `budget_domain` identify shared dependencies.

| Role | Task profile |
| --- | --- |
| main | openclaw-main-agent-v1 |
| cheap-subagent | openclaw-cheap-subagent-v1 |
| coding | coding-v1 |
| reviewer | openclaw-repo-review-v1 |
| long-context | long-context-research-v1 |

Omit `role` for readiness shared across roles. Only role-specific observations
can include measured outcomes. Use one common measurement window per comparison.
Supply `tasks` and `successes` together. Tasks count original requests including
failures. `retries` counts extra attempts. `spend_usd` includes all attempts.
`correction_usd` adds human correction cost. Explicit zero means no measured
cost. An omitted value stays unknown. Use end-to-end average `latency_ms`.

Each batch commits atomically. Repetition is a no-op. Conflicting evidence for
the same route, role and UTC instant rejects the batch. Use a new timestamp for
a new observation. The newest applicable observation replaces the entire earlier
row. A role-specific observation wins a tie with a shared observation. The
`--as-of` cutoff applies to route observations only. Fit uses the current
registry, including imported prices, benchmarks and task-specific local evals.

## Reading the result

The report covers observed routes. Omit `--role` to compare all five roles.
Use repeated `--allow-provider` options to limit serving providers. Privacy
clearance rises from `public` (default request) to `private` to `restricted`.
Unknown privacy never qualifies. Exclude unverified candidates, missing
required capabilities, observations aged at least `--max-age-days` (default 7)
and measured success below `--min-success-rate` (default 0.8) or zero.

- **Best fit** ranks eligible routes by task fit regardless of readiness.
- **Best runnable** requires confirmed readiness. Prefer measured outcomes,
  then fit multiplied by the success fraction, lower latency and fewer retries
  per task. Fit and route name break remaining ties.
- **Cheapest acceptable** requires a positive local quality evaluation and
  complete observed costs. It minimizes (spend + corrections) / successes.
- **Premium difficult** chooses the highest effective quality among runnable routes.

An empty selection remains null. Inspect missing evidence and shared failure or
budget domains before relying on a fallback. These choices never activate routes.

Use `--max-usd-per-success 0.30` to cap observed total cost at 30 cents.
Unknown costs cannot qualify under a cap. The fallback list contains only
other qualifying runnable routes. Routes with fewer shared provider, failure
and budget domains come first. Task files in the selected root override
built-in profiles, just as they do for `recommend`.

## Compare the configured chain with the qualifying choices

Set `configured_order` to the one-based position in the observed chain. The
report shows that order separately from its proposed fallback order. It warns
when the entire configured chain shares one provider, even when all candidates
are excluded. Use repeated `--exclude-provider` options for deployment policy.
An exclusion applies to both the serving provider and the registry model
provider, including a model served through an intermediary. It takes priority
over `--allow-provider`. These filters apply to `route-advisory` only.
A configuration hint in `recommend` cannot establish policy clearance.

A role-specific row may contain the following additional observations.

| Field | Interpretation |
| --- | --- |
| `input_tokens`, `output_tokens` | Integer totals covering all attempts for the measured tasks. Both are required for tokens per success. |
| `fallbacks` | Number of fallback attempts in the same task window. |
| `activity` | Aggregate snapshot of sessions updated since `window_start`, with a positive `sessions` count. Optional totals include `input_tokens`, `output_tokens`, `runtime_ms`, `last_run_aborts` and `estimated_usd`. |
| `execution` | Process outcomes since `window_start`, with positive `runs`, a `completed` count and optional `mean_runtime_ms`. |

Both nested objects use a timestamp with UTC offset earlier than capture.
Session snapshots may contain cumulative counters. Avoid summing overlapping
snapshots. An estimate stays separate from observed spend. Process completion
does not establish task success, model readiness or local quality. Neither
nested object enters the score, the success rate or a budget decision.
Omit fields with incomplete coverage.

The JSON report marks a route `blocked` when a gate fails, `measured` when
ready with local evaluation and task outcomes, and `limited` otherwise.
Check `gates`, `missing` and `local_eval_sources` for the basis of that label.
Measured outcomes alone cannot establish correction cost or price validity.
