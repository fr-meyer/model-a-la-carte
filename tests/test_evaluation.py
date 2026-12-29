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

REVIEW = "openclaw-repo-review-v1"
FIXTURE = HERE / "fixtures" / "openclaw_eval_results" / "openclaw-policy-eval-results.json"


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "registry.sqlite"
        self.path = self.root / "evaluation.json"
        self.payload = json.loads(FIXTURE.read_text())
        self.profile = self.payload["profiles"][0]
        self.payload["profiles"] = [self.profile]
        self.row = self.profile["results"][0]
        self.profile["results"] = [self.row]
        self.call("init")

    def call(self, *args, error=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--root", str(self.root), "--db", str(self.db), *args])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        return err.getvalue() if error else json.loads(out.getvalue() or "null")

    def ingest(self, *args, error=False):
        self.path.write_text(json.dumps(self.payload))
        return self.call("eval-import", "--file", str(self.path), *args, error=error)

    def fit(self):
        with sqlite3.connect(self.db) as db:
            db.row_factory = sqlite3.Row
            model = db.execute("SELECT * FROM models WHERE id = ?", ("qwen3-7-max",)).fetchone()
            return cli.route_fit(db, model, cli.DEFAULT_TASK_SPECS[REVIEW])

    def policy(self, *args):
        return self.call("openclaw-policy", "--profile", REVIEW, "--limit", "100", *args)

    def test_replay_offset_order_and_atomic_conflict(self):
        before = self.db.read_bytes()
        self.assertEqual(self.ingest("--dry-run")["imported_scores"], 3)
        self.assertEqual(self.db.read_bytes(), before)
        self.profile["captured_at"] = "2026-07-12T09:00:00.1+09:00"
        report = self.ingest()
        self.assertEqual(report["source_type"], "sanitized_fixture")
        self.assertEqual(report["imported_scores"], 3)
        self.profile["captured_at"] = "2026-07-12T00:00:00.100000Z"
        replay = self.ingest()
        self.assertEqual((replay["imported_scores"], replay["unchanged_scores"]), (0, 3))
        self.assertFalse(replay["writes"]["eval_result_tables"])
        self.row["metrics"]["merge_safety"] = 0.25
        self.profile["results"].insert(0, {**self.row, "model_id": "gemini-3-5-flash"})
        self.assertIn("conflicting", self.ingest(error=True))
        self.assertIn("conflicting", self.ingest("--dry-run", error=True))
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM eval_result_scores").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT captured_at FROM eval_result_sets").fetchall(),
                             [("2026-07-12T00:00:00.100000+00:00",)])
            # Existing registries may contain original offset strings.
            db.execute("UPDATE eval_result_scores SET extracted_at = '2026-07-11T18:00:00.1-06:00'")
        self.profile["results"] = [self.row]
        self.profile["captured_at"] = "2026-07-12T00:00:00Z"
        self.ingest()
        self.assertAlmostEqual(self.fit()["quality"], (96 + 96 + 95) / 3, places=3)

    def test_undated_replay_does_not_refresh_a_named_run(self):
        del self.payload["captured_at"]
        with patch.object(cli, "now", return_value="2026-07-12T00:00:00Z"):
            first = self.ingest()
        with patch.object(cli, "now", return_value="2026-07-13T00:00:00Z"):
            replay = self.ingest()
        self.assertEqual(replay["captured_at"], first["captured_at"])
        self.assertEqual(replay["unchanged_scores"], 3)

    def test_legacy_fixture_label_and_ambiguous_alias(self):
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE models SET canonical_name = 'Shared' WHERE id IN ('qwen3-7-max', 'gemini-3-5-flash')")
        self.row["model_id"] = "Shared"
        self.assertIn("ambiguous", self.ingest(error=True))
        self.row["model_id"] = "qwen3.7-max-2026-06-08"
        self.assertEqual(self.ingest()["matched_models"], ["qwen3-7-max-2026-06-08"])
        self.assertFalse(self.fit()["local_eval"])
        self.row["model_id"] = "qwen3-7-max"
        self.ingest()
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE eval_result_sets SET source_type = 'sanitized-openclaw-eval'")
        self.assertEqual(self.ingest()["unchanged_scores"], 3)
        self.assertEqual(self.fit()["local_eval_sources"], ["sanitized_fixture"])

    def test_primary_identity_and_in_batch_alias_conflict(self):
        for name in ("wrong-provider/qwen3-7-max", "qwen3-7-max-2026-12-24"):
            self.row["model_id"] = name
            self.assertEqual(self.ingest()["unmatched"], [name])
        self.row["model_id"] = "qwen3-7-max"
        self.row["source_model_id"] = "gemini-3-5-flash"
        self.assertIn("conflicting", self.ingest(error=True))
        del self.row["source_model_id"]
        self.profile["results"].append({**self.row, "model_id": "qwen3_7_max", "pass_count": 0})
        self.assertIn("conflicting", self.ingest(error=True))
        self.assertFalse(self.fit()["local_eval"])
        self.profile["results"][1]["pass_count"] = self.row["pass_count"]
        self.assertEqual(self.ingest()["unchanged_scores"], 3)

    def test_invalid_aggregates_reject_whole_batch(self):
        before = self.db.read_bytes()
        for bad in [
            {"model_id": ""}, {"model_id": 42}, {"notes": "sk-example-private-value"}, {"raw_input": "private-value"}, {"notes": {}},
            {"metrics": {}}, {"metrics": {"prompt": 0.8}}, {"metrics": {" ": 1}},
            {"case_count": None}, {"case_count": 0}, {"case_count": True}, {"pass_count": -1},
            {"pass_count": 6}, {"case_count": 2.5}, {"pass_count": "5"}, {"case_count": 2**63},
            {"metrics": {"merge_safety": 2}, "unit": "fraction"}, {"unit": "seconds"},
            *({"metrics": {"merge_safety": value}}
              for value in (True, "0.1", 101, -0.1, None, float("inf"), float("nan"), 10**400)),
        ]:
            with self.subTest(bad=bad):
                self.profile["results"] = [self.row, {**self.row, **bad}]
                self.assertNotIn("private-value", self.ingest(error=True))
        self.profile["results"] = [self.row]
        for stamp in ("2026-07-11", "2026-07-12T00:00:00", "2026-02-30T10:00:00Z", 10, None):
            self.profile["captured_at"] = stamp
            self.ingest(error=True)
        del self.profile["captured_at"]
        self.ingest("--captured-at", "not-a-date", error=True)
        self.ingest("--source-type", "relabelled", error=True)
        self.payload["source"]["url"] = "https://example.org/report?token=private-value"
        self.assertNotIn("private-value", self.ingest(error=True))
        self.path.write_text('{"profiles": [], "profiles": []}')
        self.assertIn("duplicate", self.call("eval-import", "--file", str(self.path), error=True))
        self.assertEqual(self.db.read_bytes(), before)

    def test_qualification_uses_only_weighted_profile_quality(self):
        self.row["metrics"] = {"latency_ms": 304.2, "label_accuracy": 0.9}
        self.ingest()
        self.assertFalse(self.fit()["local_eval"])
        self.assertEqual(self.fit()["local_eval_sources"], [])
        policy = self.policy()
        profile = policy["profiles"][0]
        evidence = profile["local_eval_evidence"]
        self.assertTrue(evidence["scores_present_model_ids"])
        self.assertFalse(evidence["used_as_fit_score_input"])
        self.assertEqual(cli.lint_openclaw_policy_bundle(policy)["facts"]["profiles_missing_local_eval"], [REVIEW])
        # A hand-edited summary cannot turn diagnostic values into quality.
        evidence["used_as_fit_score_input"] = True
        strict = cli.lint_openclaw_policy_bundle(policy, require_local_eval=True)
        self.assertIn("local_eval_required", [b["id"] for b in strict["blockers"]])

        self.row.update(metrics={"false_positive_rate": 1}, unit="percent")
        self.ingest()
        self.assertEqual(self.fit()["quality"], 99)
        self.assertEqual(self.fit()["local_eval_sources"], ["sanitized_fixture"])
        policy = self.policy()
        self.assertEqual(cli.lint_openclaw_policy_bundle(policy, require_local_eval=True)["blockers"], [])
        rec = next(row for row in policy["profiles"][0]["recommendations"] if row["model_id"] == "qwen3-7-max")
        self.assertEqual({m["source_type"] for m in rec["local_eval_metrics"]}, {"sanitized_fixture"})
        self.assertNotIn("source_url", rec["local_eval_metrics"][0])
        zero = self.policy("--weight", "quality=0")
        zero["profiles"][0]["local_eval_evidence"]["used_as_fit_score_input"] = True
        lint = cli.lint_openclaw_policy_bundle(zero, require_local_eval=True)
        self.assertIn("local_eval_required", [b["id"] for b in lint["blockers"]])

    def test_lint_uses_exported_selectors_for_overridden_profile(self):
        self.row["metrics"] = {"label_accuracy": 0.9}
        self.ingest()
        spec = {**cli.DEFAULT_TASK_SPECS[REVIEW], "benchmark_selectors": [
            {"benchmark": "local eval", "metrics": ["label_accuracy"]},
        ]}
        (self.root / "task-specs" / f"{REVIEW}.json").write_text(json.dumps(spec))
        policy = self.policy()
        profile = policy["profiles"][0]
        self.assertTrue(profile["local_eval_evidence"]["used_as_fit_score_input"])
        self.assertEqual(cli.lint_openclaw_policy_bundle(policy, require_local_eval=True)["blockers"], [])

    def test_lint_distinguishes_omitted_empty_and_malformed_selectors(self):
        self.ingest()
        policy = self.policy()
        profile = policy["profiles"][0]
        task = profile["task_profile"]
        del task["benchmark_selectors"]
        self.assertEqual(cli.lint_openclaw_policy_bundle(policy, require_local_eval=True)["blockers"], [])
        task["benchmark_selectors"] = []
        self.assertTrue(profile["local_eval_evidence"]["used_as_fit_score_input"])
        lint = cli.lint_openclaw_policy_bundle(policy, require_local_eval=True)
        self.assertEqual([b["id"] for b in lint["blockers"]], ["local_eval_required"])
        valid = {"benchmark": "local eval", "metrics": ["merge_safety"]}
        for invalid in (None, {}, [None], [{}], [valid, {"benchmark": 2, "metrics": []}],
                        [{**valid, "metrics": "merge_safety"}], [{**valid, "metrics": ["merge_safety", {}]}]):
            with self.subTest(invalid=invalid):
                task["benchmark_selectors"] = invalid
                lint = cli.lint_openclaw_policy_bundle(policy, require_local_eval=True)
                self.assertIn("profile_benchmark_selectors", [b["id"] for b in lint["blockers"]])
                self.assertEqual(lint["facts"]["profiles_missing_local_eval"], [REVIEW])

    def test_explicit_zero_cases_differs_from_zero_score(self):
        self.row.update(case_count=0, pass_count=0, metrics={"merge_safety": 1})
        self.ingest()
        self.assertFalse(self.fit()["local_eval"])
        self.payload["captured_at"] = "2026-07-13T00:00:00Z"
        self.row.update(case_count=5, metrics={"merge_safety": 0})
        self.ingest()
        self.assertTrue(self.fit()["local_eval"])
        self.assertEqual(self.fit()["quality"], 0)
        self.assertEqual(cli.lint_openclaw_policy_bundle(self.policy(), require_local_eval=True)["blockers"], [])

    def test_registered_quality_metrics_cover_all_task_selectors(self):
        for task, spec in cli.DEFAULT_TASK_SPECS.items():
            for selector in spec["benchmark_selectors"]:
                if selector["benchmark"] != "local eval":
                    continue
                for metric in selector["metrics"]:
                    with self.subTest(task=task, metric=metric):
                        row = {"metric": metric, "score": 0.6, "eval_id": "fixture"}
                        signal = cli.local_eval_quality_signal([row], spec)
                        self.assertEqual(signal is None, metric == "accepted_cost")
