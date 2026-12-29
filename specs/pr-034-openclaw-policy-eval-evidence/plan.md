1. Create the PR-034 feature branch from clean `dev`.
2. Add local eval result tables and a small JSON payload contract.
3. Implement `eval-import` as an offline importer over sanitized aggregate
   metrics.
4. Feed matching local eval metrics into recommendation scoring ahead of public
   benchmark priors.
5. Surface eval summaries and missing-eval gaps in recommendation JSON,
   Markdown reports, and `openclaw-policy` bundles.
6. Commit tiny sanitized fixtures and unit tests for ranking movement and
   no-write guardrails.
7. Regenerate the OpenClaw advisory policy artifact from an isolated no-secret
   registry after importing the fixture.
8. Run py_compile, unit tests, smoke, diff check, and Speculoos validation.
9. Commit, publish through the approved broker path, and open PR #34 if all
   gates pass.
