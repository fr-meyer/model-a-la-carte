"""Offline aggregate evaluation validation, score eligibility and replay checks."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

if __package__:
    from . import advisory, curated
else:
    import advisory
    import curated


SCHEMA = "model-carte.openclaw-eval-results.v1"
DEFAULT_SOURCE = "sanitized-openclaw-eval"
FLAGS = {"advisory_only", "sanitized", "no_provider_calls"}
PRIVATE = {
    "api_key", "completion", "credential", "cookie", "input", "message", "messages",
    "output", "password", "prompt", "raw_completion", "raw_input", "raw_output",
    "raw_prompt", "secret", "token", "transcript",
}
POSITIVE = {
    "allowed_good_action_rate",
    "answer_grounding",
    "blocked_bad_action_rate",
    "calibration",
    "citation_hit_rate",
    "citation_precision",
    "cleanup_quality",
    "diff_validity",
    "evidence_grounding",
    "faithfulness",
    "field_f1",
    "finding_precision",
    "label_accuracy",
    "landmark_fidelity",
    "layout_issue_recall",
    "meaning_preservation",
    "merge_safety",
    "rationale_quality",
    "recall_at_k",
    "rubric_agreement",
    "schema_validity",
    "source_byte_match",
    "taxonomy_fit",
    "terminology_accuracy",
    "tests_passed",
    "text_readability",
    "tone_fit",
    "tool_error_recovery",
    "tool_plan_validity",
    "useful_hits_per_cost",
}
NEGATIVE = {
    "false_positive_rate",
    "hallucination_rate",
    "hallucination_risk",
    "omission_rate",
    "retry_rate",
}


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("captured_at must be an ISO timestamp with a timezone")
    return curated.capture_time(value)


def source_label(value):
    if not (advisory.label(value) and "/" not in value):
        raise ValueError("eval source type must be a public label")
    return value


def classify_source(label, url):
    # Earlier versions used a generic label even for the repository fixtures.
    if label == DEFAULT_SOURCE and Path(url).parts[:2] == ("tests", "fixtures"):
        return "sanitized_fixture"
    return label


def public_label(value):
    # Legacy registries may contain unvalidated source labels, including paths.
    try:
        return source_label(value)
    except ValueError:
        return "unknown"


def public_source(value):
    if not isinstance(value, str) or not value:
        raise ValueError("eval-import requires --source-url or source.url in the payload")
    if "://" in value:
        curated.validate_url(value)
    elif (not re.fullmatch(r"[A-Za-z0-9._/-]+", value) or value.startswith("/")
          or ".." in value.split("/") or not Path(value).name):
        raise ValueError("use a public source URL or a repo-relative report path")
    return value


def check_fields(row, required, optional):
    if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - optional:
        raise ValueError("missing or unexpected eval fields, use sanitized aggregates only")
    for key in {"case_count", "pass_count"} & row.keys():
        if row[key] is None:
            raise ValueError("eval counts must be integers when supplied")
    for key in row.keys() - {"metrics", "profiles", "source", "results", "case_count", "pass_count"} - FLAGS:
        value = row[key]
        if not isinstance(value, str) or (key != "notes" and not value.strip()):
            raise ValueError(f"invalid eval {key}")


def check_counts(cases, passes):
    if any(type(n) is not int or not 0 <= n <= 2**63 - 1 for n in (cases, passes) if n is not None):
        raise ValueError("eval counts must be non-negative integers")
    if cases is not None and passes is not None and passes > cases:
        raise ValueError("eval pass_count cannot exceed case_count")


def quality_value(metric, score, unit):
    """Validate all metrics. Return a 0–100 quality score only for calibrated names."""
    if (not isinstance(metric, str) or not metric.strip() or metric.lower() in PRIVATE
            or metric.lower().endswith("_api_key") or not isinstance(unit, str) or not unit.strip()):
        raise ValueError("invalid eval metric or unit")
    if type(score) not in (float, int) or not -sys.float_info.max <= score <= sys.float_info.max:
        raise ValueError("eval metrics must be finite numbers")
    if metric not in POSITIVE and metric not in NEGATIVE:
        return None
    unit = unit.strip().lower()
    if unit in {"unit", "fraction", "ratio"} or (unit == "unit_or_percent" and score <= 1):
        value = score * 100
    elif unit in {"percent", "%", "percentage", "unit_or_percent"}:
        value = score
    else:
        raise ValueError("quality metrics require a fraction or percent unit")
    if not 0 <= value <= 100:
        raise ValueError("eval quality metric out of range for its unit")
    return 100.0 - value if metric in NEGATIVE else float(value)


def validate_metric(row):
    check_counts(row.get("case_count"), row.get("pass_count"))
    return quality_value(row["metric"], row["score"], row.get("unit", "unit_or_percent"))


def read(args):
    payload = json.loads(Path(args.file).read_text(encoding="utf-8"), object_pairs_hook=advisory.unique_fields)
    check_fields(payload, FLAGS | {"schema_version", "profiles"}, {"source", "captured_at", "notes"})
    if payload["schema_version"] != SCHEMA or any(payload[key] is not True for key in FLAGS):
        raise ValueError(f"eval result payload requires {SCHEMA} and true sanitized, advisory_only, no_provider_calls")
    source = payload.get("source", {})
    check_fields(source, set(), {"type", "url", "notes"})
    source_type = source_label(source.get("type", args.source_type or DEFAULT_SOURCE))
    if args.source_type is not None and args.source_type != source_type:
        raise ValueError("eval source type conflicts with the declared source")
    source_url = public_source(source.get("url", args.source_url))
    if args.source_url is not None:
        source_url = public_source(args.source_url)
    source_type = classify_source(source_type, source_url)
    captured_at = timestamp(payload["captured_at"]) if "captured_at" in payload else None
    if args.captured_at is not None:
        captured_at = timestamp(args.captured_at)
    profiles = payload["profiles"]
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("eval profiles must be a non-empty list")
    rows = []
    for profile in profiles:
        check_fields(profile, {"profile_id", "eval_id", "results"}, {"case_count", "captured_at", "notes"})
        stamp = timestamp(profile["captured_at"]) if "captured_at" in profile else captured_at
        check_counts(profile.get("case_count"), None)
        if not isinstance(profile["results"], list) or not profile["results"]:
            raise ValueError("eval results must be a non-empty list")
        for result in profile["results"]:
            check_fields(result, {"model_id", "metrics"}, {"model", "source_model_id", "unit", "case_count", "pass_count", "notes"})
            cases = result.get("case_count", profile.get("case_count"))
            passes = result.get("pass_count")
            check_counts(cases, passes)
            metrics = result["metrics"]
            if not isinstance(metrics, dict) or not metrics:
                raise ValueError("eval metrics must be a non-empty object")
            unit = result.get("unit", "unit_or_percent")
            for name, value in metrics.items():
                quality_value(name, value, unit)
            rows.append({
                **result,
                "profile_id": profile["profile_id"].strip(),
                "eval_id": profile["eval_id"].strip(),
                "profile_case_count": profile.get("case_count"),
                "case_count": cases,
                "pass_count": passes,
                "unit": unit,
                "extracted_at": stamp,
                "notes": result.get("notes", profile.get("notes", payload.get("notes"))),
            })
    return rows, source_type, source_url, captured_at


def fill_capture_times(conn, rows, source_type, source_url, now):
    """Undated replays reuse each named run's original instant."""
    stamps = {}
    for row in rows:
        if row["extracted_at"] is not None:
            continue
        key = (row["profile_id"], row["eval_id"])
        if key not in stamps:
            result = conn.execute(
                """SELECT DISTINCT captured_at FROM eval_result_sets
                   WHERE profile_id = ? AND eval_id = ? AND source_type = ? AND source_url = ?""",
                (*key, source_type, source_url),
            )
            previous = {timestamp(record[0]) for record in result}
            if len(previous) > 1:
                raise ValueError("ambiguous eval capture times, supply --captured-at or per-profile captured_at")
            stamps[key] = next(iter(previous), timestamp(now))
        row["extracted_at"] = stamps[key]
    return max(row["extracted_at"] for row in rows)


