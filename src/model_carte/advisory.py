"""Import sanitized route aggregates and compare routes without consulting live services."""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

SCHEMA = "model-carte.route-observations.v1"
ROLES = {
    "main": "openclaw-main-agent-v1",
    "cheap-subagent": "openclaw-cheap-subagent-v1",
    "coding": "coding-v1",
    "reviewer": "openclaw-repo-review-v1",
    "long-context": "long-context-research-v1",
}
PRIVACY = ("unknown", "public", "private", "restricted")
FLAGS = {"advisory_only", "no_provider_calls", "sanitized"}
REQUIRED = {"model_id", "route", "provider", "ready", "privacy"}
COUNTERS = {"tasks", "successes", "retries", "fallbacks", "input_tokens", "output_tokens"}
METRICS = COUNTERS | {"spend_usd", "correction_usd", "latency_ms"}
DOMAINS = {"failure_domain", "budget_domain"}
CONTEXT = {"role", "configured_order", "activity", "execution"}
TABLE = """CREATE TABLE IF NOT EXISTS route_observations (
    captured_at TEXT NOT NULL, role TEXT NOT NULL, route TEXT NOT NULL,
    model_id TEXT NOT NULL REFERENCES models(id), data_json TEXT NOT NULL,
    PRIMARY KEY (route, role, captured_at)
)"""


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value
    ):
        raise ValueError("expected an ISO timestamp with a UTC offset")
    try:
        value = re.sub(r"\.([0-9]{1,6})(?=Z|[+-])", lambda m: "." + m[1].ljust(6, "0"), value)
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    except (OverflowError, ValueError):
        raise ValueError("invalid timestamp") from None


def label(value):
    return (isinstance(value, str) and len(value) <= 128
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.:-]*)*", value)
            and not re.search(r"(?i)(?:^|/)(?:sk-|gh[pousr]_|github_pat_|AKIA|AIza)", value))


def check_context(row, stamp):
    """Session counters and process completions never qualify as task results."""
    if "configured_order" in row and (
        type(row["configured_order"]) is not int or not 1 <= row["configured_order"] <= 1000
    ):
        raise ValueError("expected a positive configured position")
    for key, count, fields in (
        ("activity", "sessions", {"input_tokens", "output_tokens", "estimated_usd", "runtime_ms", "last_run_aborts"}),
        ("execution", "runs", {"completed", "mean_runtime_ms"}),
    ):
        if key not in row:
            continue
        value = row[key]
        required = {"window_start", count}
        if key == "execution":
            required.add("completed")
        if (not isinstance(value, dict) or not required <= value.keys()
                or value.keys() - required - fields or "role" not in row):
            raise ValueError("expected role-specific aggregate observations")
        if timestamp(value["window_start"]) >= timestamp(stamp):
            raise ValueError("observation window must start before capture")
        for field in value.keys() - {"window_start"}:
            types = (int, float) if field in {"estimated_usd", "mean_runtime_ms"} else (int,)
            if type(value[field]) not in types or not 0 <= value[field] <= 10**15:
                raise ValueError("invalid aggregate measurement")
        if (value[count] < 1 or value.get("completed", 0) > value[count]
                or value.get("last_run_aborts", 0) > value[count]):
            raise ValueError("inconsistent aggregate counts")


