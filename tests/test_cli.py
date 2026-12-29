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

    def invoke_cli(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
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
        return completed

    def test_release_version_agrees_without_initializing_registry(self) -> None:
        metadata = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        version = next(line for line in metadata.splitlines() if line.startswith("version = ")).split('"')[1]
        expected = f"model-carte {version}"
        self.assertEqual(self.run_cli("--version").stdout.strip(), expected)
        script = REPO_ROOT / "src" / "model_carte" / "cli.py"
        standalone = subprocess.check_output([sys.executable, str(script), "--version"], text=True, cwd=self.tmpdir.name)
        self.assertEqual(standalone.strip(), expected)
        self.assertFalse(self.root.exists())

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
        completed = self.invoke_cli(*args, env=env)
        if completed.returncode != 0:
            self.fail(f"command failed: {cmd}\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}")
        return completed

    def write_openclaw_profile(self, home: Path) -> None:
        secrets = home / ".openclaw" / "private" / "openclaw-secrets.json"
        secrets.parent.mkdir(parents=True, exist_ok=True)
        secrets.write_text(
            json.dumps(
                {
                    "auth": {
                        "profiles": {
                            "model-carte": {
                                "openrouter_api_key": "fake-openrouter-key",
                                "aa_api_key": "fake-aa-key",
                                "hf_token": "fake-hf-token",
                            }
                        }
                    }
                }
            ),
            encoding="utf-8",
        )

    def test_init_seeds_registry_and_task_spec(self) -> None:
        result = json.loads(self.run_cli("init").stdout)
        self.assertEqual(result["seeded_models"], 54)
        self.assertEqual(result["task_profiles"], 30)
        self.assertTrue((self.root / "task-specs" / "paper-classification-v1.json").exists())
        self.assertTrue((self.root / "task-specs" / "coding-v1.json").exists())
        self.assertTrue((self.root / "task-specs" / "openclaw-repo-review-v1.json").exists())
        self.assertTrue((self.root / "task-specs" / "openclaw-risky-action-verifier-v1.json").exists())
        self.assertIn("embeddings-retrieval-v1", result["wrote_default_tasks"])
        self.assertIn("image-cleanup-inpainting-v1", result["wrote_default_tasks"])
        self.assertIn("openclaw-ui-screenshot-review-v1", result["wrote_default_tasks"])
        self.assertTrue((self.root / "evals").exists())
        with sqlite3.connect(self.db) as conn:
            model_count = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
            task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        self.assertEqual(model_count, 54)
        self.assertEqual(task_count, 30)

    def test_task_profiles_list_benchmark_selectors(self) -> None:
        self.run_cli("init")
        data = json.loads(self.run_cli("task-profiles", "--pretty").stdout)
        self.assertEqual(data["count"], 30)
        self.assertIn("coding-v1", data["profile_ids"])
        self.assertIn("long-context-research-v1", data["profile_ids"])
        self.assertIn("embeddings-retrieval-v1", data["profile_ids"])
        self.assertIn("image-cleanup-inpainting-v1", data["profile_ids"])
        self.assertIn("openclaw-repo-review-v1", data["profile_ids"])
        self.assertIn("openclaw-cheap-subagent-v1", data["profile_ids"])
        self.assertIn("openclaw-risky-action-verifier-v1", data["profile_ids"])
        self.assertIn("openclaw-ui-screenshot-review-v1", data["profile_ids"])
        coding = [row for row in data["profiles"] if row["id"] == "coding-v1"][0]
        self.assertEqual(coding["task_family"], "coding")
        self.assertTrue(coding["benchmark_selectors"])
        selector_names = {row["benchmark"] for row in coding["benchmark_selectors"]}
        self.assertIn("SWE-bench Verified", selector_names)
        filtered = json.loads(self.run_cli("task-profiles", "--profile", "tool-use-v1", "--pretty").stdout)
        self.assertEqual(filtered["profile_ids"], ["tool-use-v1"])

    def test_recommend_records_ranked_rows(self) -> None:
        self.run_cli("init")
        completed = self.run_cli("recommend", "--pretty", env={"GEMINI_API_KEY": "fake-test-key"})
        data = json.loads(completed.stdout)
        self.assertEqual(data["task_id"], "paper-classification-v1")
        self.assertEqual(data["task_profile"]["task_family"], "document_classification")
        self.assertGreaterEqual(len(data["recommendations"]), 3)
        names = [row["model"] for row in data["recommendations"]]
        self.assertIn("Gemini 3.5 Flash", names)
        with sqlite3.connect(self.db) as conn:
            run_count = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
            rec_count = conn.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0]
        self.assertEqual(run_count, 1)
        self.assertGreaterEqual(rec_count, 3)

    def test_recommend_accepts_builtin_task_profile_id(self) -> None:
        self.run_cli("init")
        data = json.loads(self.run_cli("recommend", "--task", "coding-v1", "--limit", "20", "--pretty").stdout)
        self.assertEqual(data["task_id"], "coding-v1")
        self.assertEqual(data["task_profile"]["task_family"], "coding")
        self.assertIn("SWE-bench Verified", {row["benchmark"] for row in data["task_profile"]["benchmark_selectors"]})
        nex = [row for row in data["recommendations"] if row["model_id"] == "nex-n2-pro-openrouter"][0]
        self.assertEqual(nex["rationale"]["required_capability_status"]["coding"], "declared_unverified")
        self.assertIn("tool_calling", nex["rationale"]["preferred_hits"])

    def test_embeddings_profile_ranks_embedding_candidates(self) -> None:
        self.run_cli("init")
        data = json.loads(self.run_cli("recommend", "--task", "embeddings-retrieval-v1", "--limit", "12", "--pretty").stdout)
        self.assertEqual(data["task_id"], "embeddings-retrieval-v1")
        expected = {
            "cohere-embed-v4",
            "codestral-embed-2505",
            "gemini-embedding-001",
            "jina-embeddings-v4",
            "mistral-embed",
            "qwen-text-embedding-v4",
            "text-embedding-3-large",
            "text-embedding-3-small",
            "voyage-4",
            "voyage-4-large",
            "voyage-4-lite",
        }
        recommendations = data["recommendations"]
        ranked_embedding_ids = {row["model_id"] for row in recommendations if row["role"] == "embedding_retriever"}
        self.assertTrue(expected.issubset(ranked_embedding_ids))
        self.assertTrue(all(not row["rationale"]["required_missing"] for row in recommendations[: len(expected)]))
        gemini = [row for row in recommendations if row["model_id"] == "gemini-embedding-001"][0]
        self.assertIn("local_litellm_alias", {route["layer"] for route in gemini["routes"]})

    def test_image_cleanup_profile_ranks_api_image_candidates(self) -> None:
        self.run_cli("init")
        data = json.loads(
            self.run_cli(
                "recommend",
                "--task",
                "image-cleanup-inpainting-v1",
                "--limit",
                "24",
                "--pretty",
                env={"HOME": str(self.root / "isolated-home")},
            ).stdout
        )
        self.assertEqual(data["task_id"], "image-cleanup-inpainting-v1")
        expected = {
            "bria-fibo-edit",
            "clipdrop-remove-text",
            "flux-1-kontext-pro",
            "gemini-2-5-flash-image-edit",
            "gemini-3-1-flash-image-edit",
            "gemini-3-pro-image-edit",
            "gpt-image-2-edit",
            "hunyuan-image-3-instruct",
            "ideogram-instructional-edit",
            "kling-kolors-inpainting",
            "photoroom-image-editing-api",
            "qwen-image-edit-max",
            "qwen-image-edit-plus",
            "recraft-v4-image-edit",
            "seededit-3-0",
            "stability-stable-image-edit",
        }
        recommendations = data["recommendations"]
        ranked_image_ids = {row["model_id"] for row in recommendations if row["role"] in {"image_editor", "image_cleanup_specialist"}}
        self.assertTrue(expected.issubset(ranked_image_ids))
        self.assertTrue(
            all(
                row["rationale"]["required_capability_status"]["image_editing"] == "declared_unverified"
                for row in recommendations
                if row["model_id"] in expected
            )
        )
        self.assertEqual(data["task_profile"]["constraints"]["local_gpu_available"], False)
        qwen_plus = [row for row in recommendations if row["model_id"] == "qwen-image-edit-plus"][0]
        route_layers = {route["layer"] for route in qwen_plus["routes"]}
        self.assertEqual(route_layers, {"local_litellm_alias", "provider_reference"})
        self.assertNotIn("direct_provider", route_layers)
        self.assertEqual(qwen_plus["route_readiness"], "needs_route")
        qwen_alias = [route for route in qwen_plus["routes"] if route["layer"] == "local_litellm_alias"][0]
        qwen_reference = [route for route in qwen_plus["routes"] if route["layer"] == "provider_reference"][0]
        self.assertEqual(qwen_alias["route"], "litellm/qwen-image-edit-plus")
        self.assertEqual(qwen_alias["action"], "add_litellm_alias")
        self.assertEqual(qwen_reference["route"], "dashscope/qwen-image-edit-plus")
        self.assertEqual(qwen_reference["status"], "metadata_only")

    def test_doctor_reports_readiness_without_secret_values(self) -> None:
        self.run_cli("init")
        doctor = json.loads(self.run_cli("doctor", "--pretty", env={"GEMINI_API_KEY": "fake-test-key"}).stdout)
        self.assertEqual(doctor["models"], 54)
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

    def test_route_health_reports_litellm_alias_wiring(self) -> None:
        self.run_cli("init")
        litellm_config = self.root / "litellm.yaml"
        litellm_config.write_text(
            """
model_list:
  - model_name: openkb-qwen
    litellm_params:
      model: dashscope/qwen3.7-max
""".lstrip(),
            encoding="utf-8",
        )
        openclaw_config = self.root / "openclaw.json"
        openclaw_config.write_text(json.dumps({"models": {"litellm/openkb-qwen": {"enabled": True}}}), encoding="utf-8")
        secrets = self.root / "missing-secrets.json"
        data = json.loads(
            self.run_cli(
                "route-health",
                "--model",
                "qwen3-7-max",
                "--litellm-config",
                str(litellm_config),
                "--openclaw-config",
                str(openclaw_config),
                "--openclaw-secrets",
                str(secrets),
                "--pretty",
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertEqual(data["route_groups"]["runnable_now"], ["qwen3-7-max"])
        self.assertIn("openkb-qwen", data["litellm"]["configured_aliases"])
        self.assertIn("litellm/openkb-qwen", data["litellm"]["openclaw_model_refs"])
        qwen = data["models_detail"][0]
        self.assertEqual(qwen["best_route"]["layer"], "local_litellm_alias")
        self.assertEqual(qwen["best_route"]["action"], "use_litellm_alias")

    def test_image_route_health_prefers_litellm_alias_over_provider_reference(self) -> None:
        self.run_cli("init")
        litellm_config = self.root / "litellm.yaml"
        litellm_config.write_text(
            """
model_list:
  - model_name: qwen-image-edit-plus
    litellm_params:
      model: dashscope/qwen-image-edit-plus
  - model_name: gemini-3-1-flash-image
    litellm_params:
      model: gemini/gemini-3.1-flash-image
""".lstrip(),
            encoding="utf-8",
        )
        openclaw_config = self.root / "openclaw.json"
        openclaw_config.write_text(
            json.dumps(
                {
                    "models": {
                        "litellm/qwen-image-edit-plus": {"enabled": True},
                        "litellm/gemini-3-1-flash-image": {"enabled": True},
                    }
                }
            ),
            encoding="utf-8",
        )
        secrets = self.root / "missing-secrets.json"
        data = json.loads(
            self.run_cli(
                "route-health",
                "--model",
                "qwen-image-edit-plus",
                "--model",
                "gemini-3-1-flash-image-edit",
                "--litellm-config",
                str(litellm_config),
                "--openclaw-config",
                str(openclaw_config),
                "--openclaw-secrets",
                str(secrets),
                "--pretty",
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertEqual(data["route_groups"]["runnable_now"], ["gemini-3-1-flash-image-edit", "qwen-image-edit-plus"])
        for row in data["models_detail"]:
            self.assertEqual(row["best_route"]["layer"], "local_litellm_alias")
            self.assertEqual(row["best_route"]["action"], "use_litellm_alias")
            layers = {route["layer"] for route in row["routes"]}
            self.assertEqual(layers, {"local_litellm_alias", "provider_reference"})

    def test_source_status_reports_missing_keys_without_secret_values(self) -> None:
        data = json.loads(
            self.run_cli(
                "source-status",
                "--pretty",
                env={
                    "OPENROUTER_API_KEY": "",
                    "AA_API_KEY": "",
                    "HF_TOKEN": "fake-hf-token",
                },
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertIn("openrouter-models", data["missing_key"])
        self.assertIn("artificial-analysis-language-models", data["missing_key"])
        self.assertIn("huggingface-official-benchmarks", data["ready"])
        encoded = json.dumps(data)
        self.assertIn("OPENROUTER_API_KEY", encoded)
        self.assertIn("AA_API_KEY", encoded)
        self.assertIn("HF_TOKEN", encoded)
        self.assertNotIn("fake-hf-token", encoded)

    def test_source_fetch_missing_openrouter_key_is_exit_zero(self) -> None:
        data = json.loads(
            self.run_cli(
                "source-fetch",
                "--source",
                "openrouter-benchmarks",
                "--dry-run",
                "--pretty",
                env={"OPENROUTER_API_KEY": ""},
            ).stdout
        )
        self.assertEqual(data["status"], "missing_key")
        self.assertFalse(data["written"])
        self.assertIn("OPENROUTER_API_KEY", data["missing_required_env_names"])

    def test_provider_smoke_dry_run_reports_missing_keys_without_writes(self) -> None:
        data = json.loads(
            self.run_cli(
                "provider-smoke",
                "--source",
                "openrouter-models",
                "--use-openclaw-profile",
                "",
                "--pretty",
                env={"OPENROUTER_API_KEY": ""},
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertFalse(data["live"])
        self.assertFalse(data["writes_artifacts"])
        self.assertFalse(data["stores_payloads"])
        self.assertEqual(data["missing_key"], ["openrouter-models"])
        self.assertEqual(data["sources"][0]["status"], "missing_key")
        self.assertFalse((self.root / "sources").exists())

    def test_provider_smoke_loads_profile_without_printing_values(self) -> None:
        home = self.root / "home"
        self.write_openclaw_profile(home)
        data = json.loads(
            self.run_cli(
                "provider-smoke",
                "--source",
                "openrouter-models",
                "--pretty",
                env={"HOME": str(home), "OPENROUTER_API_KEY": ""},
            ).stdout
        )
        self.assertEqual(data["ok"], ["openrouter-models"])
        self.assertEqual(data["sources"][0]["status"], "ready")
        self.assertIn("Authorization", data["sources"][0]["request_header_names"])
        encoded = json.dumps(data)
        self.assertIn("OPENROUTER_API_KEY", encoded)
        self.assertNotIn("fake-openrouter-key", encoded)

    def test_source_fetch_accepts_alias_and_does_not_print_key(self) -> None:
        data = json.loads(
            self.run_cli(
                "source-fetch",
                "--source",
                "openrouter",
                "--dry-run",
                "--pretty",
                env={"OPENROUTER_API_KEY": "fake-openrouter-key"},
            ).stdout
        )
        self.assertEqual(data["source"], "openrouter-models")
        self.assertEqual(data["status"], "dry_run")
        self.assertIn("Authorization", data["request_header_names"])
        self.assertNotIn("fake-openrouter-key", json.dumps(data))
        self.assertIn("pricing-import", data["next_commands"][0])

    def test_source_fetch_benchmark_next_command_quotes_url(self) -> None:
        data = json.loads(
            self.run_cli(
                "source-fetch",
                "--source",
                "openrouter-benchmarks",
                "--dry-run",
                "--captured-at",
                "2026-06-22T00:00:00+00:00",
                "--pretty",
                env={"OPENROUTER_API_KEY": "fake-openrouter-key"},
            ).stdout
        )
        self.assertEqual(data["status"], "dry_run")
        self.assertIn("benchmark-import", data["next_commands"][0])
        self.assertIn("'https://openrouter.ai/api/v1/benchmarks?source=artificial-analysis&max_results=100'", data["next_commands"][0])
        self.assertNotIn("fake-openrouter-key", json.dumps(data))

    def test_source_refresh_dry_run_loads_openclaw_profile_without_values(self) -> None:
        self.run_cli("init")
        home = self.root / "home"
        self.write_openclaw_profile(home)
        data = json.loads(
            self.run_cli(
                "source-refresh",
                "--all",
                "--dry-run",
                "--pretty",
                env={
                    "HOME": str(home),
                    "OPENROUTER_API_KEY": "",
                    "AA_API_KEY": "",
                    "HF_TOKEN": "",
                },
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertEqual(data["missing_key"], [])
        self.assertIn("OPENROUTER_API_KEY", data["profile"]["applied_env_names"])
        encoded = json.dumps(data)
        self.assertIn("AA_API_KEY", encoded)
        self.assertNotIn("fake-openrouter-key", encoded)
        self.assertNotIn("fake-aa-key", encoded)
        self.assertNotIn("fake-hf-token", encoded)

    def test_source_refresh_skips_same_day_artificial_analysis_without_force(self) -> None:
        self.run_cli("init")
        home = self.root / "home"
        self.write_openclaw_profile(home)
        sources = self.root / "sources"
        sources.mkdir(parents=True, exist_ok=True)
        existing = sources / "artificial-analysis-language-models-20260622T010000Z.json"
        existing.write_text('{"data": [{"slug": "unknown"}]}\n', encoding="utf-8")
        data = json.loads(
            self.run_cli(
                "source-refresh",
                "--source",
                "artificial-analysis-language-models",
                "--captured-at",
                "2026-06-22T05:00:00+00:00",
                "--pretty",
                env={"HOME": str(home), "AA_API_KEY": ""},
            ).stdout
        )
        self.assertEqual(data["sources"][0]["status"], "recovered_existing_daily_snapshot")
        self.assertFalse(data["sources"][0]["written"])
        self.assertEqual(data["recovered"], ["artificial-analysis-language-models"])

    def test_source_refresh_schedule_is_install_free_and_secret_safe(self) -> None:
        data = json.loads(
            self.run_cli(
                "source-refresh-schedule",
                "--source",
                "openrouter-models",
                "--cron",
                "11 4 * * *",
                "--pretty",
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertFalse(data["install_changes"])
        self.assertEqual(data["cron"]["expression"], "11 4 * * *")
        self.assertIn("mkdir -p", data["cron"]["example"])
        self.assertEqual(data["mode"], "dry_run")
        self.assertEqual(data["targets"], ["openrouter-models"])
        self.assertIn("model-carte-refresh-scheduled", data["command"])
        self.assertIn("--dry-run", data["command"])
        self.assertIn("--source openrouter-models", data["command"])
        self.assertFalse(data["writes"]["scheduler_install"])
        self.assertFalse(data["writes"]["source_snapshots"])
        self.assertFalse(data["writes"]["retention_deletes"])
        self.assertTrue(data["guards"]["dry_run_default"])

    def test_source_doctor_reports_freshness_without_fetching_or_secrets(self) -> None:
        self.run_cli("init")
        sources = self.root / "sources"
        sources.mkdir(parents=True, exist_ok=True)
        (sources / "openrouter-models-20260620T010000Z.json").write_text('{"data": []}\n', encoding="utf-8")
        (sources / "openrouter-benchmarks-20260622T010000Z.json").write_text('{"data": []}\n', encoding="utf-8")
        (sources / "artificial-analysis-language-models-20260622T010000Z.json").write_text('{"data": [{"slug": "unknown"}]}\n', encoding="utf-8")
        data = json.loads(
            self.run_cli(
                "source-doctor",
                "--at",
                "2026-06-22T05:00:00+00:00",
                "--stale-after-days",
                "1",
                "--pretty",
                env={
                    "OPENROUTER_API_KEY": "fake-openrouter-key",
                    "AA_API_KEY": "fake-aa-key",
                    "HF_TOKEN": "fake-hf-token",
                },
            ).stdout
        )
        self.assertTrue(data["secret_safe"])
        self.assertIn("openrouter-models", data["stale"])
        self.assertIn("openrouter-benchmarks", data["fresh"])
        self.assertIn("huggingface-official-benchmarks", data["missing_snapshot"])
        self.assertIn("artificial-analysis-language-models", data["same_day_quota_guarded"])
        encoded = json.dumps(data)
        self.assertNotIn("fake-openrouter-key", encoded)
        self.assertNotIn("fake-aa-key", encoded)
        self.assertNotIn("fake-hf-token", encoded)

    def test_source_prune_is_dry_run_until_apply(self) -> None:
        self.run_cli("init")
        sources = self.root / "sources"
        sources.mkdir(parents=True, exist_ok=True)
        old = sources / "openrouter-models-20260620T010000Z.json"
        mid = sources / "openrouter-models-20260621T010000Z.json"
        new = sources / "openrouter-models-20260622T010000Z.json"
        for path in [old, mid, new]:
            path.write_text('{"data": []}\n', encoding="utf-8")
        dry_run = json.loads(
            self.run_cli(
                "source-prune",
                "--source",
                "openrouter-models",
                "--keep-per-source",
                "2",
                "--pretty",
            ).stdout
        )
        self.assertTrue(dry_run["dry_run"])
        self.assertEqual(dry_run["prune_candidates"], [str(old)])
        self.assertTrue(old.exists())
        applied = json.loads(
            self.run_cli(
                "source-prune",
                "--source",
                "openrouter-models",
                "--keep-per-source",
                "2",
                "--apply",
                "--pretty",
            ).stdout
        )
        self.assertFalse(applied["dry_run"])
        self.assertEqual(applied["removed"], [str(old)])
        self.assertFalse(old.exists())
        self.assertTrue(mid.exists())
        self.assertTrue(new.exists())

    def test_eval_plan_writes_and_validates_synthetic_template(self) -> None:
        self.run_cli("init")
        planned = json.loads(
            self.run_cli(
                "eval-plan",
                "--task",
                "paper-classification-v1",
                "--created-at",
                "2026-06-22T00:00:00+00:00",
                "--pretty",
            ).stdout
        )
        self.assertEqual(planned["status"], "written")
        self.assertTrue(planned["no_provider_calls"])
        cases = Path(planned["cases"])
        self.assertTrue(cases.exists())
        validated = json.loads(self.run_cli("eval-validate", "--cases", str(cases), "--pretty").stdout)
        self.assertEqual(validated["status"], "valid")
        self.assertEqual(validated["case_count"], 2)
        repeated = json.loads(self.run_cli("eval-plan", "--task", "paper-classification-v1", "--pretty").stdout)
        self.assertEqual(repeated["status"], "exists")
        encoded = json.dumps(planned) + cases.read_text(encoding="utf-8")
        self.assertNotIn("api_key", encoded.lower())

    def test_eval_plan_for_image_cleanup_uses_synthetic_template(self) -> None:
        self.run_cli("init")
        planned = json.loads(self.run_cli("eval-plan", "--task", "image-cleanup-inpainting-v1", "--pretty").stdout)
        self.assertEqual(planned["status"], "written")
        cases = Path(planned["cases"])
        rows = [json.loads(line) for line in cases.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(planned["synthetic_template_cases"], 2)
        self.assertEqual({row["input"]["operation"] for row in rows}, {"cleanup_inpainting", "object_cleanup"})
        self.assertTrue(all(row["metadata"]["replace_with_local_ignored_case"] for row in rows))
        encoded = json.dumps(rows).lower()
        self.assertIn("local-image-placeholder", encoded)
        for forbidden in ("specific-property-name", "real-listing-image"):
            self.assertNotIn(forbidden, encoded)

    def test_eval_run_executes_local_command_with_filtered_env(self) -> None:
        self.run_cli("init")
        planned = json.loads(self.run_cli("eval-plan", "--pretty").stdout)
        cases = Path(planned["cases"])
        evaluator = self.root / "evaluator.py"
        evaluator.write_text(
            """
import json
import os
import sys

case = json.loads(sys.stdin.read())
if os.environ.get("OPENAI_API_KEY"):
    print(json.dumps({"case_id": case["id"], "secret_leaked": True}))
    sys.exit(3)
print(json.dumps({"case_id": case["id"], "decision": case["expected"]["decision"]}))
""".lstrip(),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "eval-run",
                "--cases",
                str(cases),
                "--command",
                f"{sys.executable} {evaluator}",
                "--timeout",
                "5",
                "--pretty",
                env={"OPENAI_API_KEY": "fake-openai-key"},
            ).stdout
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["case_count"], 2)
        self.assertEqual(result["passed"], 2)
        self.assertEqual(result["failed"], 0)
        self.assertIn("OPENAI_API_KEY", result["environment"]["removed_env_names"])
        encoded = json.dumps(result)
        self.assertNotIn("fake-openai-key", encoded)
        rows = [json.loads(line) for line in Path(result["results"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual({row["status"] for row in rows}, {"passed"})
        self.assertEqual(rows[0]["stdout_json"]["decision"], "include")
        self.assertNotIn("fake-openai-key", json.dumps(rows))

    def test_huggingface_source_fetch_dry_run_needs_no_key(self) -> None:
        data = json.loads(
            self.run_cli(
                "source-fetch",
                "--source",
                "huggingface-leaderboards",
                "--dry-run",
                "--captured-at",
                "2026-06-22T00:00:00+00:00",
                "--pretty",
                env={"HF_TOKEN": ""},
            ).stdout
        )
        self.assertEqual(data["source"], "huggingface-official-benchmarks")
        self.assertEqual(data["status"], "dry_run")
        self.assertEqual(data["missing_required_env_names"], [])
        self.assertTrue(data["output"].endswith("huggingface-official-benchmarks-20260622T000000Z.json"))

    def test_required_capability_miss_is_hard_gated_from_recommendations(self) -> None:
        self.run_cli("init")
        data = json.loads(self.run_cli("recommend", "--pretty", "--limit", "60").stdout)
        recommended_ids = {row["model_id"] for row in data["recommendations"]}
        self.assertNotIn("qwen3-7-plus", recommended_ids)
        qwen_plus = [row for row in data["eligibility"]["ineligible_models"] if row["model_id"] == "qwen3-7-plus"][0]
        self.assertIn(
            "missing_declared_required_capability:document_reasoning",
            qwen_plus["profile_issues"],
        )
        self.assertEqual(
            qwen_plus["required_capability_status"]["document_reasoning"],
            "missing_from_profile",
        )
        self.assertEqual(qwen_plus["required_missing"], ["document_reasoning"])
        self.assertEqual(data["eligibility"]["hard_gate"], "required_capabilities")
        self.assertGreater(data["eligibility"]["ineligible"], 0)
        self.assertIn("route_groups", data)
        self.assertTrue(all(row["rationale"]["eligible"] for row in data["recommendations"]))

    def test_openclaw_task_profiles_are_recommendable(self) -> None:
        self.run_cli("init")
        review = json.loads(self.run_cli("recommend", "--task", "openclaw-repo-review-v1", "--limit", "12", "--pretty").stdout)
        self.assertEqual(review["task_profile"]["task_family"], "openclaw_repo_review")
        self.assertTrue(review["recommendations"])
        self.assertTrue(all(not row["rationale"]["required_missing"] for row in review["recommendations"]))
        self.assertIn("repo_review", review["task_profile"]["required_capabilities"])

        verifier = json.loads(
            self.run_cli("recommend", "--task", "openclaw-risky-action-verifier-v1", "--limit", "8", "--pretty").stdout
        )
        self.assertEqual(verifier["task_profile"]["task_family"], "openclaw_risky_action_verifier")
        self.assertTrue(verifier["recommendations"])
        self.assertTrue(all(row["rationale"]["required_capability_status"]["judge"] == "declared_unverified" for row in verifier["recommendations"]))

        screenshot = json.loads(
            self.run_cli("recommend", "--task", "openclaw-ui-screenshot-review-v1", "--limit", "8", "--pretty").stdout
        )
        self.assertEqual(screenshot["task_profile"]["task_family"], "openclaw_ui_screenshot_review")
        self.assertTrue(screenshot["recommendations"])
        self.assertTrue(all("screenshot_review" not in row["rationale"]["required_missing"] for row in screenshot["recommendations"]))

    def test_openclaw_policy_exports_default_advisory_bundle(self) -> None:
        self.run_cli("init")
        data = json.loads(
            self.run_cli(
                "openclaw-policy",
                "--pretty",
                "--limit",
                "4",
                env={"GEMINI_API_KEY": "fake-gemini-key"},
            ).stdout
        )
        self.assertEqual(data["schema_version"], "model-carte.openclaw-advisory-policy.v1")
        self.assertTrue(data["advisory_only"])
        self.assertTrue(data["secret_safe"])
        self.assertTrue(data["no_provider_calls"])
        self.assertFalse(data["writes"]["openclaw_config"])
        self.assertFalse(data["writes"]["litellm_config"])
        self.assertFalse(data["writes"]["gateway_config"])
        self.assertFalse(data["writes"]["provider_routes"])
        self.assertFalse(data["writes"]["registry_runs"])
        expected_profiles = {
            "openclaw-main-agent-v1",
            "openclaw-tool-agent-v1",
            "openclaw-repo-review-v1",
            "openclaw-ocr-doc-extraction-v1",
            "openclaw-paper-classification-v1",
            "openclaw-cheap-subagent-v1",
            "openclaw-risky-action-verifier-v1",
            "openclaw-translation-v1",
            "openclaw-ui-screenshot-review-v1",
        }
        self.assertEqual(set(data["profile_ids"]), expected_profiles)
        self.assertEqual(len(data["profiles"]), len(expected_profiles))
        review = [profile for profile in data["profiles"] if profile["profile_id"] == "openclaw-repo-review-v1"][0]
        self.assertEqual(review["task_profile"]["task_family"], "openclaw_repo_review")
        self.assertTrue(review["recommendations"])
        self.assertLessEqual(len(review["recommendations"]), 4)
        self.assertEqual(
            review["selection"]["primary_model_id"],
            review["selection"]["first_test_order"][0],
        )
        self.assertTrue(review["selection"]["requires_local_eval_before_runtime_default"])
        self.assertIn("route_groups", review)
        self.assertIn("hard_gate_exclusions", review)
        self.assertIn("evidence_gaps", review)
        self.assertIn("openclaw-repo-review-v1", data["task_policy"])
        encoded = json.dumps(data)
        self.assertIn("env:GEMINI_API_KEY", encoded)
        self.assertNotIn("fake-gemini-key", encoded)

    def test_openclaw_policy_filters_profiles_and_writes_output(self) -> None:
        self.run_cli("init")
        output = self.root / "exports" / "policy.json"
        summary = json.loads(
            self.run_cli(
                "openclaw-policy",
                "--profile",
                "openclaw-cheap-subagent-v1",
                "--limit",
                "3",
                "--output",
                str(output),
                "--pretty",
            ).stdout
        )
        self.assertEqual(summary["profile_ids"], ["openclaw-cheap-subagent-v1"])
        self.assertEqual(summary["output"], str(output))
        self.assertTrue(summary["advisory_only"])
        self.assertTrue(output.exists())
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["profile_ids"], ["openclaw-cheap-subagent-v1"])
        self.assertEqual(len(data["profiles"]), 1)
        profile = data["profiles"][0]
        self.assertEqual(profile["task_profile"]["task_family"], "openclaw_cheap_subagent")
        self.assertLessEqual(len(profile["recommendations"]), 3)
        self.assertFalse(data["writes"]["openclaw_config"])
        self.assertTrue(data["writes"]["policy_output"])

    def test_policy_lint_accepts_minimal_openclaw_bundle(self) -> None:
        fixture = REPO_ROOT / "tests" / "fixtures" / "openclaw_policy" / "minimal-openclaw-policy.json"
        lint = json.loads(
            self.run_cli(
                "policy-lint",
                "--file",
                str(fixture),
                "--require-local-eval",
                "--pretty",
            ).stdout
        )
        self.assertEqual(lint["schema_version"], "model-carte.openclaw-policy-lint.v1")
        self.assertEqual(lint["status"], "ok")
        self.assertTrue(lint["advisory_only"])
        self.assertTrue(lint["secret_safe"])
        self.assertTrue(lint["no_provider_calls"])
        self.assertEqual(lint["writes"]["live_writes_present"], [])
        self.assertEqual(lint["facts"]["profile_count"], 1)
        self.assertEqual(lint["facts"]["recommendation_count"], 1)
        self.assertEqual(lint["facts"]["profiles_with_local_eval"], ["openclaw-repo-review-v1"])
        self.assertEqual(lint["blockers"], [])

    def test_policy_lint_accepts_committed_openclaw_report_with_eval_gap_warnings(self) -> None:
        report = REPO_ROOT / "docs" / "reports" / "openclaw-advisory-policy-2026-07-12.json"
        lint = json.loads(self.run_cli("policy-lint", "--file", str(report), "--pretty").stdout)
        self.assertEqual(lint["status"], "ok")
        self.assertEqual(lint["blockers"], [])
        self.assertEqual(lint["writes"]["live_writes_present"], [])
        self.assertEqual(lint["facts"]["profile_count"], 7)
        self.assertGreater(lint["facts"]["recommendation_count"], 0)
        self.assertIn("openclaw-repo-review-v1", lint["facts"]["profiles_with_local_eval"])
        self.assertIn("openclaw-risky-action-verifier-v1", lint["facts"]["profiles_with_local_eval"])
        warning_ids = {item["id"] for item in lint["warnings"]}
        self.assertIn("local_eval_missing", warning_ids)

    def test_policy_lint_strict_mode_blocks_missing_local_eval(self) -> None:
        report = REPO_ROOT / "docs" / "reports" / "openclaw-advisory-policy-2026-07-12.json"
        completed = self.invoke_cli("policy-lint", "--file", str(report), "--require-local-eval", "--pretty")
        self.assertEqual(completed.returncode, 1, completed.stdout)
        lint = json.loads(completed.stdout)
        blocker_ids = {item["id"] for item in lint["blockers"]}
        self.assertIn("local_eval_required", blocker_ids)
        self.assertIn("openclaw-ocr-doc-extraction-v1", lint["facts"]["profiles_missing_local_eval"])

    def test_policy_lint_reconciles_profile_and_task_policy_with_recommendations(self) -> None:
        fixture = REPO_ROOT / "tests" / "fixtures" / "openclaw_policy" / "minimal-openclaw-policy.json"
        profile_id = "openclaw-repo-review-v1"
        task = ("task_policy", profile_id)
        profile = ("profiles", 0)
        recommendation = (*profile, "recommendations", 0)
        metric = (*recommendation, "local_eval_metrics", 0)
        cases = [
            (("profile_ids",), [], "profile_ids"),
            (("profiles",), [], "profiles_match_profile_ids"),
            (("task_policy", "extra"), {}, "task_policy_profiles"),
            (task, None, "task_policy_entry"),
            ((*task, "primary_model_id"), "wrong-model", "task_policy_selection"),
            ((*task, "first_test_order"), [], "task_policy_selection"),
            ((*task, "runnable_now"), [], "task_policy_selection"),
            ((*task, "requires_local_eval_before_runtime_default"), False, "task_policy_selection"),
            ((*task, "local_eval_scores_present"), [], "task_policy_selection"),
            ((*profile, "selection", "primary_model_id"), "wrong-model", "profile_selection_consistency"),
            ((*profile, "local_eval_evidence", "scores_missing_model_ids"), ["qwen3-7-max"], "local_eval_consistency"),
            ((*profile, "local_eval_evidence", "summaries"), {}, "local_eval_consistency"),
            ((*profile, "evidence_gaps", "missing_local_eval_result_model_ids"), ["qwen3-7-max"], "evidence_gaps_local_eval"),
            ((*profile, "route_groups", "best_fit"), [], "profile_route_groups"),
            ((*profile, "route_groups", "runnable_now"), [], "profile_route_groups"),
            ((*recommendation, "rank"), True, "recommendation_rank"),
            ((*recommendation, "rank"), 999, "recommendation_rank"),
            ((*recommendation, "score"), None, "recommendation_score"),
            ((*recommendation, "score"), "invalid", "recommendation_score"),
            ((*recommendation, "local_eval_metrics"), [], "local_eval_consistency"),
            ((*metric, "profile_id"), "different", "recommendation_local_eval_metrics"),
            ((*metric, "score"), True, "recommendation_local_eval_metrics"),
            (metric, None, "recommendation_local_eval_metrics"),
        ]
        bad_path = Path(self.tmpdir.name) / "bad-policy.json"
        for path, value, expected_id in cases:
            with self.subTest(path=path):
                policy = json.loads(fixture.read_text(encoding="utf-8"))
                parent = policy
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                bad_path.write_text(json.dumps(policy), encoding="utf-8")
                completed = self.invoke_cli("policy-lint", "--file", str(bad_path), "--require-local-eval")
                self.assertEqual(completed.returncode, 1, completed.stdout)
                lint = json.loads(completed.stdout)
                blocker_ids = {item["id"] for item in lint["blockers"]}
                self.assertIn(expected_id, blocker_ids)
                if path[:5] == (*recommendation, "local_eval_metrics"):
                    self.assertIn("local_eval_required", blocker_ids)
                    self.assertEqual(lint["facts"]["profiles_missing_local_eval"], [profile_id])

    def test_policy_lint_accepts_generated_policy_with_partial_local_evidence(self) -> None:
        self.run_cli("init")
        fixture = REPO_ROOT / "tests" / "fixtures" / "openclaw_eval_results" / "openclaw-policy-eval-results.json"
        self.run_cli("eval-import", "--file", str(fixture))
        output = self.root / "policy.json"
        profile_id = "openclaw-repo-review-v1"
        self.run_cli("openclaw-policy", "--profile", profile_id, "--limit", "5", "--output", str(output))
        evidence = json.loads(output.read_text(encoding="utf-8"))["profiles"][0]["local_eval_evidence"]
        self.assertTrue(evidence["scores_present_model_ids"])
        self.assertTrue(evidence["scores_missing_model_ids"])
        lint = json.loads(self.run_cli("policy-lint", "--file", str(output), "--require-local-eval").stdout)
        self.assertEqual(lint["blockers"], [])
        self.assertEqual(lint["facts"]["profiles_with_local_eval"], [profile_id])

    def test_policy_lint_blocks_live_writes_and_raw_payload_fields(self) -> None:
        fixture = REPO_ROOT / "tests" / "fixtures" / "openclaw_policy" / "minimal-openclaw-policy.json"
        bad = json.loads(fixture.read_text(encoding="utf-8"))
        bad["writes"]["openclaw_config"] = True
        bad["profiles"][0]["recommendations"][0]["raw_output"] = "not allowed in policy bundles"
        self.root.mkdir(parents=True, exist_ok=True)
        bad_path = self.root / "bad-openclaw-policy.json"
        bad_path.write_text(json.dumps(bad), encoding="utf-8")

        completed = self.invoke_cli("policy-lint", "--file", str(bad_path), "--pretty")
        self.assertEqual(completed.returncode, 1, completed.stdout)
        lint = json.loads(completed.stdout)
        blocker_ids = {item["id"] for item in lint["blockers"]}
        self.assertIn("writes_live_flags", blocker_ids)
        self.assertIn("sensitive_payload_fields", blocker_ids)
        self.assertEqual(lint["writes"]["live_writes_present"], ["openclaw_config"])

    def test_eval_import_changes_openclaw_policy_recommendation_without_route_writes(self) -> None:
        self.run_cli("init")
        fixture = REPO_ROOT / "tests" / "fixtures" / "openclaw_eval_results" / "openclaw-policy-eval-results.json"
        before = json.loads(
            self.run_cli(
                "recommend",
                "--task",
                "openclaw-repo-review-v1",
                "--limit",
                "5",
                "--no-record",
                "--pretty",
            ).stdout
        )
        self.assertEqual(before["recommendations"][0]["model_id"], "gemini-3-5-flash")
        self.assertFalse(before["local_evals"]["used_as_fit_score_input"])

        dry_run = json.loads(
            self.run_cli(
                "eval-import",
                "--file",
                str(fixture),
                "--dry-run",
                "--pretty",
            ).stdout
        )
        self.assertEqual(dry_run["schema_version"], "model-carte.openclaw-eval-results.v1")
        self.assertEqual(dry_run["imported_scores"], 12)
        self.assertFalse(dry_run["writes"]["eval_result_tables"])
        self.assertFalse(dry_run["writes"]["openclaw_config"])
        self.assertFalse(dry_run["writes"]["provider_routes"])

        imported = json.loads(
            self.run_cli(
                "eval-import",
                "--file",
                str(fixture),
                "--pretty",
            ).stdout
        )
        self.assertEqual(imported["imported_scores"], 12)
        self.assertTrue(imported["writes"]["eval_result_tables"])
        self.assertFalse(imported["writes"]["litellm_config"])
        self.assertFalse(imported["writes"]["gateway_config"])
        self.assertTrue(imported["no_provider_calls"])
        self.assertIn("qwen3-7-max", imported["matched_models"])
        self.assertIn("openclaw-repo-review-v1", imported["profile_ids"])

        after = json.loads(
            self.run_cli(
                "recommend",
                "--task",
                "openclaw-repo-review-v1",
                "--limit",
                "5",
                "--no-record",
                "--pretty",
            ).stdout
        )
        self.assertEqual(after["recommendations"][0]["model_id"], "qwen3-7-max")
        self.assertTrue(after["local_evals"]["used_as_fit_score_input"])
        qwen = after["recommendations"][0]
        self.assertTrue(qwen["rationale"]["score_components"]["local_eval_used_in_score"])
        self.assertIn("sanitized-speculoos-review-fixture", qwen["local_eval_summary"])
        self.assertTrue(qwen["rationale"]["score_components"]["quality_source"].startswith("local_eval:"))

        policy = json.loads(
            self.run_cli(
                "openclaw-policy",
                "--profile",
                "openclaw-repo-review-v1",
                "--limit",
                "4",
                "--pretty",
            ).stdout
        )
        self.assertFalse(policy["writes"]["registry_runs"])
        self.assertFalse(policy["writes"]["openclaw_config"])
        self.assertFalse(policy["writes"]["provider_routes"])
        profile = policy["profiles"][0]
        self.assertEqual(profile["selection"]["primary_model_id"], "qwen3-7-max")
        self.assertTrue(profile["local_eval_evidence"]["used_as_fit_score_input"])
        self.assertIn("qwen3-7-max", profile["local_eval_evidence"]["scores_present_model_ids"])
        self.assertIn("local_eval_summary", profile["recommendations"][0])
        self.assertIn("local_eval_metrics", profile["recommendations"][0])
        encoded = json.dumps(policy)
        self.assertIn("sanitized-speculoos-review-fixture", encoded)
        self.assertNotIn("raw_output", encoded)

    def test_recommend_accepts_score_policy_overrides(self) -> None:
        self.run_cli("init")
        data = json.loads(
            self.run_cli(
                "recommend",
                "--no-record",
                "--score-profile",
                "budget",
                "--weight",
                "quality=0.2",
                "--max-input-price",
                "1.0",
                "--pretty",
            ).stdout
        )
        policy = data["score_policy"]
        self.assertEqual(policy["profile"], "budget")
        self.assertEqual(policy["weight_overrides"]["quality"], 0.2)
        self.assertEqual(policy["constraint_overrides"]["max_input_price_per_million"], 1.0)
        self.assertGreater(policy["normalized_weights"]["cost"], policy["normalized_weights"]["quality"])
        first = data["recommendations"][0]
        self.assertEqual(first["rationale"]["score_components"]["fit_weights"], policy["normalized_weights"])

    def test_route_readiness_does_not_change_fit_rank(self) -> None:
        self.run_cli("init")
        without_keys = json.loads(self.run_cli("recommend", "--pretty", "--limit", "20", "--no-record").stdout)
        with_keys = json.loads(
            self.run_cli(
                "recommend",
                "--pretty",
                "--limit",
                "20",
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
        source = self.root / "openrouter-benchmarks.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "source": "artificial-analysis",
                            "model_permaslug": "openai/gpt-5.5-20260423",
                            "display_name": "GPT-5.5 (xhigh)",
                            "intelligence_index": 74.5,
                            "coding_index": 65.0,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.run_cli(
            "benchmark-import",
            "--source-type",
            "openrouter-benchmarks",
            "--file",
            str(source),
            "--source-url",
            "https://openrouter.ai/api/v1/benchmarks",
            "--captured-at",
            "2026-06-22T00:00:00+00:00",
        )
        recommend = json.loads(self.run_cli("recommend", "--limit", "20", "--pretty", env={"GEMINI_API_KEY": "fake-test-key"}).stdout)
        gpt = [row for row in recommend["recommendations"] if row["model_id"] == "gpt-5-5-high"][0]
        self.assertIn("gpt-5-5-high", recommend["benchmarks"]["scores_present"])
        self.assertIn("intelligence_index", gpt["benchmark_summary"])
        result = json.loads(self.run_cli("report", "paper-classification-v1").stdout)
        report = Path(result["report"])
        self.assertTrue(report.exists())
        text = report.read_text(encoding="utf-8")
        self.assertIn("# Model a la Carte Report -", text)
        self.assertIn("Gemini 3.5 Flash", text)
        self.assertIn("## Route Readiness", text)
        self.assertIn("## Score Policy", text)
        self.assertIn("Score profile: `default`", text)
        self.assertIn("## Task Benchmark Selectors", text)
        self.assertIn("Artificial Analysis language models", text)
        self.assertIn("## Recommendation Brief", text)
        self.assertIn("### Try First", text)
        self.assertIn("### Budget / Cheap Extraction Candidates", text)
        self.assertIn("### Premium Judge Candidates", text)
        self.assertIn("### Evidence Gaps", text)
        self.assertIn("### Hard Gate Exclusions", text)
        self.assertIn("Qwen3.7 Plus", text)
        self.assertIn("missing document_reasoning", text)
        self.assertIn("Best route now", text)
        self.assertIn("## Pricing Snapshot Coverage", text)
        self.assertIn("## Benchmark Evidence", text)
        self.assertIn("Benchmark evidence", text)
        self.assertIn("intelligence_index 74.5", text)
        self.assertNotIn("fake-test-key", text)

    def test_pricing_import_openrouter_records_promo_snapshot(self) -> None:
        self.run_cli("init")
        source = self.root / "openrouter-prices.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "id": "nex-agi/nex-n2-pro:free",
                            "pricing": {"prompt": "0", "completion": "0"},
                            "promo": True,
                            "promo_end": "2026-06-22",
                            "regular_prompt_price_per_million": 0.20,
                            "regular_completion_price_per_million": 0.60,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "pricing-import",
                "--source-type",
                "openrouter",
                "--file",
                str(source),
                "--source-url",
                "https://openrouter.ai/models/nex-agi/nex-n2-pro:free",
                "--captured-at",
                "2026-06-20T00:00:00+00:00",
                "--pretty",
            ).stdout
        )
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["snapshots"][0]["model_id"], "nex-n2-pro-openrouter")
        self.assertTrue(result["snapshots"][0]["promo"])
        with sqlite3.connect(self.db) as conn:
            row = conn.execute(
                "SELECT input_price_per_million, output_price_per_million, promo, promo_end, regular_input_price_per_million, regular_output_price_per_million FROM pricing_snapshots"
            ).fetchone()
        self.assertEqual(row[0], 0.0)
        self.assertEqual(row[1], 0.0)
        self.assertEqual(row[2], 1)
        self.assertEqual(row[3], "2026-06-22")
        self.assertAlmostEqual(row[4], 0.20)
        self.assertAlmostEqual(row[5], 0.60)

        # The expired free route can fall below the first eight results.
        self.run_cli("recommend", "--limit", "100")
        report = Path(json.loads(self.run_cli("report").stdout)["report"])
        text = report.read_text(encoding="utf-8")
        self.assertIn("openrouter-prices", text)
        self.assertIn("promotional/temporary", text)
        self.assertIn("https://openrouter.ai/models/nex-agi/nex-n2-pro:free", text)

    def test_pricing_import_litellm_converts_per_token_prices(self) -> None:
        self.run_cli("init")
        source = self.root / "litellm-prices.json"
        source.write_text(
            json.dumps(
                {
                    "google/gemini-3.5-flash": {
                        "input_cost_per_token": 0.00000131,
                        "output_cost_per_token": 0.00000131,
                        "litellm_provider": "gemini",
                    }
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "pricing-import",
                "--source-type",
                "litellm",
                "--file",
                str(source),
                "--source-url",
                "https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json",
                "--captured-at",
                "2026-06-20T00:00:00+00:00",
            ).stdout
        )
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["snapshots"][0]["model_id"], "gemini-3-5-flash")
        self.assertAlmostEqual(result["snapshots"][0]["input_price_per_million"], 1.31)
        self.assertAlmostEqual(result["snapshots"][0]["output_price_per_million"], 1.31)

    def test_pricing_import_llm_prices_current_format(self) -> None:
        self.run_cli("init")
        source = self.root / "llm-prices-current.json"
        source.write_text(
            json.dumps(
                {
                    "updated_at": "2026-06-20",
                    "prices": [
                        {
                            "id": "gemini-3.5-flash",
                            "vendor": "google",
                            "name": "Gemini 3.5 Flash",
                            "input": 1.31,
                            "output": 1.31,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "pricing-import",
                "--source-type",
                "llm-prices",
                "--file",
                str(source),
                "--source-url",
                "https://www.llm-prices.com/current-v1.json",
                "--captured-at",
                "2026-06-20T00:00:00+00:00",
            ).stdout
        )
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["snapshots"][0]["model_id"], "gemini-3-5-flash")
        self.assertAlmostEqual(result["snapshots"][0]["input_price_per_million"], 1.31)

    def test_pricing_import_genai_prices_nested_provider_format(self) -> None:
        self.run_cli("init")
        source = self.root / "genai-prices.json"
        source.write_text(
            json.dumps(
                [
                    {
                        "id": "anthropic",
                        "pricing_urls": ["https://www.anthropic.com/pricing#api"],
                        "models": [
                            {
                                "id": "claude-opus-4-8",
                                "name": "Claude Opus 4.8",
                                "prices": {"input_mtok": 5, "output_mtok": 25},
                            }
                        ],
                    }
                ]
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "pricing-import",
                "--source-type",
                "genai-prices",
                "--file",
                str(source),
                "--source-url",
                "https://github.com/pydantic/genai-prices/blob/main/prices/data.json",
                "--captured-at",
                "2026-06-20T00:00:00+00:00",
            ).stdout
        )
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["snapshots"][0]["model_id"], "claude-opus-4-8-max")
        self.assertAlmostEqual(result["snapshots"][0]["input_price_per_million"], 5.0)
        self.assertAlmostEqual(result["snapshots"][0]["output_price_per_million"], 25.0)

    def test_pricing_import_image_pricing_records_image_native_fields(self) -> None:
        self.run_cli("init")
        source = self.root / "image-prices.json"
        source.write_text(
            json.dumps(
                {
                    "models": [
                        {
                            "id": "qwen-image-edit-plus",
                            "provider": "dashscope",
                            "operation": "image_editing",
                            "price_per_image": 0.03,
                            "billing_unit": "image",
                        },
                        {
                            "id": "qwen-image-edit",
                            "provider": "dashscope",
                            "operation": "image_editing",
                            "price_per_image": 0.045,
                            "billing_unit": "image",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "pricing-import",
                "--source-type",
                "official-image-pricing",
                "--file",
                str(source),
                "--source-url",
                "https://www.alibabacloud.com/help/en/model-studio/models",
                "--pretty",
            ).stdout
        )
        self.assertEqual(result["imported"], 1)
        self.assertIn("qwen-image-edit", result["unmatched"])
        snapshot = result["snapshots"][0]
        self.assertEqual(snapshot["model_id"], "qwen-image-edit-plus")
        self.assertEqual(snapshot["price_validity"], "current")
        self.assertEqual(snapshot["unit"], "image")
        self.assertAlmostEqual(snapshot["image_pricing"]["price_per_image"], 0.03)
        with sqlite3.connect(self.db) as conn:
            row = conn.execute("SELECT unit, input_price_per_million, raw_json FROM pricing_snapshots").fetchone()
        self.assertEqual(row[0], "image")
        self.assertAlmostEqual(row[1], 0.03)
        self.assertAlmostEqual(json.loads(row[2])["image_pricing"]["price_per_image"], 0.03)
        self.run_cli("recommend", "--task", "image-cleanup-inpainting-v1", "--limit", "12")
        report = Path(json.loads(self.run_cli("report", "image-cleanup-inpainting-v1").stdout)["report"])
        report_text = report.read_text(encoding="utf-8")
        qwen_row = next(line for line in report_text.splitlines() if "| Qwen Image Edit Plus |" in line)
        self.assertIn("official-image-pricing", qwen_row)
        self.assertNotIn("missing_price", qwen_row)
        qwen_brief = next(line for line in report_text.splitlines() if "`Qwen Image Edit Plus`" in line)
        self.assertIn("benchmark missing", qwen_brief)
        self.assertIn("image 0.03", qwen_brief)

    def test_recommend_uses_pricing_and_benchmark_evidence_as_fit_inputs(self) -> None:
        self.run_cli("init")
        baseline = json.loads(
            self.run_cli("recommend", "--task", "image-cleanup-inpainting-v1", "--limit", "12", "--no-record", "--pretty").stdout
        )
        baseline_qwen = [row for row in baseline["recommendations"] if row["model_id"] == "qwen-image-edit-plus"][0]

        price_source = self.root / "qwen-prices.json"
        price_source.write_text(
            json.dumps(
                {
                    "models": [
                        {
                            "id": "qwen-image-edit-plus",
                            "provider": "dashscope",
                            "operation": "image_editing",
                            "price_per_image": 0.01,
                            "billing_unit": "image",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.run_cli(
            "pricing-import",
            "--source-type",
            "official-image-pricing",
            "--file",
            str(price_source),
            "--source-url",
            "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
        )

        benchmark_source = self.root / "qwen-aa-image.json"
        benchmark_source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "slug": "qwen-image-edit-plus",
                            "name": "Qwen Image Edit Plus",
                            "creator": "Qwen",
                            "quality": {"image_editing_elo": 1300},
                            "performance": {"median_generation_time_seconds": 5},
                            "pricing": {"price_per_image": 0.01},
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.run_cli(
            "benchmark-import",
            "--source-type",
            "artificial-analysis-image-models",
            "--file",
            str(benchmark_source),
            "--source-url",
            "https://artificialanalysis.ai/image/leaderboard/editing",
            "--captured-at",
            "2026-06-24T00:00:00+00:00",
        )

        data = json.loads(
            self.run_cli("recommend", "--task", "image-cleanup-inpainting-v1", "--limit", "12", "--no-record", "--pretty").stdout
        )
        qwen = [row for row in data["recommendations"] if row["model_id"] == "qwen-image-edit-plus"][0]
        self.assertGreater(qwen["score"], baseline_qwen["score"])
        self.assertTrue(data["pricing"]["used_as_fit_score_input"])
        self.assertTrue(data["benchmarks"]["used_as_fit_score_input"])
        components = qwen["rationale"]["score_components"]
        self.assertEqual(components["quality_source"], "benchmark:image_editing_elo")
        self.assertEqual(components["cost_source"], "pricing:official-image-pricing")
        self.assertEqual(components["speed_source"], "benchmark:median_generation_time_seconds")
        self.assertTrue(components["evidence_used_as_fit_score_input"])

    def test_benchmark_price_without_pricing_snapshot_does_not_drive_cost_score(self) -> None:
        self.run_cli("init")
        benchmark_source = self.root / "qwen-aa-image.json"
        benchmark_source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "slug": "qwen-image-edit-plus",
                            "name": "Qwen Image Edit Plus",
                            "creator": "Qwen",
                            "quality": {"image_editing_elo": 1300},
                            "pricing": {"price_per_image": 0.01},
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.run_cli(
            "benchmark-import",
            "--source-type",
            "artificial-analysis-image-models",
            "--file",
            str(benchmark_source),
            "--source-url",
            "https://artificialanalysis.ai/image/leaderboard/editing",
            "--captured-at",
            "2026-06-24T00:00:00+00:00",
        )

        data = json.loads(
            self.run_cli("recommend", "--task", "image-cleanup-inpainting-v1", "--limit", "12", "--no-record", "--pretty").stdout
        )
        qwen = [row for row in data["recommendations"] if row["model_id"] == "qwen-image-edit-plus"][0]
        components = qwen["rationale"]["score_components"]
        self.assertEqual(components["quality_source"], "benchmark:image_editing_elo")
        self.assertEqual(components["cost_source"], "seed_prior")
        self.assertFalse(data["pricing"]["used_as_fit_score_input"])
        self.assertTrue(data["benchmarks"]["used_as_fit_score_input"])

    def test_benchmark_import_openrouter_records_index_scores(self) -> None:
        self.run_cli("init")
        source = self.root / "openrouter-benchmarks.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "source": "artificial-analysis",
                            "model_permaslug": "openai/gpt-5.5-20260423",
                            "display_name": "GPT-5.5 (xhigh)",
                            "intelligence_index": 74.5,
                            "coding_index": 65.0,
                            "agentic_index": 58.25,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "benchmark-import",
                "--source-type",
                "openrouter-benchmarks",
                "--file",
                str(source),
                "--source-url",
                "https://openrouter.ai/api/v1/benchmarks",
                "--captured-at",
                "2026-06-22T00:00:00+00:00",
                "--pretty",
            ).stdout
        )
        self.assertEqual(result["rows_seen"], 1)
        self.assertEqual(result["imported_scores"], 3)
        self.assertEqual(result["matched_models"], ["gpt-5-5-high"])
        with sqlite3.connect(self.db) as conn:
            rows = conn.execute(
                "SELECT model_id, benchmark, metric, score, url FROM benchmark_scores ORDER BY metric"
            ).fetchall()
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0][0], "gpt-5-5-high")
        self.assertEqual(rows[0][1], "openrouter:artificial-analysis")
        self.assertEqual(rows[0][4], "https://openrouter.ai/api/v1/benchmarks")

    def test_benchmark_import_matches_source_alias_variants(self) -> None:
        self.run_cli("init")
        source = self.root / "openrouter-benchmarks.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "model_permaslug": "anthropic/claude-4.8-opus-20260528",
                            "display_name": "Claude Opus 4.8",
                            "intelligence_index": 60.0,
                        },
                        {
                            "model_permaslug": "qwen/qwen3.7-max-20260520",
                            "display_name": "Qwen3.7 Max",
                            "intelligence_index": 55.0,
                        },
                        {
                            "model_permaslug": "mistralai/mistral-medium-3.5-20260430",
                            "display_name": "Mistral Medium 3.5",
                            "intelligence_index": 50.0,
                        },
                        {
                            "model_permaslug": "moonshotai/kimi-k2.6-20260420",
                            "display_name": "Kimi K2.6",
                            "intelligence_index": 57.0,
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "benchmark-import",
                "--source-type",
                "openrouter-benchmarks",
                "--file",
                str(source),
                "--source-url",
                "https://openrouter.ai/api/v1/benchmarks",
            ).stdout
        )
        self.assertEqual(result["imported_scores"], 4)
        self.assertEqual(
            result["matched_models"],
            ["claude-opus-4-8-max", "kimi-k2-6", "mistral-medium-3-5", "qwen3-7-max"],
        )

    def test_benchmark_import_artificial_analysis_records_eval_and_performance(self) -> None:
        self.run_cli("init")
        source = self.root / "aa-language-models.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "name": "MiniMax-M3",
                            "slug": "minimax-m3",
                            "model_creator": {"name": "MiniMax"},
                            "evaluations": {
                                "artificial_analysis_intelligence_index": 51.2,
                                "artificial_analysis_coding_index": 47.3,
                                "artificial_analysis_agentic_index": None,
                            },
                            "performance": {
                                "median_output_tokens_per_second": 37.5,
                                "median_time_to_first_token_seconds": 0.9,
                            },
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "benchmark-import",
                "--source-type",
                "artificial-analysis-language-models",
                "--file",
                str(source),
                "--source-url",
                "https://artificialanalysis.ai/api/v2/language/models/free",
                "--captured-at",
                "2026-06-22T00:00:00+00:00",
            ).stdout
        )
        self.assertEqual(result["rows_seen"], 1)
        self.assertEqual(result["imported_scores"], 4)
        self.assertEqual(result["matched_models"], ["minimax-m3"])
        self.assertNotIn("api_key", json.dumps(result).lower())
        with sqlite3.connect(self.db) as conn:
            metrics = {
                row[0]: row[1]
                for row in conn.execute(
                    "SELECT metric, score FROM benchmark_scores WHERE model_id = ?",
                    ("minimax-m3",),
                )
            }
        self.assertAlmostEqual(metrics["artificial_analysis_intelligence_index"], 51.2)
        self.assertAlmostEqual(metrics["median_output_tokens_per_second"], 37.5)

    def test_benchmark_import_artificial_analysis_image_models(self) -> None:
        self.run_cli("init")
        source = self.root / "aa-image-models.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "slug": "qwen-image-edit-plus",
                            "name": "Qwen Image Edit Plus",
                            "creator": "Qwen",
                            "quality": {"image_editing_elo": 1210},
                            "performance": {"median_generation_time_seconds": 7.5},
                            "pricing": {"price_per_image": 0.03},
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "benchmark-import",
                "--source-type",
                "artificial-analysis-image-models",
                "--file",
                str(source),
                "--source-url",
                "https://artificialanalysis.ai/image/leaderboard/editing",
                "--captured-at",
                "2026-06-23T00:00:00+00:00",
                "--pretty",
            ).stdout
        )
        self.assertEqual(result["imported_scores"], 3)
        self.assertEqual(result["matched_models"], ["qwen-image-edit-plus"])
        self.assertEqual({row["metric"] for row in result["scores"]}, {"image_editing_elo", "median_generation_time_seconds", "price_per_image"})

    def test_benchmark_import_dry_run_does_not_write_scores(self) -> None:
        self.run_cli("init")
        source = self.root / "openrouter-benchmarks.json"
        source.write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "model_permaslug": "deepseek/deepseek-v4-pro-20260423",
                            "display_name": "DeepSeek V4 Pro",
                            "intelligence_index": 55.0,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        result = json.loads(
            self.run_cli(
                "benchmark-import",
                "--source-type",
                "openrouter-benchmarks",
                "--file",
                str(source),
                "--source-url",
                "https://openrouter.ai/api/v1/benchmarks",
                "--dry-run",
            ).stdout
        )
        self.assertEqual(result["imported_scores"], 1)
        self.assertEqual(result["matched_models"], ["deepseek-v4-pro-max"])
        with sqlite3.connect(self.db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0]
        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