def history(conn, model_id, profile_id):
    rows = conn.execute(
        """
        SELECT s.*, r.eval_id, r.source_type, r.source_url, r.captured_at
        FROM eval_result_scores AS s
        JOIN eval_result_sets AS r ON r.id = s.result_set_id
        WHERE s.model_id = ? AND s.profile_id = ?
        """,
        (model_id, profile_id),
    )
    for row in rows:
        try:
            # Earlier registries store offsets and variable fractional precision.
            stamp = timestamp(row["extracted_at"])
        except ValueError:
            continue
        label = classify_source(row["source_type"], row["source_url"])
        yield {**row, "extracted_at": stamp, "source_type": label}


def signature(item, score, source_type, source_url):
    return item["eval_id"], score, item["unit"], item["case_count"], item["pass_count"], source_type, source_url


def new_metrics(item, seen, source_type, source_url):
    """Compare replay and in-batch conflicts per model, profile, metric and instant."""
    fresh = {}
    for metric, score in item["metrics"].items():
        key = (metric, item["extracted_at"])
        value = signature(item, score, source_type, source_url)
        if key in seen:
            if seen[key] != {value}:
                raise ValueError("conflicting eval evidence for the same model, profile, metric and capture time")
        else:
            seen[key] = {value}
            fresh[metric] = score
    return fresh


def replay_index(conn, model_id, profile_id):
    seen = {}
    for row in history(conn, model_id, profile_id):
        key = (row["metric"], row["extracted_at"])
        seen.setdefault(key, set()).add(signature(row, row["score"], row["source_type"], row["source_url"]))
    return seen
