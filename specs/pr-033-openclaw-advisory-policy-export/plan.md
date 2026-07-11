# Plan

1. Reuse the existing recommendation engine to generate per-profile advisory
   recommendations without recording runs by default.
2. Add a CLI command, tentatively `openclaw-policy`, that emits one JSON bundle
   covering one or more OpenClaw profiles.
3. Keep the schema compact and stable:
   - schema/version metadata
   - generation timestamp
   - advisory/no-write guardrails
   - profile summaries
   - recommended candidates and route-readiness groups
   - hard-gate exclusions and evidence gaps
4. Add focused tests for default OpenClaw export, profile filtering, and
   no-secret/no-write guardrails.
5. Update README and architecture docs with the command and boundary.
6. Run unit tests, smoke, diff check, and Speculoos validation.
