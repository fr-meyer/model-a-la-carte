"""Offline, version-separated benchmark evidence. Curated scores never alter fit."""
from __future__ import annotations

import datetime as dt
import json
import re
from urllib.parse import urlsplit


FAMILIES = {
    "bridgebench": ("BridgeBench", "success_rate"),
    "swe-bench": ("SWE-bench", "pass_rate"),
    "swe-bench-verified": ("SWE-bench Verified", "pass_rate"),
    "swe-bench-pro": ("SWE-bench Pro", "pass_rate"),
    "terminal-bench": ("Terminal-Bench", "success_rate"),
    "bfcl": ("BFCL", "function_call_accuracy"),
    "tau-bench": ("tau-bench", "task_success"),
    "ocrbench": ("OCRBench", "ocr_accuracy"),
    "docvqa": ("DocVQA", "answer_accuracy"),
    "mmmu-visual-reasoning": ("MMMU", "accuracy"),
    "mmbench": ("MMBench", "accuracy"),
}
CODING = ("bridgebench", "swe-bench", "swe-bench-verified", "swe-bench-pro", "terminal-bench")
TOOLS = ("bridgebench", "bfcl", "tau-bench")
BY_TASK = {
    "coding": CODING, "repo_review": CODING, "tool_use": TOOLS, "subagent": TOOLS,
    "document_extraction": ("ocrbench", "docvqa"),
    "visual_review": ("ocrbench", "mmmu-visual-reasoning", "mmbench"),
}
PRO_WARNING = "Benchmark audit warning about task validity. Do not rely on SWE-bench Pro alone."
STALE_DAYS = 90


def add_selectors(profiles):
    for profile in profiles.values():
        selectors = profile["benchmark_selectors"]
        existing = {s["id"]: s for s in selectors}
        for family in BY_TASK.get(profile["task_type"], ()):
            name, metric = FAMILIES[family]
            if family not in existing:
                existing[family] = {"id": family, "benchmark": name, "metrics": [metric],
                                    "use": PRO_WARNING if family == "swe-bench-pro" else "Version-specific advisory evidence"}
                selectors.append(existing[family])
            existing[family].update(version_required=True, source_date_required=True, advisory_only=True)


def capture_time(value):
    # Normalize fractional seconds before parsing for Python 3.10.
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.([0-9]{1,6}))?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
    match = re.fullmatch(pattern, value)
    if not match:
        raise ValueError("captured_at requires an ISO timestamp with a timezone")
    stamp = value[:19] + "." + (match[1] or "").ljust(6, "0") + match[2].replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(stamp).astimezone(dt.timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid capture timestamp") from exc


def validate_url(url):
    try:
        parsed = urlsplit(url)
        parsed.port  # Validate port syntax and range.
    except ValueError:
        raise ValueError("invalid public source URL") from None
    if (parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username is not None
            or parsed.netloc.endswith(":") or re.search(r'[\s\x00-\x1f\x7f<>"\\?#|]', url)
            or re.search(r"%(?![0-9a-fA-F]{2})", url)):
        raise ValueError("provide a public HTTP(S) source URL without credentials, query or fragment")
    if parsed.netloc.startswith("["):
        if not re.fullmatch(r"\[[^]]+\](?::[0-9]+)?", parsed.netloc):
            raise ValueError("invalid source URL host")
    elif not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
        for label in parsed.hostname.encode("idna").decode("ascii").split(".")
    ):
        raise ValueError("invalid source URL host")


def dated(metadata):
    age = (dt.datetime.now(dt.timezone.utc).date() - dt.date.fromisoformat(metadata["source_date"])).days
    return {**metadata, "age_days": age, "stale": age > STALE_DAYS}


