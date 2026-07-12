1. Create the PR-035 feature branch from clean `dev`.
2. Add `policy-lint` as a local CLI command for advisory policy JSON bundles.
3. Implement bundle checks for schema, guardrails, live write flags, profiles,
   task policy coverage, local eval evidence, and private payload fields.
4. Add a tiny committed valid fixture plus regression tests for accepted and
   blocked bundles.
5. Add smoke coverage against a freshly generated advisory bundle.
6. Document the lint command and advisory boundaries.
7. Run py_compile, unit tests, smoke, diff check, and Speculoos validation.
8. Commit, publish through the approved broker path, and open a PR if all gates
   pass.
