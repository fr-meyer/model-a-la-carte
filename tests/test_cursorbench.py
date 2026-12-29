from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from model_carte import cli


class CursorBenchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "registry.sqlite"
        self.invoke("init")

    def invoke(self, *args: str, expected: int = 0) -> dict:
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli.main(["--root", str(self.root), "--db", str(self.db), *args])
        self.assertEqual(code, expected, stderr.getvalue())
        return json.loads(stdout.getvalue()) if code == 0 else {"error": stderr.getvalue()}

    def snapshot(self, version: str = "3.1", date: str = "2026-07-13", score: float = 0.42) -> dict:
        return {"benchmark_version": version, "source_date": date, "data": [{"model_id": "Nex-N2-Pro", "success_rate": score}]}

    def import_snapshot(self, payload: dict, *extra: str, expected: int = 0) -> dict:
        path = self.root / "cursorbench.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return self.invoke("benchmark-import", "--source-type", "cursorbench", "--file", str(path), "--source-url", "https://example.org/cursorbench", "--captured-at", "2026-07-14T00:00:00+00:00", *extra, expected=expected)

    def test_versions_and_provenance_survive_import_and_latest_selection(self) -> None:
        for version, date, score in [("3.0", "2026-07-01", 0.91), ("3.1", "2026-07-13", 0.42)]:
            result = self.import_snapshot(self.snapshot(version, date, score))
            self.assertEqual(result["imported_scores"], 1)
            self.assertEqual(result["scores"][0]["benchmark_version"], version)
            self.assertEqual(result["scores"][0]["source_date"], date)
            self.assertEqual(result["matched_models"], ["nex-n2-pro-openrouter"])
        self.import_snapshot(self.snapshot("3.1", "2026-07-13", 0.51))
        with cli.connect(self.db) as conn:
            scores = {row["benchmark"]: row for row in cli.latest_benchmark_scores(conn, "nex-n2-pro-openrouter")}
        self.assertEqual(set(scores), {"cursorbench:3.0", "cursorbench:3.1"})
        self.assertEqual(scores["cursorbench:3.0"]["score"], 0.91)
        self.assertEqual(scores["cursorbench:3.1"]["score"], 0.51)
        for row in scores.values():
            self.assertEqual(row["benchmark_family"], "CursorBench")
            self.assertEqual(row["url"], "https://example.org/cursorbench")
            self.assertEqual(row["extracted_at"], "2026-07-14T00:00:00.000000+00:00")
            self.assertTrue(row["advisory_only"])
            self.assertTrue(row["vendor_controlled"])

    def test_invalid_snapshots_fail_without_partial_score_writes(self) -> None:
        invalid = []
        for field, values in [("benchmark_version", [None, 3.1, "", "3", "3.1\n"]), ("source_date", [None, "2026-07-15", "2026-02-30", "20260713", "2026-07-13T00:00:00Z"])]:
            for value in values:
                payload = self.snapshot()
                payload[field] = value
                invalid.append(payload)
        for score in [None, True, "0.42", -0.1, 1.1, float("nan"), float("inf"), 10 ** 400]:
            payload = self.snapshot()
            payload["data"].append({"model_id": "nex-n2-pro-openrouter", "success_rate": score})
            invalid.append(payload)
        for field, value in [("benchmark_version", "3.0"), ("source_date", "2026-07-01")]:
            payload = self.snapshot()
            payload["data"][0][field] = value
            invalid.append(payload)
        for data in [[], ["invalid"], [{"model_id": " ", "success_rate": 0.42}]]:
            payload = self.snapshot()
            payload["data"] = data
            invalid.append(payload)
        for payload in invalid:
            with self.subTest(payload=payload):
                self.import_snapshot(payload, expected=2)
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0], 0)

    def test_source_attribution_requires_absolute_http_url(self) -> None:
        for url in [
            "https://example.org/?token=synthetic", "https://example.org/#private", "https://example.org/?version=3.1&key=x",
            "", "not-a-url", "file:///private/path", "https://", "https:///snapshot",
            "https://example.org:bad", "https://example.org:65536", "https://[invalid",
            "https://example.org/a b", "https://example.org\n/path", "https://user:password@example.org/data",
            "https://example.org\\private", "https://example.org/%broken", "https://.", "https://%20",
            "https://example.org/<>", "https://example.org:", "https://[::1]extra", "https://example..org",
        ]:
            with self.subTest(url=url):
                self.import_snapshot(self.snapshot(), "--source-url", url, expected=2)
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0], 0)
        for url in ["http://example.org/cursorbench", "https://example.org:443/data?version=3.1", "https://[2001:db8::1]/v3.1"]:
            with self.subTest(url=url):
                self.assertEqual(self.import_snapshot(self.snapshot(), "--source-url", url)["source_url"], url)

    def test_conflicting_aliases_fail_before_any_score_write_in_either_order(self) -> None:
        rows = [{"model_id": "Nex-N2-Pro", "success_rate": 0.2}, {"model_id": "nex-n2-pro-openrouter", "success_rate": 0.9}]
        for ordered in [rows, list(reversed(rows))]:
            with self.subTest(rows=ordered):
                payload = self.snapshot()
                payload["data"] = ordered
                result = self.import_snapshot(payload, expected=2)
                self.assertIn("conflicting scores", result["error"])
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0], 0)

    def test_identical_duplicate_aliases_are_explicitly_rejected(self) -> None:
        payload = self.snapshot()
        payload["data"].append({"model_id": "nex-n2-pro-openrouter", "success_rate": 0.42})
        result = self.import_snapshot(payload, expected=2)
        self.assertIn("duplicate scores", result["error"])
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0], 0)

    def test_capture_offsets_and_fractional_seconds_order_by_utc_instant(self) -> None:
        captures = [(0.91, "2026-07-14T01:00:00+02:00", "2026-07-13T23:00:00.000000+00:00"), (0.42, "2026-07-14T00:30:00Z", "2026-07-14T00:30:00.000000+00:00"), (0.51, "2026-07-14T00:30:00.5Z", "2026-07-14T00:30:00.500000+00:00"), (0.19, "2026-07-14T00:30:00+00:00", "2026-07-14T00:30:00.000000+00:00")]
        for score, captured, expected in captures:
            result = self.import_snapshot(self.snapshot(score=score), "--captured-at", captured)
            self.assertEqual(result["captured_at"], expected)
            with cli.connect(self.db) as conn:
                latest = cli.latest_benchmark_scores(conn, "nex-n2-pro-openrouter")[0]
            self.assertEqual(latest["score"], 0.51 if score == 0.19 else score)
        self.assertEqual(latest["extracted_at"], "2026-07-14T00:30:00.500000+00:00")

    def test_fractional_capture_precision_is_preserved_with_utc_and_offsets(self) -> None:
        for fraction, micros in [("1", "100000"), ("12", "120000"), ("123", "123000"), ("1234", "123400"), ("12345", "123450"), ("123456", "123456")]:
            for offset, utc_prefix in [("Z", "2026-07-14T00:30:00"), ("+01:00", "2026-07-13T23:30:00"), ("-02:30", "2026-07-14T03:00:00")]:
                with self.subTest(fraction=fraction, offset=offset):
                    captured = f"2026-07-14T00:30:00.{fraction}{offset}"
                    expected = f"{utc_prefix}.{micros}+00:00"
                    result = self.import_snapshot(self.snapshot(), "--captured-at", captured)
                    self.assertEqual(result["captured_at"], expected)
                    with cli.connect(self.db) as conn:
                        stored = conn.execute("SELECT extracted_at FROM benchmark_scores ORDER BY id DESC LIMIT 1").fetchone()[0]
                    self.assertEqual(stored, expected)

    def test_invalid_capture_timestamps_fail_before_score_writes(self) -> None:
        for captured in ["", "zulu", "2026-07-14", "2026-07-14T00:00:00", "2026-02-30T00:00:00Z", "2026-07-14T25:00:00Z", "2026-07-14T00:00:00+24:00", "2026-07-14T00:00:00+00:99", "2026-07-14T00:00:00.1234567Z", "0001-01-01T00:00:00+01:00"]:
            with self.subTest(captured=captured):
                self.import_snapshot(self.snapshot(), "--captured-at", captured, expected=2)
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0], 0)

    def test_dry_run_and_unknown_models_do_not_write_scores(self) -> None:
        payload = self.snapshot()
        payload["data"].append({"model_id": "unknown-fixture-model", "success_rate": 0.77})
        result = self.import_snapshot(payload, "--dry-run")
        self.assertEqual(result["imported_scores"], 1)
        self.assertEqual(result["unmatched"], ["unknown-fixture-model"])
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM benchmark_scores").fetchone()[0], 0)
        result = self.import_snapshot(payload)
        self.assertEqual(result["imported_scores"], 1)
        self.assertEqual(result["unmatched"], ["unknown-fixture-model"])

    def test_unregistered_provider_and_dated_variants_do_not_inherit_scores(self) -> None:
        payload = self.snapshot()
        payload["data"] = [
            {"model_id": "unknown-provider/Nex-N2-Pro", "success_rate": 0.71},
            {"model_id": "minimax-m3-20260713", "success_rate": 0.52},
            {"model_id": "minimax/minimax-m3", "success_rate": 0.37},
        ]
        result = self.import_snapshot(payload)
        self.assertEqual(result["matched_models"], ["minimax-m3"])
        self.assertEqual(result["unmatched"], ["minimax-m3-20260713", "unknown-provider/Nex-N2-Pro"])
        with cli.connect(self.db) as conn:
            self.assertEqual(cli.latest_benchmark_scores(conn, "nex-n2-pro-openrouter"), [])
            self.assertEqual(cli.latest_benchmark_scores(conn, "minimax-m3")[0]["score"], 0.37)

    def test_reinitialization_keeps_existing_task_specs(self) -> None:
        path = self.root / "task-specs" / "coding-v1.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["benchmark_selectors"] = [{"id": "custom", "benchmark": "Vendor data"}]
        path.write_text(json.dumps(saved), encoding="utf-8")
        self.invoke("init")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), saved)

    def test_json_markdown_and_selectors_show_advisory_versioned_evidence(self) -> None:
        for version, date in [("3.0", "2026-07-01"), ("3.1", "2026-07-13")]:
            self.import_snapshot(self.snapshot(version, date))
        recommendations = self.invoke("recommend", "--task", "coding-v1", "--limit", "100")
        model = next(row for row in recommendations["recommendations"] if row["model_id"] == "nex-n2-pro-openrouter")
        self.assertEqual({row["benchmark_version"] for row in model["benchmark_scores"]}, {"3.0", "3.1"})
        report = Path(self.invoke("report", "coding-v1")["report"]).read_text()
        for text in ["CursorBench 3.0", "CursorBench 3.1", "2026-07-01", "2026-07-13", "https://example.org/cursorbench", "vendor-controlled advisory", "same-version comparisons only"]:
            self.assertIn(text, report)
        for profile in ["coding-v1", "openclaw-repo-review-v1"]:
            selectors = cli.default_task_spec(profile)["benchmark_selectors"]
            selector = next(item for item in selectors if item["id"] == "cursorbench")
            self.assertTrue(selector["version_required"])
            self.assertTrue(selector["source_date_required"])
            self.assertTrue(selector["advisory_only"])
        self.assertNotIn("cursorbench", cli.SOURCE_ADAPTERS)

    def test_cursorbench_import_does_not_change_fit_scores(self) -> None:
        before = self.invoke("recommend", "--task", "coding-v1", "--limit", "100", "--no-record")
        self.import_snapshot(self.snapshot(score=1.0))
        after = self.invoke("recommend", "--task", "coding-v1", "--limit", "100", "--no-record")
        self.assertEqual([(row["model_id"], row["score"]) for row in before["recommendations"]], [(row["model_id"], row["score"]) for row in after["recommendations"]])
        model = next(row for row in after["recommendations"] if row["model_id"] == "nex-n2-pro-openrouter")
        self.assertFalse(model["rationale"]["score_components"]["benchmarks_used_in_score"])

    def test_existing_quality_evidence_is_preserved_alongside_cursorbench(self) -> None:
        path = self.root / "openrouter.json"
        payload = {"data": [{"model_permaslug": "Nex-N2-Pro", "coding_index": 73}]}
        path.write_text(json.dumps(payload), encoding="utf-8")
        self.invoke("benchmark-import", "--source-type", "openrouter-benchmarks", "--file", str(path),
                    "--source-url", "https://example.org/openrouter")

        def recommendation() -> dict:
            result = self.invoke("recommend", "--task", "openclaw-repo-review-v1", "--limit", "100", "--no-record")
            return next(row for row in result["recommendations"] if row["model_id"] == "nex-n2-pro-openrouter")

        before = recommendation()
        self.import_snapshot(self.snapshot(score=0.0))
        self.import_snapshot(self.snapshot(version="3.0", score=1.0))
        after = recommendation()
        self.assertEqual(before["score"], after["score"])
        self.assertEqual(after["rationale"]["score_components"]["quality_source"], "benchmark:coding_index")
        for text in ["coding_index 73", "CursorBench 3.0", "CursorBench 3.1"]:
            self.assertIn(text, after["benchmark_summary"])


if __name__ == "__main__":
    unittest.main()
