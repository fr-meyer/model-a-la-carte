from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path

from model_carte import cli


AS_OF = dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc)
SPEC = {"constraints": {"max_input_price_per_million": 0.1, "max_output_price_per_million": 0.1},
        "weights": {"quality": 0, "speed": 0, "capability": 0, "cost": 1}}


def snapshot(**overrides: object) -> dict:
    values = {"captured_at": "2026-06-30T12:00:00Z", "currency": "USD", "source_type": "official-provider",
              "input_price_per_million": 0, "output_price_per_million": 0, **overrides}
    return {**values, **cli.pricing_validity(values, AS_OF)}


class PricingValidityTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "registry.sqlite"
        self.invoke("init")

    def invoke(self, *args: str) -> dict:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(["--root", str(self.root), "--db", str(self.db), *args]), 0)
        return json.loads(output.getvalue())

    def import_rows(self, *rows: dict) -> list[dict]:
        path = self.root / "prices.json"
        path.write_text(json.dumps([{"id": "mistral-medium-3-5", "output_price_per_million": 0.1, **row}
                                   for row in rows]), encoding="utf-8")
        return self.invoke("pricing-import", "--source-type", "official-provider", "--file", str(path),
                           "--source-url", "https://example.org/prices")["snapshots"]

    def test_latest_uses_instants_and_breaks_ties_by_import_order(self) -> None:
        self.import_rows({"captured_at": "2026-07-01T01:00:00+03:00"},
                         {"captured_at": "2026-06-30T23:00:00.1Z"},
                         {"captured_at": "2026-06-30T19:00:00.100000-04:00"},
                         {"captured_at": "2026-07-01T00:00:00.001Z"},
                         {"captured_at": "malformed"})
        with cli.connect(self.db) as conn:
            price = cli.latest_pricing_snapshot(conn, "mistral-medium-3-5", as_of=AS_OF)
        self.assertEqual(price["price_checked_at"], "2026-06-30T19:00:00.100000-04:00")
        self.assertEqual(price["price_validity"], "current")

    def test_invalid_or_future_only_retained_without_cost_credit(self) -> None:
        self.import_rows({"captured_at": "2026-06-30T12:00:00"}, {"captured_at": "2026-07-01T00:00:01Z"})
        with cli.connect(self.db) as conn:
            price = cli.latest_pricing_snapshot(conn, "mistral-medium-3-5", as_of=AS_OF)
        self.assertEqual(price["price_validity"], "unknown")
        self.assertIsNone(cli.evidence_cost_signal(SPEC, price, []))

    def test_import_rejects_invalid_prices_before_sqlite_coercion(self) -> None:
        path = self.root / "invalid.json"
        for fields in (
            {"input_price_per_million": "NaN"}, {"output_price_per_million": False},
            {"regular_input_price_per_million": {"base": True}}, {"regular_output_price_per_million": "N/A"},
            {"input_cost_per_token": "1e308"}, {"price_per_image": "Infinity"},
            {"price_per_megapixel": -1}, {"price_per_credit": False}, {"credits_per_image": "0,1"},
            {"price_per_credit": 1e308, "credits_per_image": 2}, {"price_per_image": float("nan")},
        ):
            image = any(key.endswith(("_image", "_megapixel", "_credit")) for key in fields)
            source = "official-image-pricing" if image else "official-provider"
            model = "qwen-image-edit-plus" if image else "mistral-medium-3-5"
            row = {"id": model, "output_price_per_million": 0.1}
            path.write_text(json.dumps([row, {**row, **fields}]))
            stderr = io.StringIO()
            with self.subTest(fields=fields), contextlib.redirect_stderr(stderr):
                code = cli.main(["--root", str(self.root), "--db", str(self.db), "pricing-import", "--source-type", source,
                                 "--file", str(path), "--source-url", "https://example.org/prices"])
                self.assertEqual(code, 2)
                self.assertIn("Invalid price", stderr.getvalue())
        with cli.connect(self.db) as conn:
            for table in ("pricing_sources", "pricing_snapshots"):
                self.assertEqual(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    def test_optional_prices_and_openrouter_variable_rates(self) -> None:
        row = self.import_rows({"input_price_per_million": None, "output_price_per_million": {"base": "$1,000.25"}})[0]
        self.assertIsNone(row["input_price_per_million"])
        self.assertEqual(row["output_price_per_million"], 1000.25)
        path = self.root / "openrouter.json"
        path.write_text(json.dumps({"data": [
            {"id": "mistral-medium-3-5", "pricing": {"prompt": "-1", "completion": -1}},
            {"id": "nex-agi/nex-n2-pro:free", "pricing": {"prompt": "0", "completion": "1e-6"}},
        ]}))
        result = self.invoke("pricing-import", "--source-type", "openrouter", "--file", str(path),
                             "--source-url", "https://example.org/prices")
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["skipped_without_price"], ["mistral-medium-3-5"])
        self.assertEqual(result["snapshots"][0]["input_price_per_million"], 0)
        self.assertEqual(result["snapshots"][0]["output_price_per_million"], 1)

    def test_missing_capture_defaults_but_empty_or_null_stay_unknown(self) -> None:
        rows = self.import_rows({}, {"captured_at": ""}, {"captured_at": None})
        self.assertEqual([row["price_validity"] for row in rows], ["current", "unknown", "unknown"])

    def test_megapixel_quote_cannot_unlock_stale_or_negative_benchmark_price(self) -> None:
        price = snapshot(image_pricing={"price_per_megapixel": 0.01})
        spec = {"constraints": {"max_price_per_image": 0.05}}
        for value in (-10, 0.01):
            metric = {"metric": "price_per_image", "score": value, "extracted_at": "2020-01-01T00:00:00Z"}
            self.assertIsNone(cli.evidence_cost_signal(spec, price, [metric]))

    def test_stale_and_unknown_prices_cannot_score(self) -> None:
        for fields, expected in [
            ({"captured_at": "2026-06-01T00:00:00Z"}, "stale"),
            ({"captured_at": "2026-07-01T00:00:01+01:60"}, "unknown"),
            ({"captured_at": "2026-06-30"}, "unknown"),
            ({"currency": "JPY"}, "unknown"),
            ({"output_price_per_million": -1}, "unknown"),
            ({"promo": True}, "unknown"),
            ({"promo": True, "promo_end": "2026-02-30"}, "unknown"),
            ({"promo": True, "promo_end": "2026-06-30", "regular_input_price_per_million": 0.2}, "stale"),
        ]:
            with self.subTest(fields=fields):
                price = snapshot(**fields)
                self.assertEqual(price["price_validity"], expected)
                self.assertIn("rerun", price["rerun_trigger"])
                self.assertIsNone(cli.evidence_cost_signal(SPEC, price, []))

    def test_promo_boundary_switches_from_free_to_fresh_regular_pair(self) -> None:
        for end, status, basis, expected in [
            ("2026-07-08", "promo_active", "snapshot", 100),
            ("2026-07-07", "promo_expiring", "snapshot", 100),
            ("2026-07-01", "promo_expiring", "snapshot", 100),
            ("2026-07-01T02:00:00+02:00", "current", "regular", 50),
            ("2026-06-30", "current", "regular", 50),
        ]:
            with self.subTest(end=end):
                price = snapshot(promo=True, promo_end=end, regular_input_price_per_million=0.1,
                                 regular_output_price_per_million=0.1)
                self.assertEqual(price["price_validity"], status)
                self.assertEqual(price["price_basis"], basis)
                self.assertEqual(cli.evidence_cost_signal(SPEC, price, [])["score"], expected)
                if basis == "regular":
                    self.assertIn("in 0.1, out 0.1, promo expired", cli.report_pricing_summary(price))

    def test_zero_price_image_promo_is_retained_but_expires(self) -> None:
        path = self.root / "images.json"
        path.write_text(json.dumps([{"id": "qwen-image-edit-plus", "price_per_image": 0, "promo_end": "2000-01-07"}]))
        imported = self.invoke("pricing-import", "--source-type", "official-image-pricing", "--file", str(path),
                               "--source-url", "https://example.org/images")
        self.assertEqual(imported["imported"], 1)
        self.assertEqual(imported["snapshots"][0]["input_price_per_million"], 0)
        self.assertEqual(imported["snapshots"][0]["price_basis"], "unavailable")

    def test_stale_image_snapshot_does_not_unlock_benchmark_or_token_prices(self) -> None:
        price = snapshot(image_pricing={"price_per_image": 0.01}, captured_at="2025-12-01T00:00:00Z")
        spec = {"constraints": {"max_price_per_image": 0.05}}
        self.assertIsNone(cli.evidence_cost_signal(spec, price, [{"metric": "price_per_image", "score": 0.01}]))
        self.assertIsNone(cli.evidence_cost_signal(SPEC, snapshot(image_pricing={"price_per_image": 0.01}), []))

    def test_seed_penalty_only_applies_to_seed_cost_and_expired_free_seed_is_excluded(self) -> None:
        with cli.connect(self.db) as conn:
            rows = {row["id"]: row for row in cli.fetch_models(conn)}
        row = rows["mistral-medium-3-5"]
        _, before = cli.score_model(row, SPEC, offline=True, price_as_of=AS_OF)
        self.assertEqual(before["score_components"]["price_penalty"], 50)
        score, after = cli.score_model(row, SPEC, snapshot(), offline=True, price_as_of=AS_OF)
        self.assertEqual(score, 100)
        self.assertEqual(after["score_components"]["price_penalty"], 0)
        _, disabled = cli.score_model(row, {**SPEC, "weights": {"quality": 1, "cost": 0}}, offline=True)
        self.assertEqual(disabled["score_components"]["price_penalty"], 0)
        for price in (None, snapshot(promo=True, promo_end="2026-06-22")):
            score, result = cli.score_model(rows["nex-n2-pro-openrouter"], SPEC, price, offline=True, price_as_of=AS_OF)
            self.assertEqual(score, 0)
            self.assertFalse(result["score_components"]["pricing_used_in_score"])
            self.assertEqual(result["score_components"]["cost_source"], "expired_promo_seed")

    def test_report_keeps_original_price_guidance_after_new_import(self) -> None:
        row = self.import_rows({"captured_at": "2000-01-01T00:00:00Z", "promo_end": "2000-01-07",
                                "regular_output_price_per_million": 0.5})[0]
        self.assertEqual(row["price_validity"], "stale")
        result = self.invoke("recommend", "--task", "coding-v1", "--limit", "100")
        self.assertIn("mistral-medium-3-5", result["pricing"]["snapshots_unusable"])
        recommendation = next(r for r in result["recommendations"] if r["model_id"] == "mistral-medium-3-5")
        policy_price = cli.compact_policy_recommendation(recommendation)["pricing"]
        self.assertEqual(policy_price["price_basis"], "unavailable")
        self.assertEqual(policy_price["price_as_of"], result["pricing"]["as_of"])
        self.import_rows({"input_price_per_million": 0.1})
        text = Path(self.invoke("report", "coding-v1")["report"]).read_text(encoding="utf-8")
        for expected in ("Price/quality ranking as of", result["pricing"]["as_of"], "promo expired",
                         "regular output 0.5", "Price validity `stale`", policy_price["rerun_trigger"],
                         "https://example.org/prices"):
            self.assertIn(expected, text)
