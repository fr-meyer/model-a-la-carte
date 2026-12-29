from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from model_carte import cli


class CuratedEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "registry.sqlite"
        self.snapshot = self.root / "snapshot.json"
        self.url = "https://example.invalid/evidence"
        self.payload = {"source_date": "2020-01-01", "benchmark_version": "v1.0",
                        "data": [{"model_id": "qwen/qwen3.7-max", "score": 0.05}]}
        self.invoke("init")

    def invoke(self, *args, expected=0):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--root", str(self.root), "--db", str(self.db), *args])
        self.assertEqual(code, expected, err.getvalue())
        if code == 0:
            return json.loads(out.getvalue())
        self.assertNotIn("private-test-value", err.getvalue() + out.getvalue())

    def ingest(self, family, *flags, capture="2020-01-02T05:00:00.21+02:00", expected=0):
        self.snapshot.write_text(json.dumps(self.payload))
        return self.invoke("benchmark-import", "--source-type", family, "--source-url", self.url,
                           "--captured-at", capture, "--file", str(self.snapshot), *flags, expected=expected)

    def test_supported_sources_match_profiles_and_are_version_specific(self):
        families = {
            "repo-coding-v1": ["bridgebench", "swe-bench", "swe-bench-verified", "swe-bench-pro", "terminal-bench"],
            "openclaw-tool-agent-v1": ["bridgebench", "bfcl", "tau-bench"],
            "ocr-doc-extraction-v1": ["ocrbench", "docvqa"],
            "vision-ui-screenshot-v1": ["ocrbench", "mmmu-visual-reasoning", "mmbench"],
        }
        self.payload["data"][0]["model_id"] = "gemini-3-5-flash"
        for family in sorted({f for names in families.values() for f in names}):
            result = self.ingest(family)
            self.assertEqual(result["matched_models"], ["gemini-3-5-flash"])
            self.assertEqual(result["captured_at"], "2020-01-02T03:00:00.210000+00:00")
        for task, expected in families.items():
            decision = self.invoke("recommend", "--task", task, "--no-record", "--limit", "30")
            model = next(r for r in decision["recommendations"] if r["model_id"] == "gemini-3-5-flash")
            self.assertEqual(set(expected), {r["selector_id"] for r in model["benchmark_scores"]})
            self.assertFalse(model["rationale"]["score_components"]["benchmarks_used_in_score"])

    def test_pro_warning_and_local_evidence_survive_on_screen_and_in_policy(self):
        fixture = ROOT / "tests" / "fixtures" / "openclaw_eval_results" / "openclaw-policy-eval-results.json"
        self.invoke("eval-import", "--file", str(fixture))
        task = "openclaw-repo-review-v1"
        before = self.invoke("recommend", "--task", task, "--no-record")["recommendations"][0]
        self.payload["health"] = "reviewed"
        self.ingest("swe-bench-pro")
        self.payload["benchmark_version"] = "v2"
        self.payload["data"][0] = {"model_id": "qwen3-7-max", "pass_rate": 0.01}
        self.ingest("swe-bench-pro")
        self.payload["data"][0]["pass_rate"] = 0.99
        self.ingest("swe-bench-pro", capture="2020-01-02T02:59:59Z")
        row = self.invoke("recommend", "--task", task)["recommendations"][0]
        self.assertEqual(row["model_id"], "qwen3-7-max")
        self.assertEqual(row["score"], before["score"])
        self.assertTrue(row["rationale"]["score_components"]["local_eval_used_in_score"])
        self.assertEqual({s["benchmark_version"]: s["score"] for s in row["benchmark_scores"]}, {"v1.0": 0.05, "v2": 0.01})
        report = Path(self.invoke("report", task)["report"]).read_text()
        for phrase in ("SWE-bench Pro v2", "audit warning", "stale", "2020-01-01", self.url, "advisory only"):
            self.assertIn(phrase, report)
        profile = self.invoke("openclaw-policy", "--profile", task)["profiles"][0]
        metric = profile["recommendations"][0]["benchmark_metrics"][0]
        self.assertTrue(metric["stale"])
        self.assertIn("audit warning", metric["audit_warning"])

    def test_dry_run_and_unknown_models_leave_registry_unchanged(self):
        self.payload["data"].append({"model_id": "unmapped", "score": 1})
        report = self.ingest("bfcl", "--dry-run")
        self.assertEqual(report["unmatched"], ["unmapped"])
        self.assertEqual(report["imported_scores"], 1)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM benchmark_scores").fetchone()[0], 0)

    def test_bad_provenance_and_duplicate_aliases_cannot_partially_write(self):
        for key, bad in [("source_date", "2020-02-30"), ("source_date", "2020-01-03"), ("benchmark_version", ""),
                         ("health", "approved"), ("benchmark_version", "version\nnewline")]:
            old = self.payload.get(key)
            self.payload[key] = bad
            self.ingest("bridgebench", expected=2)
            if old is None:
                self.payload.pop(key)
            else:
                self.payload[key] = old
        self.ingest("bfcl", capture="2026-01-01T00:00:00", expected=2)
        for row in [{"model_id": "qwen3-7-max", "score": 0.1}, {"model_id": "unknown", "score": True},
                    {"model_id": "unknown", "score": -0.2}, {"model_id": "unknown", "score": float("nan")},
                    {"model_id": "unknown", "score": 78}, {"model_id": "unknown", "score": 1, "raw_output": "private-test-value"}]:
            self.payload["data"].append(row)
            self.ingest("terminal-bench", expected=2)
            self.payload["data"].pop()
        for url in ["relative", "https://example.invalid/?token=private-test-value", "https://user@example.invalid/"]:
            self.url = url
            self.ingest("swe-bench", expected=2)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM benchmark_scores").fetchone()[0], 0)