def validate(row, registered, stamp):
    if (not isinstance(row, dict) or not REQUIRED <= row.keys()
            or row.keys() - REQUIRED - METRICS - DOMAINS - CONTEXT):
        raise ValueError("missing or unexpected observation fields")
    if not all(label(row[key]) for key in ({"model_id", "route", "provider"} | (DOMAINS & row.keys()))):
        raise ValueError("use only public identifiers in route observations")
    if row["model_id"] not in registered:
        raise ValueError("observation references an unregistered model")
    if row["privacy"] not in PRIVACY or type(row["ready"]) not in (bool, type(None)):
        raise ValueError("invalid privacy or readiness")
    if "role" in row and (not isinstance(row["role"], str) or row["role"] not in ROLES):
        raise ValueError("unknown advisory role")
    check_context(row, stamp)
    metrics = METRICS & row.keys()
    if metrics and "role" not in row:
        raise ValueError("outcome metrics require a role")
    for key in metrics:
        types = (int,) if key in COUNTERS else (int, float)
        if type(row[key]) not in types or not 0 <= row[key] <= 10**15:
            raise ValueError(f"invalid observation metric {key}")
    if metrics - {"latency_ms"} and not ({"tasks", "successes"} <= metrics
                                        and 0 < row["tasks"] >= row["successes"]):
        raise ValueError("supply positive tasks and successes between zero and tasks")


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def registry(args, mode):
    db = sqlite3.connect(Path(args.db).resolve().as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def import_routes(args):
    data = json.loads(Path(args.input).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if (not isinstance(data, dict) or data.keys() != FLAGS | {"schema_version", "captured_at", "observations"}
            or data["schema_version"] != SCHEMA or any(data[name] is not True for name in FLAGS)
            or not isinstance(data["observations"], list) or not data["observations"]):
        raise ValueError(f"expected a sanitized nonempty {SCHEMA} batch")
    stamp = timestamp(data["captured_at"]).isoformat(timespec="microseconds")
    with closing(registry(args, "ro" if args.dry_run else "rw")) as db, db:
        db.execute("BEGIN" if args.dry_run else "BEGIN IMMEDIATE")
        models = {row[0] for row in db.execute("SELECT id FROM models")}
        pending = []
        existing = has_observations(db)
        seen = set()
        for row in data["observations"]:
            validate(row, models, stamp)
            key = (stamp, row.get("role", ""), row["route"])
            if key in seen:
                raise ValueError("duplicate route for role in batch")
            seen.add(key)
            body = json.dumps(row, sort_keys=True, allow_nan=False)
            previous = existing and db.execute(
                "SELECT data_json FROM route_observations WHERE captured_at=? AND role=? AND route=?", key
            ).fetchone()
            if previous and json.loads(previous[0]) != row:
                raise ValueError("conflicting observation at the same instant")
            if not previous:
                pending.append((*key, row["model_id"], body))
        if not args.dry_run:
            db.execute(TABLE)
            db.executemany("INSERT INTO route_observations VALUES (?, ?, ?, ?, ?)", pending)
    print(json.dumps({"captured_at": stamp, "dry_run": args.dry_run, "new_observations": len(pending),
                      "unchanged": len(seen) - len(pending), "advisory_only": True, "no_provider_calls": True}))
    return 0


def has_observations(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='route_observations'").fetchone()


def latest_routes(db, role, as_of):
    # The newest row replaces all earlier evidence. At an equal instant prefer the role-specific row.
    routes = {}
    if has_observations(db):
        for row in db.execute("""
            SELECT route, captured_at, data_json FROM route_observations
            WHERE role IN ('', ?) AND captured_at <= ? ORDER BY captured_at DESC, role DESC
        """, (role, as_of.isoformat(timespec="microseconds"))):
            if row["route"] not in routes:
                routes[row["route"]] = dict(json.loads(row["data_json"]), captured_at=row["captured_at"])
    return routes.values()


def assess(obs, fit, args, as_of):
    gates = []
    if fit["fit"] is None:
        gates.append("unverified_candidate")
    if fit["missing_capabilities"]:
        gates.append("missing_capabilities")
    if ((args.allow_provider and obs["provider"].casefold() not in args.allow_provider)
            or obs["provider"].casefold() in args.exclude_provider
            or fit["model_provider"].casefold() in args.exclude_provider):
        gates.append("provider_excluded")
    if PRIVACY.index(obs["privacy"]) < PRIVACY.index(args.privacy):
        gates.append("privacy_unknown" if obs["privacy"] == "unknown" else "privacy_insufficient")
    if (as_of - timestamp(obs["captured_at"])).days >= args.max_age_days:
        gates.append("stale")
    missing = [k for k in ("local_eval", "pricing", "benchmarks") if not fit[k]]
    missing.extend(sorted((METRICS | DOMAINS) - obs.keys()))
    if obs["ready"] is None:
        missing.append("readiness")
    successes = obs.get("successes")
    rate = successes / obs["tasks"] if successes is not None else None
    if rate is not None and (rate == 0 or rate < args.min_success_rate):
        gates.append("low_success_rate")
    cost = None
    if successes and "spend_usd" in obs and "correction_usd" in obs:
        cost = float((Decimal(str(obs["spend_usd"])) + Decimal(str(obs["correction_usd"]))) / successes)
    if args.max_usd_per_success is not None:
        if cost is None:
            gates.append("cost_unknown")
        elif cost > args.max_usd_per_success:
            gates.append("over_budget")
    tokens = None
    if successes and "input_tokens" in obs and "output_tokens" in obs:
        tokens = (obs["input_tokens"] + obs["output_tokens"]) / successes
    confidence = "blocked" if gates else (
        "measured" if rate is not None and fit["local_eval"] and obs["ready"] is True else "limited"
    )
    return {**obs, **fit, "gates": gates, "missing": missing, "success_rate": rate,
            "evidence": confidence, "tokens_per_success": tokens,
            "failures": obs["tasks"] - successes if successes is not None else None,
            "usd_per_success": cost, "runnable": not gates and obs["ready"] is True}


def domain(row, name):
    return row[name].casefold() if name == "provider" else row.get(name)


def profile(db, role, args, as_of, models):
    profile_id = ROLES[role]
    spec = args.resolve_spec(Path(args.root), profile_id)
    if spec.get("id") != profile_id:
        raise ValueError("task file does not match requested advisory profile")
    rows = [
        assess(obs, {**args.fit(db, models[obs["model_id"]], spec),
                     "model_provider": models[obs["model_id"]]["provider"]}, args, as_of)
        for obs in latest_routes(db, role, as_of)
    ]
    # Keep model fit independent from operational gates and use measured reliability to order ready routes.
    rows.sort(key=lambda r: (-r["fit"] if r["fit"] is not None else float("inf"), r["route"]))
    eligible = [r for r in rows if not r["gates"]]
    runnable = [r for r in eligible if r["runnable"]]
    runnable.sort(key=lambda r: (
        -(r["fit"] * r["success_rate"]) if r["success_rate"] is not None else 1,
        r.get("latency_ms", float("inf")), r["retries"] / r["tasks"] if "retries" in r else float("inf"),
    ))
    priced = [r for r in runnable if r["usd_per_success"] is not None and r["local_eval"] and r["quality"] > 0]
    choices = {
        "best_fit": next(iter(eligible), None),
        "best_runnable": next(iter(runnable), None),
        "cheapest_acceptable": min(priced, key=lambda r: r["usd_per_success"], default=None),
        "premium_difficult": max(runnable, key=lambda r: r["quality"], default=None),
    }
    warnings = []
    if not rows:
        warnings.append("no_observations")
    elif not runnable:
        warnings.append("no_runnable_route")
    elif len(runnable) == 1:
        warnings.append("single_runnable_route")
    else:
        for name in ("provider", "failure_domain", "budget_domain"):
            domains = {domain(r, name) for r in runnable}
            if None in domains:
                warnings.append(f"unknown_{name}")
            elif len(domains) == 1:
                warnings.append(f"shared_{name}")
    configured = sorted((r for r in rows if "configured_order" in r), key=lambda r: r["configured_order"])
    if len({r["configured_order"] for r in configured}) != len(configured):
        warnings.append("conflicting_configured_positions")
    if len(configured) > 1 and len({domain(r, "provider") for r in configured}) == 1:
        warnings.append("configured_routes_share_provider")
    selection = {key: {"model_id": value["model_id"], "route": value["route"]} if value else None
                 for key, value in choices.items()}
    primary = choices["best_runnable"]
    fallbacks = []
    if primary:
        # Try independent failure domains before a second route on the same provider.
        def overlap(candidate):
            return sum(not candidate.get(k) or not primary.get(k) or domain(candidate, k) == domain(primary, k)
                       for k in ("provider", "failure_domain", "budget_domain"))
        fallbacks = [r["route"] for r in sorted(runnable[1:], key=overlap)]
    return {"profile_id": profile_id, "selection": selection, "fallback_order": fallbacks,
            "configured_order": [r["route"] for r in configured],
            "resilience_warnings": warnings, "routes": rows}


def markdown(report):
    lines = ["# Route advisory", "", f"Observed through {report['as_of']}. No live calls or routing changes.", ""]
    for name, part in report["profiles"].items():
        lines += [f"## {name} ({part['profile_id']})", ""]
        if part["configured_order"]:
            lines += ["Configured chain · " + " → ".join(part["configured_order"]), ""]
        for category, choice in part["selection"].items():
            route = choice["route"] if choice else "No qualifying route"
            lines.append(f"- **{category.replace('_', ' ').title()}** — {route}")
        lines.append("- **Fallback order** — " + (" → ".join(part["fallback_order"]) or "None verified"))
        lines += [f"- **Resilience** — {', '.join(part['resilience_warnings']) or 'Multiple domains observed'}", "",
                  "| Route | Model | Captured (UTC) | Fit | Ready | Success | USD/success | Gates | Missing |",
                  "|---|---|---|---:|---|---:|---:|---|---|"]
        for r in part["routes"]:
            rate = f"{r['success_rate']:.1%}" if r["success_rate"] is not None else "—"
            cost = f"{r['usd_per_success']:.6g}" if r["usd_per_success"] is not None else "—"
            fit = r["fit"] if r["fit"] is not None else "—"
            lines.append(f"| {r['route']} | {r['model_id']} | {r['captured_at']} | {fit} | "
                         f"{r['ready']} | {rate} | {cost} | {', '.join(r['gates'])} | {', '.join(r['missing'])} |")
        lines.append("")
        for r in part["routes"]:
            details = []
            for key in ("tasks", "failures", "retries", "fallbacks", "latency_ms", "tokens_per_success"):
                if r.get(key) is not None:
                    details.append(f"{key.replace('_', ' ')} {r[key]:.6g}")
            if details:
                lines.append(f"- {r['route']} · {r['evidence']} · " + ", ".join(details))
            for key, title in (("activity", "Session snapshots"), ("execution", "Execution only")):
                if key in r:
                    fields = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(r[key].items()))
                    lines.append(f"- {r['route']} · {title} · {fields}")
        lines.append("")
    return "\n".join(lines)


def advisory(args):
    if not all(label(provider) for provider in (args.allow_provider or []) + args.exclude_provider):
        raise ValueError("use only public provider identifiers")
    args.exclude_provider = sorted({p.casefold() for p in args.exclude_provider})
    args.allow_provider = sorted({p.casefold() for p in args.allow_provider or []})
    if not 0 <= args.min_success_rate <= 1 or args.max_age_days < 1:
        raise ValueError("expected a success rate in [0, 1] and positive max age")
    if args.max_usd_per_success is not None and (
        not math.isfinite(args.max_usd_per_success) or args.max_usd_per_success < 0
    ):
        raise ValueError("budget must be a finite nonnegative USD amount")
    as_of = timestamp(args.as_of) if args.as_of else dt.datetime.now(dt.timezone.utc)
    with closing(registry(args, "ro")) as db:
        db.execute("BEGIN")
        models = {row["id"]: row for row in db.execute("SELECT * FROM models")}
        profiles = {role: profile(db, role, args, as_of, models) for role in args.role or ROLES}
    report = {"schema_version": "model-carte.route-advisory.v1", "advisory_only": True, "no_provider_calls": True,
              "as_of": as_of.isoformat(), "privacy": args.privacy, "max_age_days": args.max_age_days,
              "max_usd_per_success": args.max_usd_per_success,
              "allow_provider": args.allow_provider or [], "exclude_provider": args.exclude_provider,
              "min_success_rate": args.min_success_rate, "profiles": profiles}
    text = markdown(report) if args.format == "markdown" else json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        dest = Path(args.output)
        if dest.exists() and dest.samefile(args.db):
            raise ValueError("report output cannot be the registry")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def add_commands(sub, resolve_spec, fit):
    importer = sub.add_parser("route-import", help="import dated, sanitized local route observations")
    importer.add_argument("--input", "--file", required=True)
    importer.add_argument("--dry-run", action="store_true")
    importer.set_defaults(func=import_routes)

    report = sub.add_parser("route-advisory", help="compare observed routes for each role without live calls")
    report.add_argument("--role", choices=ROLES, action="append")
    report.add_argument("--allow-provider", action="append", help="only consider this provider (repeatable)")
    report.add_argument("--exclude-provider", action="append", default=[],
                        help="exclude this model or serving provider even through an intermediary (repeatable)")
    report.add_argument("--privacy", choices=PRIVACY[1:], default="public")
    report.add_argument("--max-age-days", type=int, default=7)
    report.add_argument("--max-usd-per-success", type=float, help="exclude unknown or higher observed costs")
    report.add_argument("--min-success-rate", type=float, default=0.8)
    report.add_argument("--as-of", help="UTC offset timestamp for choosing observations")
    report.add_argument("--format", choices=("json", "markdown"), default="json")
    report.add_argument("--output")
    report.set_defaults(func=advisory, resolve_spec=resolve_spec, fit=fit)
