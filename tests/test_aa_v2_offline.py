"""Offline Artificial Analysis integration checks using a temporary SQLite registry."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import socket
import sqlite3
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from model_carte import cli

SOURCE = "artificial-analysis-language-models"
URL = "https://artificialanalysis.ai/api/v2/language/models/free"
WHEN = "2026-12-17T04:00:00Z"
INDEX = "artificial_analysis_intelligence_index"
OLD = "median_output_tokens_per_second"
MEANS = {
    "mean_output_tokens_per_second": 32.5,
    "mean_time_to_first_token_seconds": 1.25,
    "mean_time_to_first_answer_token_seconds": 2.75,
}


def row(letter):
    return {
        "id": f"synthetic-id-{letter}",
        "slug": f"fiction.{letter}-20261201",
        "name": f"Mock name {letter}",
        "release_date": None,
        "model_creator": {"name": "Fiction Lab", "id": "fiction", "slug": "fiction"},
        "evaluations": {
            INDEX: 55.0,
            "artificial_analysis_coding_index": None,
            "artificial_analysis_agentic_index": None,
        },
        "pricing": {"price_1m_input_tokens": 0.1, "price_1m_output_tokens": 0.2},
        "performance": {
            OLD: None,
            "median_time_to_first_token_seconds": None,
            "median_time_to_first_answer_token_seconds": None,
            "median_end_to_end_response_time_seconds": None,
        },
        "performance_v3": dict(MEANS),
    }


def page(number, count, *rows):
    return {
        "tier": "free",
        "intelligence_index_version": 7.2,
        "pagination": {"page": number, "page_size": len(rows),
                       "total_pages": count, "has_more": number < count},
        "data": list(rows),
    }


RATE = "mean_output_tokens_per_second"
FIRST = "mean_time_to_first_token_seconds"
EARLIER = "2026-12-16T04:00:00Z"


class AAV2(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "fixture.sqlite"
        self.calls = []
        self.pages = {1: page(1, 2, row("a")), 2: page(2, 2, row("b"))}
        self.add_model("a", "fiction-a")
        self.add_model("b", "fiction-b")

        def stub(target, name, **opts):
            item = patch.object(target, name, create=True, **opts)
            item.start()
            self.addCleanup(item.stop)

        blocked = AssertionError("Unexpected network or profile access")
        stub(socket.socket, "connect", side_effect=blocked)
        stub(socket, "getaddrinfo", side_effect=blocked)
        stub(urllib.request, "urlopen", side_effect=blocked)
        stub(cli, "load_openclaw_profile_env", side_effect=blocked)
        stub(cli, "MODEL_ALIAS_SEEDS", new={})
        stub(cli, "source_env_status", return_value={
            "status": "ready", "action": "offline_fixture", "required_env": [],
            "optional_env": [], "ready_required_env_names": [],
            "missing_required_env_names": [], "ready_optional_env_names": [],
        })
        stub(cli, "source_fetch_headers", return_value={})
        stub(cli, "http_get_json", side_effect=self.reply)

    def add_model(self, letter, alias):
        routes = [{"route": f"local/synthetic-{letter}", "alias": alias}]
        with contextlib.closing(cli.connect(self.db)) as db, db:
            db.execute("""
                INSERT INTO models
                (id, canonical_name, provider, route, routes_json, role, status,
                 quality_prior, speed_prior, cost_prior, capabilities_json,
                 credential_env_json, updated_at)
                VALUES (?, ?, 'fiction', ?, ?, 'test', 'test', 50, 15, 50,
                        '[]', '[]', ?)
                """, (f"local-{letter}", f"Test {letter}", routes[0]["route"],
                      json.dumps(routes), WHEN))

    def reply(self, url, headers, timeout):
        self.assertEqual(url.split("?", 1)[0], URL)
        self.assertEqual(headers, {})
        query = parse_qs(urlsplit(url).query)
        self.assertFalse(set(query) - {"page"})
        n = int(query.get("page", ["1"])[0])
        self.assertNotIn(n, self.calls, "Repeated page")
        self.calls.append(n)
        payload = self.pages[n]
        if isinstance(payload, Exception):
            raise payload
        return payload, {}

    def invoke(self, func, **params):
        fields = dict(root=str(self.root), db=str(self.db), captured_at=WHEN,
                      pretty=False, dry_run=False, timeout=1)
        fields.update(params)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = func(argparse.Namespace(**fields))
        self.assertEqual(rc, 0)
        return json.loads(out.getvalue())

    def refresh(self, *sources):
        return self.invoke(cli.command_source_refresh, source=sources or (SOURCE,),
                           all=False, use_openclaw_profile="", profile_override=False,
                           force=False, output_dir=None, import_sources=True)

    def ingest(self, payload, stamp=WHEN):
        path = self.root / "fixture.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return self.invoke(cli.command_benchmark_import, file=str(path),
                           source_type=SOURCE, source_url=URL, captured_at=stamp)

    def test_route_and_source_aliases(self):
        adapter = cli.resolve_source_adapter(SOURCE)
        self.assertEqual(adapter.endpoint, URL)
        self.assertEqual(adapter.auth_header, "x-api-key")
        for alias in ("aa-language-models", "artificial-analysis"):
            self.assertIs(cli.resolve_source_adapter(alias), adapter)
            self.assertNotIn(alias, cli.BENCHMARK_SOURCE_TYPES)

    def test_single_page_and_same_day_alias_guard(self):
        self.pages = {1: page(1, 1, row("a"))}
        run = self.refresh("artificial-analysis", "aa-language-models")
        self.assertEqual(self.calls, [1])
        self.assertEqual(run["fetched"], [SOURCE])
        self.assertEqual(run["skipped"], [SOURCE])
        self.assertEqual(run["sources"][0]["import"]["matched_models"], ["local-a"])

    def test_unique_alias_unknown_and_empty_observation(self):
        empty = row("b")
        empty["evaluations"][INDEX] = None
        empty["performance_v3"] = None
        result = self.ingest(page(1, 1, row("a"), row("z"), empty))
        self.assertEqual(result["matched_models"], ["local-a"])
        self.assertEqual(result["unmatched"], [row("z")["slug"]])
        self.assertEqual(result["skipped_without_scores"], [row("b")["slug"]])
        self.assertEqual(self.calls, [])

    def test_fetch_collects_all_pages(self):
        result = self.invoke(cli.command_source_fetch, source="aa-language-models", output=None)
        saved = json.loads(Path(result["output"]).read_text(encoding="utf-8"))
        self.assertEqual((self.calls, result["rows_seen"], [x["id"] for x in saved["data"]]),
                         ([1, 2], 2, [row("a")["id"], row("b")["id"]]))

    def test_refresh_imports_both_pages(self):
        result = self.refresh("artificial-analysis")["sources"][0]
        self.assertEqual((self.calls, result["rows_seen"], result["import"]["matched_models"]),
                         ([1, 2], 2, ["local-a", "local-b"]))

    def test_later_page_error_cannot_create_a_daily_snapshot(self):
        self.pages[2] = ValueError("Synthetic page failure")
        try:
            result = self.refresh()
        except ValueError:
            result = {"fetched": []}
        with contextlib.closing(cli.connect(self.db)) as db:
            count = db.execute("SELECT count(*) FROM benchmark_scores").fetchone()[0]
        files = list((self.root / "sources").glob(f"{SOURCE}-*.json"))
        self.assertEqual((self.calls, result["fetched"], len(files), count), ([1, 2], [], 0, 0))

    def test_distinct_v3_means(self):
        actual = cli.benchmark_metric_values(SOURCE, row("a"))
        self.assertEqual(actual, {INDEX: 55.0, **MEANS})

    def test_fresh_null_does_not_revive_old_speed(self):
        old = row("a")
        old.pop("performance_v3")
        old["performance"][OLD] = 89.0
        self.ingest(page(1, 1, old), "2026-12-01T04:00:00Z")
        fresh = row("a")
        fresh["performance_v3"] = None
        fresh["evaluations"][INDEX] = 61.0
        self.ingest(page(1, 1, fresh))
        with contextlib.closing(cli.connect(self.db)) as db:
            scores = cli.latest_benchmark_scores(db, "local-a")
            model = db.execute("SELECT * FROM models WHERE id='local-a'").fetchone()
            components = cli.evidence_adjusted_component_scores(model, {}, None, scores, [])
        self.assertEqual(components["quality"]["value"], 61.0)
        self.assertEqual((components["speed"]["source"], components["speed"]["score"]),
                         ("seed_prior", 15.0))

    def test_ambiguous_alias_is_not_assigned_silently(self):
        self.add_model("c", "fiction-a")
        actual = self.ingest(page(1, 1, row("a")))
        self.assertEqual(actual["matched_models"], [])

    def scores(self, model="local-a"):
        with contextlib.closing(cli.connect(self.db)) as db:
            return cli.latest_benchmark_scores(db, model)

    def test_three_pages_short_final_and_original_arguments(self):
        final = page(3, 3, row("e"))
        final["pagination"]["page_size"] = 2
        self.pages = {1: page(1, 3, row("a"), row("b")),
                      2: page(2, 3, row("c"), row("d")), 3: final}
        result = self.refresh("aa-language-models")["sources"][0]
        saved = json.loads(Path(result["output"]).read_text())
        self.assertEqual(self.calls, [1, 2, 3])
        self.assertEqual(result["rows_seen"], 5)
        self.assertEqual(result["import"]["rows_seen"], 5)
        self.assertEqual(result["import"]["matched_models"], ["local-a", "local-b"])
        self.assertEqual([r["id"] for r in saved["data"]], [row(x)["id"] for x in "abcde"])
        self.assertIs(saved["pagination"]["has_more"], False)
        self.assertEqual(saved["pages_fetched"], 3)
        self.assertEqual(saved["intelligence_index_version"], 7.2)
        self.assertEqual(saved["tier"], "free")
        for request in cli.http_get_json.call_args_list:
            self.assertEqual(request.args[1:], ({}, 1))

    def test_traversal_rejects_inconsistent_or_invalid_pages(self):
        cases = [
            (1, "pagination", None), (1, "pagination.page", True),
            (1, "pagination.page", 2), (1, "pagination.page_size", 0),
            (1, "pagination.total_pages", 101), (1, "pagination.has_more", 1),
            (1, "pagination.has_more", False), (1, "data", []),
            (1, "data", [None]), (1, "data", [{"id": ""}]),
            (2, "pagination.page", 1), (2, "pagination.has_more", True),
            (2, "pagination.total_pages", 3), (2, "pagination.page_size", 2),
            (2, "tier", "another"), (2, "intelligence_index_version", 8.1),
            (2, "data", [row("a")]), (2, "data", []), (2, "data", [{}]),
        ]
        for n, field, bad in cases:
            with self.subTest(page=n, field=field, value=bad):
                self.calls.clear()
                self.pages = {1: page(1, 2, row("a")), 2: page(2, 2, row("b"))}
                target = self.pages[n]
                if "." in field:
                    target = target["pagination"]
                target[field.split(".")[-1]] = bad
                with self.assertRaises(ValueError):
                    self.refresh()
                self.assertEqual(self.calls, list(range(1, n + 1)))
                self.assertFalse(list((self.root / "sources").glob("*.json")))
                self.assertEqual(self.scores(), [])

    def test_fetch_preserves_previous_file_on_transport_failure(self):
        saved = self.root / "known.json"
        saved.write_text('{"synthetic": true}')
        self.pages[2] = ValueError("Synthetic transport error")
        with self.assertRaisesRegex(ValueError, "Synthetic transport error"):
            self.invoke(cli.command_source_fetch, source=SOURCE, output=str(saved))
        self.assertEqual(saved.read_text(), '{"synthetic": true}')
        self.assertEqual(self.calls, [1, 2])

    def test_direct_import_rejects_partial_files(self):
        for payload in (page(1, 2, row("a")), page(2, 2, row("b")),
                        {**page(2, 2, row("b")), "pages_fetched": 2}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.ingest(payload)
        self.assertEqual(self.scores(), [])
        self.assertEqual(self.scores("local-b"), [])

    def test_all_matches_must_agree(self):
        conflict = row("a")
        conflict["name"] = "Test b"
        self.assertEqual(self.ingest(page(1, 1, conflict))["matched_models"], [])
        conflict["name"] = "Test a"
        self.assertEqual(self.ingest(page(1, 1, conflict))["matched_models"], ["local-a"])
        self.add_model("c", "fiction-a")
        self.assertEqual(self.ingest(page(1, 1, conflict))["matched_models"], [])

    def test_two_source_ids_cannot_share_one_local_target(self):
        alternate = row("a")
        alternate["id"] = "synthetic-other-id"
        alternate["performance_v3"][RATE] = 78.0
        for records in ((alternate, row("a")), (row("a"), alternate)):
            with self.subTest(first=records[0]["id"]):
                result = self.ingest(page(1, 1, *records))
                self.assertEqual(result["matched_models"], [])
                self.assertEqual(result["unmatched"], [alternate["slug"]])
                self.assertEqual(self.scores(), [])

    def test_offset_and_late_backfill_cannot_revive_speed(self):
        fresh = row("a")
        fresh["performance_v3"] = None
        self.ingest(page(1, 1, fresh), "2026-12-17T20:00:00Z")
        self.ingest(page(1, 1, row("a")), "2026-12-18T01:00:00+09:00")
        self.assertIsNone(cli.evidence_speed_signal(self.scores()))
        self.assertEqual(self.scores()[0]["extracted_at"], "2026-12-17T20:00:00Z")

    def test_paginated_import_cannot_trust_bad_ids_or_boolean_counts(self):
        bad = page(1, 1, row("a"))
        bad["pagination"]["total_pages"] = True
        for data in (bad, page(1, 1, row("a"), row("a")), page(1, 1, None)):
            with self.assertRaises(ValueError):
                self.ingest(data)
        self.assertEqual(self.scores(), [])

    def test_fully_empty_observation_masks_old_scores(self):
        self.ingest(page(1, 1, row("a")), EARLIER)
        fresh = row("a")
        fresh["performance_v3"] = None
        fresh["evaluations"][INDEX] = None
        current = self.ingest(page(1, 1, fresh))
        self.assertEqual(current["imported_scores"], 0)
        self.assertEqual(current["skipped_without_scores"], [fresh["slug"]])
        self.assertEqual(self.scores(), [])
        self.ingest(page(1, 1, row("a")), EARLIER)
        self.assertEqual(self.scores(), [])
        with contextlib.closing(cli.connect(self.db)) as db:
            history = db.execute("SELECT COUNT(*) FROM benchmark_scores WHERE score IS NOT NULL").fetchone()[0]
        self.assertEqual(history, 4)  # The identical backfill is idempotent.

    def test_invalid_means_are_not_zeroes_or_medians(self):
        for bad in (None, {}, [], "31", False, True, -1, float("nan"), float("inf"), 10**400):
            with self.subTest(value=bad):
                current = row("a")
                current["performance_v3"] = dict.fromkeys(MEANS, bad)
                current["performance"][OLD] = 99
                self.assertEqual(cli.benchmark_metric_values(SOURCE, current), {INDEX: 55.0})

    def test_valid_then_partial_v3_keeps_only_current_measurement(self):
        self.ingest(page(1, 1, row("a")))
        self.assertEqual(cli.evidence_speed_signal(self.scores())["metric"], RATE)
        partial = row("a")
        partial["performance_v3"] = {FIRST: 0.75, RATE: None}
        current = self.ingest(page(1, 1, partial))
        self.assertEqual(current["imported_scores"], 2)
        self.assertEqual({r["metric"] for r in self.scores()}, {FIRST, INDEX})
        signal = cli.evidence_speed_signal(self.scores())
        self.assertEqual((signal["metric"], signal["value"]), (FIRST, 0.75))

    def test_legacy_without_pagination_and_missing_v3_today(self):
        legacy = row("a")
        legacy.pop("performance_v3")
        legacy["performance"][OLD] = 49.0
        self.ingest({"data": [legacy]}, "2026-06-22T04:00:00Z")
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 49.0)
        self.ingest(page(1, 1, legacy))
        self.assertIsNone(cli.evidence_speed_signal(self.scores()))

    def test_dry_run_has_no_effect(self):
        self.ingest(page(1, 1, row("a")), EARLIER)
        before = self.scores()
        src = self.root / "dry.json"
        current = row("a")
        current["performance_v3"] = {}
        src.write_text(json.dumps(page(1, 1, current)))
        self.invoke(cli.command_benchmark_import, source_type=SOURCE, file=str(src),
                    source_url=URL, dry_run=True)
        self.assertEqual(self.scores(), before)

    def test_non_aa_fetch_remains_one_call(self):
        payload = {"data": [{"id": "synthetic"}], "pagination": {"has_more": True}}
        adapter = cli.resolve_source_adapter("openrouter-models")
        with patch.object(cli, "http_get_json", return_value=(payload, {"test": "ok"})) as http:
            result = self.invoke(cli.command_source_fetch, source=adapter.id, output=None)
            http.assert_called_once_with(adapter.endpoint, {}, 1)
        self.assertEqual(json.loads(Path(result["output"]).read_text()), payload)
        self.assertEqual(result["response_headers"], {"test": "ok"})

    def test_other_source_aliases_and_scores_are_independent(self):
        self.add_model("c", "fiction-a")
        with contextlib.closing(cli.connect(self.db)) as db:
            self.assertEqual(cli.build_model_alias_map(db)["fiction-a"], "local-a")
        foreign = self.root / "other.json"
        foreign.write_text(json.dumps({"data": [{"slug": "local-a", "elo": 1111}]}))
        self.invoke(cli.command_benchmark_import, source_type="image-editing-benchmark",
                    file=str(foreign), source_url="https://synthetic.invalid/", captured_at=EARLIER)
        aa = row("a")
        aa["slug"] = "local-a"
        self.ingest(page(1, 1, aa))
        self.assertEqual({r["metric"] for r in self.scores()}, {"elo", INDEX, *MEANS})
        other = [{"benchmark": "synthetic-other", "metric": RATE, "score": 50.0}]
        self.assertIsNone(cli.evidence_speed_signal(other))



    def test_recover_complete_file_without_network_after_failed_commit(self):
        with cli.connect(self.db) as conn:
            conn.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON benchmark_scores
                            WHEN NEW.model_id='local-b' BEGIN SELECT RAISE(ABORT, 'interrupt'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "interrupt"):
            self.refresh()
        self.assertEqual(self.scores(), [])
        with cli.connect(self.db) as conn:
            self.assertEqual(conn.execute("select count(*) from aa_imports").fetchone()[0], 0)
            conn.execute("DROP TRIGGER interrupt")
        with patch.object(cli, "http_get_json", side_effect=AssertionError("must reuse offline snapshot")):
            recovered = self.refresh()
            repeat = self.refresh()
        self.assertEqual(recovered["recovered"], [SOURCE])
        self.assertEqual(recovered["sources"][0]["import"]["imported_scores"], 8)
        self.assertEqual(repeat["skipped"], [SOURCE])
        self.assertEqual(repeat["sources"][0]["import"]["imported_scores"], 0)
        self.assertEqual(len(self.scores()), 4)

    def test_torn_or_partial_daily_file_cannot_block_retry(self):
        folder = self.root / "custom"
        folder.mkdir()
        name = folder / f"{SOURCE}-20261217T040000Z.json"
        partial = json.dumps(page(1, 2, row("a")))
        name.write_text(partial)
        for i, content in enumerate(("", "{", '{"data":[]}', '{"data":[{}]}')):
            (folder / f"{SOURCE}-20261217T04000{i + 1}Z.json").write_text(content)
        opts = dict(source=[SOURCE], all=False, use_openclaw_profile="", profile_override=False,
                    force=False, output_dir=str(folder), import_sources=True)
        run = self.invoke(cli.command_source_refresh, **opts)
        self.assertEqual(run["fetched"], [SOURCE])
        self.assertEqual(name.read_text(), partial)
        self.assertNotEqual(run["sources"][0]["output"], str(name))
        repeat = self.invoke(cli.command_source_refresh, **opts)
        self.assertEqual(repeat["skipped"], [SOURCE])
        self.assertEqual(self.calls, [1, 2])
        self.assertEqual(repeat["sources"][0]["output"], run["sources"][0]["output"])

    def test_file_publication_and_forced_replay_do_not_clobber_history(self):
        first = Path(self.refresh()["sources"][0]["output"])
        original = first.read_bytes()
        opts = dict(source=[SOURCE], all=False, use_openclaw_profile="", profile_override=False,
                    force=True, output_dir=None, import_sources=True)
        self.calls.clear()
        with patch("model_carte.snapshots.os.fsync", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.invoke(cli.command_source_refresh, **opts)
        self.assertEqual(list(first.parent.iterdir()), [first])
        self.calls.clear()
        self.pages[1]["data"][0]["performance_v3"][RATE] = 88
        second = self.invoke(cli.command_source_refresh, **opts)["sources"][0]
        self.assertNotEqual(second["output"], str(first))
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(self.refresh()["sources"][0]["output"], second["output"])
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 88)
        replay = self.invoke(cli.command_benchmark_import, file=str(first), source_type=SOURCE, source_url=URL)
        self.assertTrue(replay["already_imported"])
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 88)
        self.native("source-prune", "--source", SOURCE, "--keep-per-source", "1", "--apply")
        self.assertFalse(first.exists())
        self.calls.clear()
        self.pages[1]["data"][0]["performance_v3"][RATE] = 81
        third = self.invoke(cli.command_source_refresh, **opts)["sources"][0]
        self.assertEqual(third["output"], str(first))
        self.assertEqual(self.refresh()["sources"][0]["output"], third["output"])
        self.native("source-prune", "--source", SOURCE, "--keep-per-source", "1", "--apply")
        self.assertTrue(first.exists())
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 81)

    def test_retention_preserves_latest_complete_snapshot(self):
        good = Path(self.refresh()["sources"][0]["output"])
        torn = good.with_name(f"{SOURCE}-20261217T040001Z.json")
        torn.write_text("{")
        self.native("source-prune", "--source", SOURCE, "--keep-per-source", "1", "--apply")
        self.assertTrue(good.is_file())
        self.assertFalse(torn.exists())
        self.assertTrue(self.refresh()["sources"][0]["import"]["already_imported"])

    def test_same_instant_aba_and_delayed_uncommitted_replay(self):
        a = page(1, 1, row("a"))
        b = page(1, 1, row("a"))
        b["data"][0]["performance_v3"][RATE] = 77
        self.ingest(dict(a, snapshot_sequence=1))
        self.ingest(dict(b, snapshot_sequence=3))
        self.assertTrue(self.ingest(dict(a, snapshot_sequence=2))["superseded"])
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 77)
        self.ingest(dict(a, snapshot_sequence=4))
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 32.5)
        self.assertTrue(self.ingest(dict(a, snapshot_sequence=5))["already_imported"])

    def test_public_catalog_fallback_is_scoped_and_anonymous(self):
        adapter = cli.resolve_source_adapter("openrouter-models")
        headers = {"Authorization": "synthetic", "Accept": "application/json"}
        for status in (401, 403, 404, 429, 500):
            error = ValueError("synthetic response")
            error.__cause__ = urllib.error.HTTPError(adapter.endpoint, status, "fixture", None, None)
            fixture = {"data": [{"id": "synthetic"}], "total_count": 1, "links": {"next": None}}
            with patch.object(cli, "http_get_json", side_effect=[error, (fixture, {})]) as get:
                if status != 404:
                    with self.assertRaises(ValueError):
                        cli._fetch_to_path(adapter, headers, 10, self.root / "models.json", WHEN)
                    self.assertEqual(get.call_count, 1)
                    continue
                result = cli._fetch_to_path(adapter, headers, 10, self.root / "models.json", WHEN)
                self.assertEqual(result["catalog_scope"], "public_after_authenticated_404")
                self.assertEqual(get.call_args.args[1], {"Accept": "application/json"})

    def test_distinct_days_and_utc_fractional_order(self):
        stamp = "2026-12-18T01:00:00.123456+09:00"
        run = self.invoke(cli.command_source_fetch, source=SOURCE, output=None, captured_at=stamp)
        self.assertTrue(run["output"].endswith("20261217T160000.123456Z.json"))
        self.assertEqual(self.refresh()["recovered"], [SOURCE])
        newer = row("a")
        newer["performance_v3"][RATE] = 22
        self.ingest(page(1, 1, newer), "2026-12-17T16:00:00.123457Z")
        self.assertEqual(cli.evidence_speed_signal(self.scores())["value"], 22)
        self.calls.clear()
        self.invoke(cli.command_source_refresh, source=[SOURCE], all=False, use_openclaw_profile="",
                    force=False, output_dir=None, import_sources=True, captured_at="2026-12-18T05:00:00Z")
        self.assertEqual(self.calls, [1, 2])

    def native(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--db", str(self.db), "--root", str(self.root), *args])
        self.assertEqual(code, expected, err.getvalue())
        return json.loads(out.getvalue()) if code == 0 else None

    def rank(self, *extra, expected=0):
        spec = self.root / "paired.json"
        spec.write_text(json.dumps({
            "id": "paired", "task_type": "test", "name": "Paired models",
            "weights": {"quality": 0.4, "cost": 0.2, "speed": 0.2, "capability": 0.2},
        }))
        return self.native("recommend", "--task", str(spec), *extra, expected=expected)

    def test_native_weight_zero_stable_ties_and_recorded_provenance(self):
        with cli.connect(self.db) as conn:
            conn.execute("UPDATE models SET speed_prior=95 WHERE id='local-b'")
        first = self.rank("--no-record")["recommendations"]
        self.assertEqual(first[0]["model_id"], "local-b")
        excluded = self.rank("--weight", "speed=0", "--run-id", "excluded")
        self.assertEqual(excluded["score_policy"]["normalized_weights"]["speed"], 0)
        self.assertAlmostEqual(sum(excluded["score_policy"]["normalized_weights"].values()), 1)
        with cli.connect(self.db) as conn:
            conn.execute("UPDATE models SET speed_prior=110-speed_prior")
        self.assertEqual(self.rank("--run-id", "weighted")["recommendations"][0]["model_id"], "local-a")
        swapped = self.rank("--weight", "speed=0", "--no-record")
        for result in [excluded, swapped]:
            self.assertEqual([(r["model_id"], r["score"]) for r in result["recommendations"]],
                             [("local-a", 62.5), ("local-b", 62.5)])
            for r in result["recommendations"]:
                c = r["rationale"]["score_components"]
                self.assertEqual((c["speed_contribution"], c["speed_used_in_score"]), (0, False))
                self.assertEqual(r["rationale"]["evidence_adjusted_scores"]["speed"]["measurement"], "unknown")
        report = Path(self.native("report", "--run-id", "excluded")["report"]).read_text()
        self.assertIn("excluded from fit", report)
        self.assertIn("seed_prior", report)
        self.assertEqual(self.native("report", "paired")["run_id"], "weighted")

    def test_native_measured_speed_and_zero_weight_evidence_flags(self):
        measured = row("a")
        measured["evaluations"] = {}
        self.ingest(page(1, 1, measured))
        result = self.rank("--weight", "speed=0")
        self.assertFalse(result["benchmarks"]["used_as_fit_score_input"])
        winner = result["recommendations"][0]
        self.assertEqual(winner["rationale"]["score_components"]["speed_contribution"], 0)
        report = Path(self.native("report")["report"]).read_text()
        for detail in ("v3 mean", "excluded from fit", WHEN, RATE):
            self.assertIn(detail, report)
        active = self.rank("--no-record")
        self.assertTrue(active["benchmarks"]["used_as_fit_score_input"])
        self.assertEqual(active["recommendations"][0]["rationale"]["score_components"]["speed_contribution"], 6.5)
        legacy = row("b")
        del legacy["performance_v3"]
        legacy["performance"][OLD] = 99
        self.ingest(page(1, 1, legacy), "2026-12-09T00:00:00Z")
        self.assertEqual(self.rank()["recommendations"][0]["model_id"], "local-b")
        self.assertIn("legacy median", Path(self.native("report")["report"]).read_text())

    def test_recorded_context_survives_interruption_on_either_side_of_commit(self):
        self.rank("--run-id", "original")
        with cli.connect(self.db) as conn:
            conn.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON recommendations WHEN NEW.rank=2
                            BEGIN SELECT RAISE(ABORT, 'interrupt'); END""")
        self.rank("--run-id", "partial", expected=2)
        self.assertEqual(self.native("report")["run_id"], "original")
        with cli.connect(self.db) as conn:
            self.assertIsNone(conn.execute("select * from runs where id='partial'").fetchone())
            conn.execute("DROP TRIGGER interrupt")
        with patch.object(cli, "publish_json", side_effect=OSError("interrupted")):
            committed = self.rank("--weight", "speed=0", "--run-id", "committed")
        self.assertIn("artifact_warning", committed)
        saved = self.native("report")
        self.assertEqual(saved["run_id"], "committed")
        self.assertIn("excluded from fit", Path(saved["report"]).read_text())
        self.assertNotIn("excluded from fit", Path(self.native("report", "original")["report"]).read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