def import_scores(conn, args, payload, captured_at, model_aliases):
    family = args.source_type
    name, metric = FAMILIES[family]
    validate_url(args.source_url)
    stamp = capture_time(captured_at)
    if not isinstance(payload, dict) or set(payload) - {"benchmark_version", "source_date", "health", "data"}:
        raise ValueError("expected a curated snapshot object with supported fields only")
    version = payload.get("benchmark_version")
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", version):
        raise ValueError("a benchmark_version label is required")
    source_date = payload.get("source_date")
    if not isinstance(source_date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", source_date):
        raise ValueError("source_date must use YYYY-MM-DD")
    if dt.date.fromisoformat(source_date) > min(dt.datetime.now(dt.timezone.utc).date(), dt.date.fromisoformat(stamp[:10])):
        raise ValueError("source_date cannot be in the future or after capture")
    health = payload.get("health", "unreviewed")
    if health not in ("unreviewed", "reviewed", "contamination", "disputed"):
        raise ValueError("unsupported benchmark health")
    metadata = {"selector_id": family, "benchmark_family": name, "benchmark_version": version,
                "source_date": source_date, "advisory_only": True, "health": health}
    if family == "swe-bench-pro":
        metadata["audit_warning"] = PRO_WARNING
    rows = payload.get("data")
    if not isinstance(rows, list) or not rows:
        raise ValueError("curated benchmark data must be a nonempty list")

    aliases = {}
    for model_id, keys in model_aliases:
        for key in keys:
            if aliases.setdefault(key, model_id) != model_id:
                aliases[key] = None
    matched, unmatched = {}, set()
    for row in rows:
        if not isinstance(row, dict) or set(row) not in ({"model_id", metric}, {"model_id", "score"}):
            raise ValueError(f"expected only model_id and {metric} or score")
        source_id = row["model_id"]
        if not isinstance(source_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 /.:_+-]{0,127}", source_id):
            raise ValueError("model_id must be a public identifier")
        score = row.get(metric, row.get("score"))
        if type(score) not in (int, float) or not 0 <= score <= 1:
            raise ValueError("scores must be finite numbers between 0 and 1")
        model_id = aliases.get(source_id.lower().strip())
        if not model_id:
            unmatched.add(source_id)
            continue
        if model_id in matched:
            raise ValueError("duplicate or conflicting scores for one model")
        matched[model_id] = {"model_id": model_id, "source_model_id": source_id, "benchmark": f"curated:{family}:{version}",
                             "metric": metric, "score": score, **dated(metadata)}
    if not args.dry_run:
        conn.executemany(
            "INSERT INTO benchmark_scores (model_id, benchmark, metric, score, url, extracted_at, notes) VALUES (?,?,?,?,?,?,?)",
            [(r["model_id"], r["benchmark"], metric, r["score"], args.source_url, stamp,
              json.dumps(dict(metadata, source_model_id=r["source_model_id"]))) for r in matched.values()],
        )
    return {"source_type": family, "source_url": args.source_url, "captured_at": stamp, "dry_run": args.dry_run,
            "rows_seen": len(rows), "imported_scores": len(matched), "matched_models": sorted(matched),
            "unmatched": sorted(unmatched), "skipped_without_scores": [], "scores": list(matched.values()), **dated(metadata)}


def is_curated(row):
    return str(row.get("benchmark", "")).startswith("curated:")


def for_task(scores, spec):
    selectors = {s["id"]: s for s in spec.get("benchmark_selectors") or [] if isinstance(s, dict) and isinstance(s.get("id"), str)}
    result = []
    for row in scores:
        if not is_curated(row):
            result.append(row)
            continue
        metadata = json.loads(row["notes"])
        selector = selectors.get(metadata["selector_id"])
        if selector and row["metric"] in (selector.get("metrics") or []):
            result.append({**row, **dated(metadata)})
    return result


def summary(row):
    status = ("stale, " if row["stale"] else "") + row["health"]
    warning = " " + row["audit_warning"] if "audit_warning" in row else ""
    return (f"{row['benchmark_family']} {row['benchmark_version']} {row['metric']} {row['score']:.3g} "
            f"({row['source_date']}, {status}, advisory only){warning}")
