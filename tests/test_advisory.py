from __future__ import annotations

import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from model_carte import cli


class RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "registry.sqlite"
        self.payload = json.loads((HERE / "fixtures" / "route-observations.json").read_text())
        self.rows = self.payload["observations"]
        self.call("init")

    def call(self, *args, error=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--root", str(self.root), "--db", str(self.db), *args])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        return err.getvalue() if error else json.loads(out.getvalue() or "null")

    def ingest(self, *args, error=False):
        source = self.root / "observations.json"
        source.write_text(json.dumps(self.payload))
        return self.call("route-import", "--input", str(source), *args, error=error)

    def report(self, *args, when="2026-07-13T10:00:00Z"):
        return self.call("route-advisory", "--as-of", when, *args)["profiles"]

    def test_dry_run_idempotence_and_offset_conflict(self):
        before = self.db.read_bytes()
        self.assertEqual(self.ingest("--dry-run")["new_observations"], 3)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(self.ingest()["new_observations"], 3)
        self.payload["captured_at"] = "2026-07-13T19:00:00+09:00"
        self.assertEqual(self.ingest()["unchanged"], 3)
        self.rows[0]["route"] = "example/new"
        self.rows[1]["ready"] = False
        self.assertIn("conflicting", self.ingest(error=True))
        self.assertEqual(len(self.report()["reviewer"]["routes"]), 3)

    def test_reject_unsafe_or_invalid_batch_without_echo_or_partial_write(self):
        original = self.rows[-1]
        for bad in [{"model_id": "not-seeded"}, {"prompt": "private-value"}, {"provider": "https://private-value"},
                    {"ready": 1}, {"route": "sk-private-value"}, {"role": []}, {"tasks": 0},
                    {"role": "main", "tasks": 2, "successes": 3}, {"role": "main", "latency_ms": float("nan")},
                    {"role": "main", "tasks": 2, "successes": True}, {"role": "main", "latency_ms": -1}]:
            self.rows[-1] = {**original, **bad}
            self.assertNotIn("private-value", self.ingest(error=True))
        self.rows[-1] = original
        self.payload["sanitized"] = False
        self.ingest(error=True)
        self.payload["sanitized"] = True
        self.payload["captured_at"] = "2026-07-13"
        self.ingest(error=True)
        self.assertFalse(self.report()["reviewer"]["routes"])

    def test_role_scoping_privacy_capability_and_missing_evidence(self):
        self.rows[-1].update(ready=True)
        self.ingest()
        reports = self.report()
        self.assertEqual(set(reports), {"main", "coding", "reviewer", "cheap-subagent", "long-context"})
        self.assertIsNone(reports["coding"]["selection"]["best_runnable"])
        self.assertIn("privacy_unknown", reports["coding"]["routes"][0]["gates"])
        self.assertIn("missing_capabilities", reports["cheap-subagent"]["routes"][0]["gates"])
        self.assertIsNone(reports["reviewer"]["selection"]["cheapest_acceptable"])
        only = self.report("--role", "reviewer", "--allow-provider", "google")
        self.assertEqual(only["reviewer"]["selection"]["best_runnable"]["route"], "example/flash")
        self.assertIsNone(self.report("--privacy", "private", "--allow-provider", "google")
                          ["reviewer"]["selection"]["best_fit"])

    def test_local_eval_cost_includes_corrections_and_shared_budget(self):
        self.call("eval-import", "--file", str(HERE / "fixtures/openclaw_eval_results/openclaw-policy-eval-results.json"))
        self.ingest()
        original = self.db.read_bytes()
        out = self.root / "review.md"
        with patch.object(cli, "credential_signal", side_effect=AssertionError), \
             patch.object(cli, "route_diagnostics", side_effect=AssertionError):
            report = self.report()["reviewer"]
            self.call(
                "route-advisory", "--as-of", self.payload["captured_at"], "--format", "markdown", "--output", str(out))
        self.assertEqual(original, self.db.read_bytes())
        self.assertIn("shared_budget_domain", report["resilience_warnings"])
        self.assertEqual(report["selection"]["cheapest_acceptable"]["route"], "example/qwen")
        self.assertEqual(report["selection"]["premium_difficult"]["route"], "example/qwen")
        qwen = next(r for r in report["routes"] if r["route"] == "example/qwen")
        self.assertAlmostEqual(qwen["usd_per_success"], 0.02)
        self.assertTrue(qwen["local_eval"])
        self.assertIn("example/qwen", out.read_text())

    def test_backfill_and_newer_shared_readiness_supersede_older_success(self):
        self.ingest()
        self.rows[:] = [{"model_id": "qwen3-7-max", "route": "example/qwen", "provider": "dashscope",
                        "ready": False, "privacy": "private"}]
        for stamp in ("2026-07-13T10:00:01Z", "2026-07-13T09:59:59Z"):
            self.payload["captured_at"] = stamp
            self.ingest()
        flags = ("--privacy", "private", "--role", "reviewer")
        self.assertIsNotNone(self.report(*flags)["reviewer"]["selection"]["best_runnable"])
        after = self.report(*flags, when="2026-07-13T10:00:02Z")
        self.assertIsNone(after["reviewer"]["selection"]["best_runnable"])
        self.assertIsNone(self.report(when="2026-07-30T00:00:00Z")["reviewer"]["selection"]["best_fit"])

    def test_benchmark_only_model_never_becomes_runnable(self):
        self.rows[-1].update(ready=True, privacy="private")
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE models SET status='benchmark_only' WHERE id=?", (self.rows[-1]["model_id"],))
        db.close()
        self.ingest()
        review = self.report()["reviewer"]
        self.assertIsNone(review["routes"][-1]["fit"])
        self.assertIn("unverified_candidate", review["routes"][-1]["gates"])
        self.assertIsNone(self.report()["main"]["selection"]["best_runnable"])

    def test_failed_routes_and_missing_cost_remain_unknown(self):
        self.rows[0]["successes"] = 0
        del self.rows[1]["correction_usd"]
        self.ingest()
        report = self.report()["reviewer"]
        self.assertEqual(report["selection"]["best_runnable"]["route"], "example/flash")
        self.assertTrue(all(row["usd_per_success"] is None for row in report["routes"]))
        self.assertIn("single_runnable_route", report["resilience_warnings"])
        self.assertIn("registry", self.call("route-advisory", "--output", str(self.db), error=True))

    def test_budget_excludes_unknown_costs_and_fallbacks_obey_gates(self):
        self.ingest()
        profile = self.report("--max-usd-per-success", "0.03")["reviewer"]
        self.assertEqual(profile["selection"]["best_runnable"]["route"], "example/qwen")
        self.assertEqual(profile["fallback_order"], [])
        self.assertEqual(len(self.report()["reviewer"]["fallback_order"]), 1)
        self.assertIn("cost_unknown", self.report("--max-usd-per-success", "1")["main"]["routes"][0]["gates"])
        self.call("route-advisory", "--max-usd-per-success", "nan", error=True)

    def test_local_task_capability_gates_and_decimal_budget_boundary(self):
        self.rows[0].update(tasks=1, successes=1, spend_usd=0.1, correction_usd=0.2)
        self.ingest()
        choices = self.report("--max-usd-per-success", "0.3")["reviewer"]["routes"]
        self.assertNotIn("over_budget", next(r for r in choices if r["route"] == "example/qwen")["gates"])
        path = self.root / "task-specs" / "openclaw-repo-review-v1.json"
        spec = json.loads(path.read_text())
        spec["required_capabilities"].append("custom_requirement")
        path.write_text(json.dumps(spec))
        self.assertIsNone(self.report()["reviewer"]["selection"]["best_fit"])
        self.call("route-advisory", "--as-of", "2026-07-13T00:00:00+01:60", error=True)
