from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


class ModelCarteCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name) / "model-selection"
        self.db = self.root / "registry.sqlite"

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def run_cli(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        cmd = [
            sys.executable,
            "-m",
            "model_carte.cli",
            "--root",
            str(self.root),
            "--db",
            str(self.db),
            *args,
        ]
        merged_env = os.environ.copy()
        merged_env["PYTHONPATH"] = str(REPO_ROOT / "src")
        if env:
            merged_env.update(env)
        completed = subprocess.run(
            cmd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=merged_env,
            check=False,
        )
        if completed.returncode != 0:
            self.fail(f"command failed: {cmd}\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}")
        return completed

    def test_init_seeds_registry_and_task_spec(self) -> None:
        result = json.loads(self.run_cli("init").stdout)
        self.assertEqual(result["seeded_models"], 14)
        self.assertTrue((self.root / "task-specs" / "paper-classification-v1.json").exists())
        with sqlite3.connect(self.db) as conn:
            model_count = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
            task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        self.assertEqual(model_count, 14)
        self.assertEqual(task_count, 1)

    def test_recommend_records_ranked_rows(self) -> None:
        self.run_cli("init")
        completed = self.run_cli("recommend", "--pretty", env={"GEMINI_API_KEY": "fake-test-key"})
        data = json.loads(completed.stdout)
        self.assertEqual(data["task_id"], "paper-classification-v1")
        self.assertGreaterEqual(len(data["recommendations"]), 3)
        names = [row["model"] for row in data["recommendations"]]
        self.assertIn("Gemini 3.5 Flash", names)
        with sqlite3.connect(self.db) as conn:
            run_count = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
            rec_count = conn.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0]
        self.assertEqual(run_count, 1)
        self.assertGreaterEqual(rec_count, 3)

    def test_doctor_reports_readiness_without_secret_values(self) -> None:
        self.run_cli("init")
        doctor = json.loads(self.run_cli("doctor", "--pretty", env={"GEMINI_API_KEY": "fake-test-key"}).stdout)
        self.assertEqual(doctor["models"], 14)
        encoded = json.dumps(doctor)
        self.assertNotIn("fake-test-key", encoded)
        self.assertIn("GEMINI_API_KEY", doctor["current_env_ready"])
        self.assertIn("OPENAI_API_KEY", doctor["missing_direct_env_names"])
        self.assertEqual(doctor["unknown_credential_routes"], [])
        self.assertIn("profile_issue_summary", doctor)
        self.assertIn("litellm", doctor)
        self.assertFalse(doctor["litellm"]["used_as_fit_score_input"])
        self.assertNotIn("env-file:", encoded)
        self.assertFalse(any(key.startswith("bridgeable") for key in doctor))
        gemini = [row for row in doctor["models_detail"] if row["id"] == "gemini-3-5-flash"][0]
        self.assertIn("local_litellm_alias", {route["layer"] for route in gemini["routes"]})
        qwen = [row for row in doctor["models_detail"] if row["id"] == "qwen3-7-max"][0]
        self.assertIn("local_litellm_alias", {route["layer"] for route in qwen["routes"]})
        self.assertFalse(any(str(route["layer"]).endswith("_env") for route in qwen["routes"]))

    def test_recommend_exposes_task_profile_issues(self) -> None:
        self.run_cli("init")
        data = json.loads(self.run_cli("recommend", "--pretty", "--limit", "14").stdout)
        qwen_plus = [row for row in data["recommendations"] if row["model_id"] == "qwen3-7-plus"][0]
        self.assertIn(
            "missing_declared_required_capability:document_reasoning",
            qwen_plus["rationale"]["profile_issues"],
        )
        self.assertEqual(
            qwen_plus["rationale"]["required_capability_status"]["document_reasoning"],
            "missing_from_profile",
        )
        self.assertFalse(qwen_plus["rationale"]["score_components"]["availability_used_in_score"])
        self.assertIn("route_groups", data)
        self.assertIn("route_readiness", qwen_plus)

    def test_route_readiness_does_not_change_fit_rank(self) -> None:
        self.run_cli("init")
        without_keys = json.loads(self.run_cli("recommend", "--pretty", "--limit", "14", "--no-record").stdout)
        with_keys = json.loads(
            self.run_cli(
                "recommend",
                "--pretty",
                "--limit",
                "14",
                "--no-record",
                env={
                    "GEMINI_API_KEY": "fake-gemini-key",
                    "OPENROUTER_API_KEY": "fake-openrouter-key",
                    "MIMO_API_KEY": "fake-mimo-key",
                },
            ).stdout
        )
        self.assertEqual(
            [row["model_id"] for row in without_keys["recommendations"]],
            [row["model_id"] for row in with_keys["recommendations"]],
        )
        encoded = json.dumps(with_keys)
        self.assertNotIn("fake-gemini-key", encoded)
        self.assertNotIn("fake-openrouter-key", encoded)
        self.assertNotIn("fake-mimo-key", encoded)

    def test_report_writes_markdown_for_latest_run(self) -> None:
        self.run_cli("init")
        self.run_cli("recommend", env={"GEMINI_API_KEY": "fake-test-key"})
        result = json.loads(self.run_cli("report").stdout)
        report = Path(result["report"])
        self.assertTrue(report.exists())
        text = report.read_text(encoding="utf-8")
        self.assertIn("# Model a la Carte Report -", text)
        self.assertIn("Gemini 3.5 Flash", text)
        self.assertIn("## Route Readiness", text)
        self.assertIn("Best route now", text)
        self.assertNotIn("fake-test-key", text)


if __name__ == "__main__":
    unittest.main()
