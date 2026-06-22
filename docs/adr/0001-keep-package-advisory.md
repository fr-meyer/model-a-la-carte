# ADR-001: Keep the Package Advisory

Status: Accepted

Date: 2026-06-22

## Context

Model a la Carte is a local workbench for choosing models by task. It sits near several external layers: OpenClaw runtime configuration, LiteLLM routes, GitHub/Speculoos project state, Vibe status UI, host deployment helpers, and schedulers.

Those layers are useful operational surfaces, but they also carry private state, credentials, live routing defaults, and host-specific behavior.

## Decision

The package remains advisory by default. It can:

- read local registry, source, benchmark, pricing, and route metadata;
- emit secret-safe diagnostics, plans, reports, and local ignored artifacts;
- provide scheduler-ready or integration-ready commands;
- record Speculoos metadata for project traceability.

It must not, by default:

- change live OpenClaw model defaults;
- write LiteLLM or OpenClaw runtime configuration;
- install cron/systemd timers;
- restart or deploy host services;
- mutate Vibe/GitHub surfaces except through explicit project workflow actions;
- commit private memory, provider credentials, or raw private model outputs.

External-layer mutations require a separate, explicit action and must stay outside normal recommendation, report, smoke, eval, and refresh commands.

## Consequences

The CLI may feel conservative, but it remains repeatable in local and CI environments without provider keys. Operational automation should start as a plan or dry-run, then graduate to explicit external-layer work only when approved.
