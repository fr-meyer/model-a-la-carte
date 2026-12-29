from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROFILES = {
    "openclaw-main-agent-v1", "openclaw-cheap-subagent-v1", "openclaw-tool-agent-v1",
    "repo-coding-v1", "repo-review-v1", "adjudication-factual-v1", "adjudication-risky-action-v1",
    "trajectory-verifier-v1", "ocr-doc-extraction-v1", "paper-classification-v2", "vision-ui-screenshot-v1",
    "image-editing-v1", "translation-localization-v1", "summarization-briefing-v1",
}
UNVERIFIED = {
    "claude-sonnet-5", "mimo-v2-5", "grok-build-0-1", "kimi-k2-7-code", "step-3-7-flash",
    "tencent-hy3-preview", "qwen3-7-max-2026-06-08", "gpt-6.1-sol", "gpt-6-sol", "gpt-5.6-sol",
}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "registry.sqlite"
        self.cli("init")

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-m", "model_carte.cli", "--root", str(self.root), "--db", str(self.db), *args],
            env={**os.environ, "HOME": str(self.root), "PYTHONPATH": str(ROOT / "src"),
                 "OPENAI_API_KEY": "fake-test-key", "ANTHROPIC_API_KEY": "fake-test-key"},
            capture_output=True, text=True, check=True,
        )
        self.assertNotIn("fake-test-key", result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_operational_tasks_are_recommendable_and_have_local_metrics(self):
        profiles = {p["id"]: p for p in self.cli("task-profiles")["profiles"]}
        for profile_id in sorted(PROFILES):
            with self.subTest(profile=profile_id):
                profile = profiles[profile_id]
                self.assertTrue(profile["required_capabilities"])
                self.assertTrue(profile["preferred_capabilities"])
                self.assertTrue(profile["constraints"]["advisory_only"])
                self.assertTrue(any(k.startswith("max_") for k in profile["constraints"]))
                selectors = profile["benchmark_selectors"]
                self.assertTrue(any(s["benchmark"] == "local eval" and s["metrics"] for s in selectors))
                self.assertTrue(any(s["benchmark"] != "local eval" for s in selectors))
                decision = self.cli("recommend", "--task", profile_id, "--no-record", "--limit", "100")
                self.assertTrue(decision["recommendations"])
                self.assertTrue(UNVERIFIED.issubset(decision["eligibility"]["ineligible_model_ids"]))
                self.assertTrue(all(not row["rationale"]["required_missing"] for row in decision["recommendations"]))
        for source, target in [("coding-v1", "repo-coding-v1"), ("openclaw-repo-review-v1", "repo-review-v1")]:
            self.assertEqual(profiles[source]["benchmark_selectors"], profiles[target]["benchmark_selectors"])

    def test_unverified_candidates_are_unscored_even_with_provider_keys_and_no_required_capabilities(self):
        status = self.cli("status")["credential_audit"]
        ids = {r["id"] for r in status if r["route_readiness"] == "benchmark_only"}
        self.assertEqual(ids, UNVERIFIED)
        health = self.cli("route-health")
        self.assertEqual(set(health["route_groups"]["benchmark_only"]), UNVERIFIED)
        self.assertFalse(UNVERIFIED.intersection(health["route_groups"]["runnable_now"]))
        self.assertTrue(all(r["best_route"] is None for r in health["models_detail"] if r["id"] in UNVERIFIED))
        with sqlite3.connect(self.db) as conn:
            rows = conn.execute("""
                SELECT id, route, capabilities_json, input_price_per_million, output_price_per_million
                FROM models WHERE status='benchmark_only'
            """).fetchall()
            for model_id, ref, capabilities, price_in, price_out in rows:
                self.assertEqual(json.loads(capabilities), [])
                self.assertIsNone(price_in)
                self.assertIsNone(price_out)
                if model_id.endswith("-sol"):
                    self.assertEqual(ref, f"openai/{model_id}")
        custom = self.root / "no-requirements.json"
        profile = json.loads((self.root / "task-specs" / "coding-v1.json").read_text())
        profile.update(id="no-requirements", required_capabilities=[])
        custom.write_text(json.dumps(profile))
        result = self.cli("recommend", "--task", str(custom), "--no-record", "--limit", "100")
        excluded = {r["model_id"]: r for r in result["eligibility"]["ineligible_models"]}
        for model_id in UNVERIFIED:
            self.assertEqual(excluded[model_id]["ineligible_reason"], "unverified_candidate")
            self.assertIsNone(excluded[model_id]["diagnostic_score"])

    def test_aliases_preserve_distinct_model_and_snapshot_ids(self):
        expected = {
            "anthropic/claude-sonnet-5": "claude-sonnet-5",
            "anthropic/claude-opus-4.8": "claude-opus-4-8-max",
            "deepseek-v4-flash": "deepseek-v4-flash-max",
            "deepseek-v4-pro": "deepseek-v4-pro-max",
            "xiaomi/mimo-v2.5": "mimo-v2-5",
            "xiaomi/mimo-v2.5-pro": "mimo-v2-5-pro",
            "minimax/minimax-m3": "minimax-m3",
            "z-ai/glm-5.2": "glm-5-2-max",
            "x-ai/grok-build-0.1": "grok-build-0-1",
            "moonshotai/kimi-k2.6": "kimi-k2-6",
            "moonshotai/kimi-k2.7-code": "kimi-k2-7-code",
            "stepfun/step-3.7-flash": "step-3-7-flash",
            "tencent/hy3-preview": "tencent-hy3-preview",
            "qwen/qwen3.7-max-2026-06-08": "qwen3-7-max-2026-06-08",
            "qwen/qwen3.7-max": "qwen3-7-max",
            "openai/gpt-6.1-sol": "gpt-6.1-sol",
            "openai/gpt-6-sol": "gpt-6-sol",
            "openai/gpt-5.6-sol": "gpt-5.6-sol",
        }
        fixture = self.root / "aliases.json"
        fixture.write_text(json.dumps([{"model_id": alias, "input_price_per_million": 1} for alias in expected]))
        result = self.cli("pricing-import", "--file", str(fixture), "--source-type", "official-provider",
                          "--source-url", "https://example.invalid/alias-test", "--dry-run")
        self.assertEqual(result["unmatched"], [])
        self.assertEqual([row["model_id"] for row in result["snapshots"]], list(expected.values()))
