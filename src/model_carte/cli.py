#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_ROOT = Path(".model-carte")
DEFAULT_DB = DEFAULT_ROOT / "registry.sqlite"
DEFAULT_TASK_SPEC = DEFAULT_ROOT / "task-specs" / "paper-classification-v1.json"
OPENCLAW_SECRETS = Path.home() / ".openclaw" / "private" / "openclaw-secrets.json"
OPENCLAW_CONFIG = Path.home() / ".openclaw" / "openclaw.json"
LITELLM_CONFIG = Path.home() / ".openclaw" / "litellm" / "config.yaml"


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS models (
    id TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    provider TEXT NOT NULL,
    route TEXT,
    routes_json TEXT NOT NULL DEFAULT '[]',
    role TEXT NOT NULL,
    status TEXT NOT NULL,
    context_tokens INTEGER,
    input_price_per_million REAL,
    output_price_per_million REAL,
    quality_prior REAL NOT NULL,
    speed_prior REAL NOT NULL,
    cost_prior REAL NOT NULL,
    capabilities_json TEXT NOT NULL,
    credential_env_json TEXT NOT NULL,
    notes TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    task_type TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT,
    artifacts_dir TEXT,
    FOREIGN KEY(task_id) REFERENCES tasks(id)
);

CREATE TABLE IF NOT EXISTS benchmark_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id TEXT NOT NULL,
    benchmark TEXT NOT NULL,
    metric TEXT NOT NULL,
    score REAL,
    rank INTEGER,
    url TEXT,
    extracted_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(model_id) REFERENCES models(id)
);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    score REAL NOT NULL,
    role TEXT NOT NULL,
    rationale_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(id),
    FOREIGN KEY(model_id) REFERENCES models(id)
);
"""


DEFAULT_MODELS: list[dict[str, Any]] = [
    {
        "id": "gemini-3-5-flash",
        "canonical_name": "Gemini 3.5 Flash",
        "provider": "google",
        "route": "google/gemini-3.5-flash",
        "role": "balanced_reader",
        "status": "available_if_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 1.31,
        "output_price_per_million": 1.31,
        "quality_prior": 86,
        "speed_prior": 90,
        "cost_prior": 72,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "fast"],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Strong value candidate from AA/Arena/Terminal-Bench; good first live test because GEMINI_API_KEY is already present.",
    },
    {
        "id": "qwen3-7-max",
        "canonical_name": "Qwen3.7 Max",
        "provider": "dashscope",
        "route": "dashscope/qwen3.7-max",
        "role": "frontier_reader",
        "status": "available_if_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 1.43,
        "output_price_per_million": 1.43,
        "quality_prior": 83,
        "speed_prior": 72,
        "cost_prior": 78,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "low_cost"],
        "credential_env": ["DASHSCOPE_API_KEY", "QWEN_API_KEY"],
        "notes": "Prefer the local LiteLLM alias openkb-qwen for execution.",
    },
    {
        "id": "glm-5-2-max",
        "canonical_name": "GLM-5.2 max",
        "provider": "zai",
        "route": "zai/glm-5.2",
        "role": "frontier_reader",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.90,
        "output_price_per_million": 0.90,
        "quality_prior": 88,
        "speed_prior": 76,
        "cost_prior": 86,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "open_weight_candidate"],
        "credential_env": ["ZHIPUAI_API_KEY", "GLM_API_KEY"],
        "notes": "Best open-weight/current AA signal in the June 19 report, but no direct provider key is wired yet.",
    },
    {
        "id": "deepseek-v4-pro-max",
        "canonical_name": "DeepSeek V4 Pro Max",
        "provider": "deepseek",
        "route": "deepseek/deepseek-v4-pro",
        "role": "low_cost_reader",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.18,
        "output_price_per_million": 0.18,
        "quality_prior": 78,
        "speed_prior": 68,
        "cost_prior": 96,
        "capabilities": ["long_context", "structured_json", "low_cost"],
        "credential_env": ["DEEPSEEK_API_KEY"],
        "notes": "Very attractive price/performance; direct key missing.",
    },
    {
        "id": "minimax-m3",
        "canonical_name": "MiniMax-M3",
        "provider": "minimax",
        "route": "minimax/minimax-m3",
        "role": "low_cost_reader",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.22,
        "output_price_per_million": 0.22,
        "quality_prior": 77,
        "speed_prior": 62,
        "cost_prior": 94,
        "capabilities": ["long_context", "structured_json", "low_cost"],
        "credential_env": ["MINIMAX_API_KEY"],
        "notes": "Cheap challenger with good broad benchmark signal; direct key missing.",
    },
    {
        "id": "nex-n2-pro-openrouter",
        "canonical_name": "Nex-N2-Pro",
        "provider": "openrouter",
        "route": "openrouter/nex-agi/nex-n2-pro:free",
        "role": "agentic_tool_coder",
        "status": "aggregator_route_only",
        "context_tokens": 262_144,
        "input_price_per_million": 0.0,
        "output_price_per_million": 0.0,
        "quality_prior": 84,
        "speed_prior": 58,
        "cost_prior": 100,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "reasoning", "tool_calling", "coding", "low_cost"],
        "credential_env": ["OPENROUTER_API_KEY"],
        "notes": "Official Nex page links OpenRouter; route nex-agi/nex-n2-pro:free has 262K context, reasoning, function calling, structured outputs, and free pricing flagged by OpenRouter as temporary through 2026-06-22.",
    },
    {
        "id": "mimo-v2-5-pro",
        "canonical_name": "MiMo-V2.5-Pro",
        "provider": "xiaomi",
        "route": "xiaomi/mimo-v2.5-pro",
        "role": "low_cost_reader",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.435,
        "output_price_per_million": 0.87,
        "quality_prior": 75,
        "speed_prior": 55,
        "cost_prior": 88,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "reasoning", "low_cost"],
        "credential_env": ["MIMO_API_KEY"],
        "notes": "Official Xiaomi MiMo API uses MIMO_API_KEY with OpenAI/Anthropic-compatible endpoints; OpenRouter route is xiaomi/mimo-v2.5-pro. Direct key missing.",
    },
    {
        "id": "claude-opus-4-8-max",
        "canonical_name": "Claude Opus 4.8 max",
        "provider": "anthropic",
        "route": "anthropic/claude-opus-4.8",
        "role": "premium_judge",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 3.85,
        "output_price_per_million": 3.85,
        "quality_prior": 94,
        "speed_prior": 48,
        "cost_prior": 45,
        "capabilities": ["long_context", "structured_json", "judge", "document_reasoning"],
        "credential_env": ["ANTHROPIC_API_KEY"],
        "notes": "Premium adjudicator candidate; direct Anthropic key missing.",
    },
    {
        "id": "gpt-5-5-high",
        "canonical_name": "GPT-5.5 high",
        "provider": "openai",
        "route": "openai/gpt-5.5",
        "role": "premium_judge",
        "status": "needs_key",
        "context_tokens": 922_000,
        "input_price_per_million": 4.35,
        "output_price_per_million": 4.35,
        "quality_prior": 92,
        "speed_prior": 46,
        "cost_prior": 40,
        "capabilities": ["long_context", "structured_json", "judge", "document_reasoning"],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "Premium OpenAI adjudicator candidate; direct OpenAI API key missing. OpenClaw OAuth is not the same as an API key for this harness.",
    },
    {
        "id": "claude-sonnet-4-6-max",
        "canonical_name": "Claude Sonnet 4.6 max",
        "provider": "anthropic",
        "route": "anthropic/claude-sonnet-4.6",
        "role": "balanced_reader",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 2.31,
        "output_price_per_million": 2.31,
        "quality_prior": 82,
        "speed_prior": 52,
        "cost_prior": 60,
        "capabilities": ["long_context", "structured_json", "document_reasoning"],
        "credential_env": ["ANTHROPIC_API_KEY"],
        "notes": "Balanced Anthropic candidate; direct key missing.",
    },
    {
        "id": "deepseek-v4-flash-max",
        "canonical_name": "DeepSeek V4 Flash Max",
        "provider": "deepseek",
        "route": "deepseek/deepseek-v4-flash",
        "role": "cheap_extractor",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.06,
        "output_price_per_million": 0.06,
        "quality_prior": 68,
        "speed_prior": 78,
        "cost_prior": 100,
        "capabilities": ["long_context", "structured_json", "cheap_extraction", "low_cost"],
        "credential_env": ["DEEPSEEK_API_KEY"],
        "notes": "Cheap extractor candidate; direct key missing.",
    },
    {
        "id": "qwen3-7-plus",
        "canonical_name": "Qwen3.7 Plus",
        "provider": "dashscope",
        "route": "dashscope/qwen3.7-plus",
        "role": "cheap_extractor",
        "status": "available_if_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.25,
        "output_price_per_million": 0.25,
        "quality_prior": 69,
        "speed_prior": 56,
        "cost_prior": 94,
        "capabilities": ["long_context", "structured_json", "cheap_extraction", "low_cost"],
        "credential_env": ["DASHSCOPE_API_KEY", "QWEN_API_KEY"],
        "notes": "Cheap Qwen extractor candidate; direct DashScope/Qwen provider route needs credential wiring.",
    },
    {
        "id": "gpt-5-4-mini-xhigh",
        "canonical_name": "GPT-5.4 mini xhigh",
        "provider": "openai",
        "route": "openai/gpt-5.4-mini",
        "role": "cheap_extractor",
        "status": "needs_key",
        "context_tokens": 400_000,
        "input_price_per_million": 0.65,
        "output_price_per_million": 0.65,
        "quality_prior": 70,
        "speed_prior": 88,
        "cost_prior": 84,
        "capabilities": ["structured_json", "cheap_extraction", "fast"],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "OpenAI cheap extractor baseline; direct key missing.",
    },
    {
        "id": "gemini-3-1-flash-lite",
        "canonical_name": "Gemini 3.1 Flash-Lite",
        "provider": "google",
        "route": "google/gemini-3.1-flash-lite",
        "role": "cheap_extractor",
        "status": "available_if_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.22,
        "output_price_per_million": 0.22,
        "quality_prior": 62,
        "speed_prior": 95,
        "cost_prior": 95,
        "capabilities": ["long_context", "structured_json", "cheap_extraction", "fast"],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Cheap Gemini baseline; the live OpenClaw resolver previously had issues with this alias, so provider route must be verified.",
    },
]


DEFAULT_TASK: dict[str, Any] = {
    "id": "paper-classification-v1",
    "name": "Zotero/PageIndex paper classification gate",
    "task_type": "document_classification",
    "description": "Choose models for source-backed research-paper classification before running the actual corpus eval.",
    "required_capabilities": ["structured_json", "document_reasoning"],
    "preferred_capabilities": ["long_context", "judge", "low_cost"],
    "preferred_roles": ["frontier_reader", "balanced_reader", "low_cost_reader", "premium_judge", "cheap_extractor"],
    "weights": {
        "quality": 0.50,
        "cost": 0.27,
        "speed": 0.14,
        "capability": 0.09,
    },
    "constraints": {
        "max_input_price_per_million": 5.0,
        "max_output_price_per_million": 5.0,
        "private_data_allowed_providers": ["google", "dashscope", "openai", "anthropic", "zai", "deepseek", "minimax"],
        "advisory_only": True,
    },
}


@dataclass
class CredentialSignal:
    available: bool
    source: str
    notes: str


@dataclass
class RouteSignal:
    ready: bool
    source: str
    status: str
    action: str
    notes: str


ROUTE_PLACEHOLDER_MARKERS = ("unknown", "tbd", "todo", "placeholder")
ROUTE_LAYER_PRIORITY = {
    "local_litellm_alias": 0,
    "direct_provider": 1,
    "openrouter": 2,
    "self_host": 3,
    "benchmark_only": 4,
}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object in {path}")
    return data


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    ensure_schema_migrations(conn)
    return conn


def ensure_schema_migrations(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(models)")}
    if "routes_json" not in columns:
        conn.execute("ALTER TABLE models ADD COLUMN routes_json TEXT NOT NULL DEFAULT '[]'")
        conn.commit()
    prune_removed_route_layers(conn)


def sanitize_routes(routes: list[Any]) -> list[dict[str, Any]]:
    sanitized = []
    for route in routes:
        if not isinstance(route, dict):
            continue
        route_id = str(route.get("route") or "")
        status = str(route.get("status") or "")
        if route_id.startswith("/") or route_id.endswith(".env") or "/.env" in route_id:
            continue
        if "legacy" in status and "key" in status:
            continue
        sanitized.append(route)
    return sanitized


def prune_removed_route_layers(conn: sqlite3.Connection) -> None:
    changed = False
    rows = list(conn.execute("SELECT id, routes_json FROM models"))
    for row in rows:
        try:
            routes = json.loads(row["routes_json"])
        except Exception:
            continue
        if not isinstance(routes, list):
            continue
        sanitized = sanitize_routes(routes)
        if sanitized != routes:
            conn.execute("UPDATE models SET routes_json = ?, updated_at = ? WHERE id = ?", (json_dumps(sanitized), now(), row["id"]))
            changed = True
    if changed:
        conn.commit()


def ensure_dirs(root: Path) -> None:
    for rel in ["runs", "reports", "sources", "task-specs"]:
        (root / rel).mkdir(parents=True, exist_ok=True)


def write_default_task(path: Path) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(DEFAULT_TASK, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return True


def upsert_task(conn: sqlite3.Connection, spec: dict[str, Any]) -> None:
    required = ["id", "name", "task_type"]
    missing = [k for k in required if not spec.get(k)]
    if missing:
        raise ValueError(f"task spec missing required keys: {', '.join(missing)}")
    conn.execute(
        """
        INSERT INTO tasks (id, name, task_type, spec_json, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name,
            task_type=excluded.task_type,
            spec_json=excluded.spec_json,
            updated_at=excluded.updated_at
        """,
        (spec["id"], spec["name"], spec["task_type"], json_dumps(spec), now()),
    )


def model_routes(model: dict[str, Any]) -> list[dict[str, Any]]:
    if model.get("routes"):
        return list(model["routes"])

    route = model.get("route")
    env_names = list(model.get("credential_env", []))
    if not route:
        return []

    routes: list[dict[str, Any]] = [
        {
            "layer": "direct_provider",
            "route": route,
            "credential_env": env_names,
            "status": model.get("status", "available_if_key"),
            "notes": "Direct provider route inherited from the seed profile.",
        }
    ]

    model_id = model.get("id")
    if model_id == "gemini-3-5-flash":
        routes.insert(
            0,
            {
                "layer": "local_litellm_alias",
                "route": "litellm/gemini-flash",
                "alias": "gemini-flash",
                "status": "configured",
                "preferred": True,
                "notes": "Operational OpenClaw Gemini Flash LiteLLM alias. Verify exact model/version before a task eval.",
            },
        )
    elif model_id == "qwen3-7-max":
        routes.insert(
            0,
            {
                "layer": "local_litellm_alias",
                "route": "litellm/openkb-qwen",
                "alias": "openkb-qwen",
                "status": "configured",
                "preferred": True,
                "notes": "Preferred local OpenClaw LiteLLM route for Qwen3.7 Max.",
            },
        )
    elif model_id == "nex-n2-pro-openrouter":
        routes = [
            {
                "layer": "openrouter",
                "route": route,
                "credential_env": env_names,
                "status": "temporary_promo_route",
                "promo_end": "2026-06-22",
                "pricing_source": "OpenRouter route metadata",
                "notes": "Temporary free OpenRouter route; rerun pricing after promo expiry.",
            }
        ]
    elif model_id == "mimo-v2-5-pro":
        routes.append(
            {
                "layer": "openrouter",
                "route": "openrouter/xiaomi/mimo-v2.5-pro",
                "credential_env": ["OPENROUTER_API_KEY"],
                "status": "available_if_key",
                "notes": "Aggregator route candidate; direct Xiaomi route remains the primary provider route if MIMO_API_KEY is added.",
            }
        )

    return routes


def seed_models(conn: sqlite3.Connection) -> int:
    count = 0
    for model in DEFAULT_MODELS:
        conn.execute(
            """
            INSERT INTO models (
                id, canonical_name, provider, route, routes_json, role, status, context_tokens,
                input_price_per_million, output_price_per_million, quality_prior,
                speed_prior, cost_prior, capabilities_json, credential_env_json,
                notes, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                canonical_name=excluded.canonical_name,
                provider=excluded.provider,
                route=excluded.route,
                routes_json=excluded.routes_json,
                role=excluded.role,
                status=excluded.status,
                context_tokens=excluded.context_tokens,
                input_price_per_million=excluded.input_price_per_million,
                output_price_per_million=excluded.output_price_per_million,
                quality_prior=excluded.quality_prior,
                speed_prior=excluded.speed_prior,
                cost_prior=excluded.cost_prior,
                capabilities_json=excluded.capabilities_json,
                credential_env_json=excluded.credential_env_json,
                notes=excluded.notes,
                updated_at=excluded.updated_at
            """,
            (
                model["id"],
                model["canonical_name"],
                model["provider"],
                model["route"],
                json_dumps(model_routes(model)),
                model["role"],
                model["status"],
                model.get("context_tokens"),
                model.get("input_price_per_million"),
                model.get("output_price_per_million"),
                model["quality_prior"],
                model["speed_prior"],
                model["cost_prior"],
                json_dumps(model.get("capabilities", [])),
                json_dumps(model.get("credential_env", [])),
                model.get("notes"),
                now(),
            ),
        )
        count += 1
    conn.commit()
    return count


def private_secret_key_paths(path: Path) -> set[str]:
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    paths: set[str] = set()

    def walk(value: Any, prefix: str = "") -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                next_prefix = f"{prefix}.{key}" if prefix else key
                if isinstance(nested, dict):
                    walk(nested, next_prefix)
                else:
                    paths.add(next_prefix)

    walk(data)
    return paths


def read_litellm_model_aliases(path: Path = LITELLM_CONFIG) -> list[str]:
    if not path.exists():
        return []
    aliases: list[str] = []
    for raw in path.read_text(errors="ignore").splitlines():
        line = raw.strip()
        if line.startswith("- model_name:") or line.startswith("model_name:"):
            alias = line.split(":", 1)[1].strip().strip("'\"")
            if alias:
                aliases.append(alias)
    return sorted(set(aliases))


def read_openclaw_litellm_refs(path: Path = OPENCLAW_CONFIG) -> list[str]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    refs: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                if isinstance(key, str) and key.startswith("litellm/"):
                    refs.add(key)
                walk(nested)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str) and value.startswith("litellm/"):
            refs.add(value)

    walk(data)
    return sorted(refs)


def credential_signal(env_names: list[str], provider: str) -> CredentialSignal:
    for name in env_names:
        if os.environ.get(name):
            return CredentialSignal(True, f"env:{name}", "available in current process")
    secret_paths = private_secret_key_paths(OPENCLAW_SECRETS)
    if provider == "mistral" and any("mistral" in p.lower() for p in secret_paths):
        return CredentialSignal(True, "secretref:openclaw-private", "Mistral profile present in OpenClaw private secrets")
    if provider == "litellm" and any("litellm" in p.lower() for p in secret_paths):
        return CredentialSignal(True, "secretref:openclaw-private", "LiteLLM profile present in OpenClaw private secrets")
    if env_names:
        return CredentialSignal(False, "missing", f"none of {', '.join(env_names)} is available")
    return CredentialSignal(False, "unknown", "no credential environment name is registered for this provider")


def safe_routes_from_row(row: sqlite3.Row) -> list[dict[str, Any]]:
    try:
        routes = json.loads(row["routes_json"])
    except Exception:
        routes = []
    if not isinstance(routes, list):
        routes = []
    if routes:
        return sanitize_routes(routes)
    return [
        {
            "layer": "direct_provider",
            "route": row["route"],
            "credential_env": json.loads(row["credential_env_json"]),
            "status": row["status"],
            "notes": "Legacy single-route profile; reseed defaults to expand route metadata.",
        }
    ]


def litellm_secretref_hint(secret_paths: set[str]) -> bool:
    return any("litellm" in path.lower() for path in secret_paths)


def route_signal(
    route: dict[str, Any],
    *,
    litellm_aliases: set[str],
    openclaw_litellm_refs: set[str],
    secret_paths: set[str],
) -> RouteSignal:
    layer = str(route.get("layer") or "")
    route_id = str(route.get("route") or "")
    env_names = route.get("credential_env") or []
    if isinstance(env_names, str):
        env_names = [env_names]
    env_names = [str(name) for name in env_names]

    if layer == "local_litellm_alias":
        alias = str(route.get("alias") or route_id.removeprefix("litellm/"))
        ref = f"litellm/{alias}"
        alias_configured = alias in litellm_aliases
        ref_configured = ref in openclaw_litellm_refs
        has_secretref = litellm_secretref_hint(secret_paths)
        if alias_configured and (ref_configured or has_secretref):
            return RouteSignal(True, ref, "ready", "use_litellm_alias", "local LiteLLM alias is configured; key stays behind SecretRef/LiteLLM")
        if alias_configured:
            return RouteSignal(False, ref, "configured_no_openclaw_ref", "wire_openclaw_model_ref_or_secretref", "LiteLLM alias exists, but OpenClaw route/key hint is incomplete")
        return RouteSignal(False, ref, "missing_alias", "add_litellm_alias", "LiteLLM alias is not configured")

    if layer == "direct_provider":
        ready_env = [name for name in env_names if os.environ.get(name)]
        if ready_env:
            return RouteSignal(True, f"env:{ready_env[0]}", "ready", "use_direct_provider", "provider key is available in the current process")
        if env_names:
            return RouteSignal(False, "missing", "missing_key", "add_provider_key_or_prefer_litellm", f"none of {', '.join(env_names)} is available")
        return RouteSignal(False, "unknown", "missing_credential_mapping", "discover_provider_credential_route", "no env-name mapping is registered")

    if layer == "openrouter":
        ready_env = [name for name in env_names if os.environ.get(name)]
        if ready_env:
            return RouteSignal(True, f"env:{ready_env[0]}", "ready", "use_openrouter_route", "OpenRouter key is available in the current process")
        return RouteSignal(False, "missing", "missing_key", "add_openrouter_key", "OpenRouter route exists but OPENROUTER_API_KEY is not available")

    if layer == "self_host":
        return RouteSignal(False, "self_host", "not_configured", "configure_self_host_runtime", "self-hosting is not configured on this VPS")

    if layer == "benchmark_only":
        return RouteSignal(False, "benchmark_only", "not_runnable", "discover_route", "benchmark evidence exists but no route is configured")

    return RouteSignal(False, "unknown", "unknown_layer", "fix_route_layer_metadata", f"unknown route layer: {layer or 'empty'}")


def route_diagnostics(row: sqlite3.Row) -> dict[str, Any]:
    routes = safe_routes_from_row(row)
    litellm_aliases = set(read_litellm_model_aliases())
    openclaw_litellm_refs = set(read_openclaw_litellm_refs())
    secret_paths = private_secret_key_paths(OPENCLAW_SECRETS)
    details = []
    best: dict[str, Any] | None = None

    for route in routes:
        signal = route_signal(
            route,
            litellm_aliases=litellm_aliases,
            openclaw_litellm_refs=openclaw_litellm_refs,
            secret_paths=secret_paths,
        )
        item = {
            "layer": route.get("layer"),
            "route": route.get("route"),
            "alias": route.get("alias"),
            "status": signal.status,
            "ready": signal.ready,
            "source": signal.source,
            "action": signal.action,
            "preferred": bool(route.get("preferred")),
            "promo_end": route.get("promo_end"),
            "pricing_source": route.get("pricing_source"),
            "notes": route.get("notes") or signal.notes,
        }
        details.append(item)
        if signal.ready:
            if best is None:
                best = item
            else:
                item_priority = ROUTE_LAYER_PRIORITY.get(str(item.get("layer")), 99)
                best_priority = ROUTE_LAYER_PRIORITY.get(str(best.get("layer")), 99)
                if item.get("preferred") and not best.get("preferred"):
                    best = item
                elif item.get("preferred") == best.get("preferred") and item_priority < best_priority:
                    best = item

    if best is None:
        for item in details:
            if item["ready"]:
                best = item
                break

    if best is not None:
        readiness = "runnable_now"
    elif any(item["status"] == "missing_key" for item in details):
        readiness = "needs_key"
    elif any(item["status"] == "missing_alias" for item in details):
        readiness = "needs_route"
    else:
        readiness = "needs_route_discovery"

    return {
        "readiness": readiness,
        "best_route": best,
        "routes": details,
        "promo_warnings": [item for item in details if item.get("promo_end")],
    }


def secretref_available(provider: str, env_names: list[str], secret_paths: set[str]) -> bool:
    provider_hints = {
        "dashscope": ["dashscope", "qwen"],
        "zai": ["zhipu", "glm", "zai"],
        "xiaomi": ["xiaomi", "mimo"],
    }
    hints = [provider.lower(), *provider_hints.get(provider.lower(), [])]
    for env_name in env_names:
        hints.append(env_name.lower())
        hints.append(env_name.lower().replace("_api_key", ""))
    return any(any(hint and hint in path.lower() for hint in hints) for path in secret_paths)


def model_profile_issues(row: sqlite3.Row, spec: dict[str, Any] | None = None) -> list[str]:
    issues: list[str] = []
    route = (row["route"] or "").strip()
    routes = safe_routes_from_row(row)
    if not route:
        issues.append("missing_route")
    elif any(marker in route.lower() for marker in ROUTE_PLACEHOLDER_MARKERS):
        issues.append("route_needs_verification")
    if not routes:
        issues.append("missing_routes_json")

    credential_env = json.loads(row["credential_env_json"])
    if not credential_env:
        issues.append("missing_credential_env_mapping")

    if row["context_tokens"] is None:
        issues.append("missing_context_window")
    if row["input_price_per_million"] is None or row["output_price_per_million"] is None:
        issues.append("missing_price")

    capabilities = set(json.loads(row["capabilities_json"]))
    if not capabilities:
        issues.append("missing_capability_profile")
    if spec:
        required = set(spec.get("required_capabilities") or [])
        missing_required = sorted(required - capabilities)
        for capability in missing_required:
            issues.append(f"missing_declared_required_capability:{capability}")

    return issues


def fit_weights(raw_weights: dict[str, Any]) -> dict[str, float]:
    allowed = ["quality", "cost", "speed", "capability"]
    values = {name: max(0.0, float(raw_weights.get(name, 0.0))) for name in allowed}
    if not any(values.values()):
        values = {"quality": 0.50, "cost": 0.25, "speed": 0.15, "capability": 0.10}
    total = sum(values.values())
    return {name: value / total for name, value in values.items()}


def fetch_models(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM models ORDER BY canonical_name"))


def score_model(row: sqlite3.Row, spec: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    weights = spec.get("weights") or {}
    normalized_weights = fit_weights(weights)
    required = set(spec.get("required_capabilities") or [])
    preferred = set(spec.get("preferred_capabilities") or [])
    preferred_roles = set(spec.get("preferred_roles") or [])
    capabilities = set(json.loads(row["capabilities_json"]))
    credential_env = json.loads(row["credential_env_json"])
    signal = credential_signal(credential_env, row["provider"])
    routes = route_diagnostics(row)
    profile_issues = model_profile_issues(row, spec)

    missing_required = sorted(required - capabilities)
    required_capability_status = {
        capability: ("declared_unverified" if capability in capabilities else "missing_from_profile")
        for capability in sorted(required)
    }
    required_ok = not missing_required
    preferred_hits = sorted(preferred & capabilities)
    capability_score = 100.0 if required_ok else 25.0
    if preferred:
        capability_score += 20.0 * (len(preferred_hits) / len(preferred))
    if row["role"] in preferred_roles:
        capability_score += 8.0
    capability_score = min(capability_score, 100.0)

    availability_score = 100.0 if signal.available else 25.0
    if row["status"] == "benchmark_only":
        availability_score = 10.0

    constraints = spec.get("constraints") or {}
    max_in = constraints.get("max_input_price_per_million")
    max_out = constraints.get("max_output_price_per_million")
    price_penalty = 0.0
    if max_in is not None and row["input_price_per_million"] is not None:
        if row["input_price_per_million"] > float(max_in):
            price_penalty += 25.0
    if max_out is not None and row["output_price_per_million"] is not None:
        if row["output_price_per_million"] > float(max_out):
            price_penalty += 25.0

    score = (
        normalized_weights["quality"] * float(row["quality_prior"])
        + normalized_weights["cost"] * max(0.0, float(row["cost_prior"]) - price_penalty)
        + normalized_weights["speed"] * float(row["speed_prior"])
        + normalized_weights["capability"] * capability_score
    )
    if not required_ok:
        score -= 20.0

    rationale = {
        "quality_prior": row["quality_prior"],
        "cost_prior": row["cost_prior"],
        "speed_prior": row["speed_prior"],
        "score_components": {
            "availability_score": availability_score,
            "availability_used_in_score": False,
            "capability_score": capability_score,
            "fit_weights": normalized_weights,
            "price_penalty": price_penalty,
        },
        "availability": {
            "available": signal.available,
            "source": signal.source,
            "notes": signal.notes,
        },
        "route_diagnostics": routes,
        "capabilities": sorted(capabilities),
        "required_missing": missing_required,
        "required_capability_status": required_capability_status,
        "preferred_hits": preferred_hits,
        "profile_issues": profile_issues,
        "role": row["role"],
        "notes": row["notes"],
    }
    return round(score, 3), rationale


def command_init(args: argparse.Namespace) -> int:
    root = Path(args.root)
    db_path = Path(args.db) if args.db else root / "registry.sqlite"
    ensure_dirs(root)
    wrote_task = write_default_task(root / "task-specs" / "paper-classification-v1.json")
    with connect(db_path) as conn:
        if args.seed:
            seeded = seed_models(conn)
            task_spec = load_json(root / "task-specs" / "paper-classification-v1.json")
            upsert_task(conn, task_spec)
            conn.commit()
        else:
            seeded = 0
    print(json_dumps({"db": str(db_path), "root": str(root), "seeded_models": seeded, "wrote_default_task": wrote_task}))
    return 0


def command_seed(args: argparse.Namespace) -> int:
    with connect(Path(args.db)) as conn:
        count = seed_models(conn)
    print(json_dumps({"db": args.db, "seeded_models": count}))
    return 0


def command_status(args: argparse.Namespace) -> int:
    with connect(Path(args.db)) as conn:
        models = fetch_models(conn)
        tasks = conn.execute("SELECT COUNT(*) AS count FROM tasks").fetchone()["count"]
        runs = conn.execute("SELECT COUNT(*) AS count FROM runs").fetchone()["count"]
        rows = []
        for row in models:
            env_names = json.loads(row["credential_env_json"])
            signal = credential_signal(env_names, row["provider"])
            routes = route_diagnostics(row)
            rows.append(
                {
                    "id": row["id"],
                    "name": row["canonical_name"],
                    "provider": row["provider"],
                    "role": row["role"],
                    "credential": signal.source,
                    "credential_available": signal.available,
                    "route_readiness": routes["readiness"],
                    "best_route": routes["best_route"],
                }
            )
    output = {"db": args.db, "models": len(models), "tasks": tasks, "runs": runs, "credential_audit": rows}
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_doctor(args: argparse.Namespace) -> int:
    secret_paths = private_secret_key_paths(OPENCLAW_SECRETS)
    litellm_aliases = read_litellm_model_aliases()
    openclaw_litellm_refs = read_openclaw_litellm_refs()
    with connect(Path(args.db)) as conn:
        models = fetch_models(conn)

    rows = []
    missing_direct_env: set[str] = set()
    unknown_routes = []
    issue_summary: dict[str, int] = {}

    for row in models:
        env_names = json.loads(row["credential_env_json"])
        current_env = [name for name in env_names if os.environ.get(name)]
        has_secretref = secretref_available(row["provider"], env_names, secret_paths)
        signal = credential_signal(env_names, row["provider"])
        routes = route_diagnostics(row)
        profile_issues = model_profile_issues(row)
        for issue in profile_issues:
            issue_summary[issue] = issue_summary.get(issue, 0) + 1

        if not current_env:
            missing_direct_env.update(env_names)
        if "missing_route" in profile_issues or "route_needs_verification" in profile_issues or not env_names:
            unknown_routes.append(
                {
                    "model_id": row["id"],
                    "model": row["canonical_name"],
                    "provider": row["provider"],
                    "issues": profile_issues,
                }
            )

        if routes["readiness"] == "runnable_now":
            action = "use_best_route"
        elif current_env:
            action = "ready_for_standalone_test"
        elif has_secretref:
            action = "wire_secretref_or_provider_route"
        elif env_names:
            action = "add_one_missing_direct_env_key"
        else:
            action = "discover_provider_credential_route"

        rows.append(
            {
                "id": row["id"],
                "name": row["canonical_name"],
                "provider": row["provider"],
                "route": row["route"],
                "role": row["role"],
                "standalone_ready": bool(current_env),
                "secretref_hint": has_secretref,
                "current_env_names": current_env,
                "registered_env_names": env_names,
                "advisory_credential": signal.source,
                "advisory_credential_available": signal.available,
                "route_readiness": routes["readiness"],
                "best_route": routes["best_route"],
                "routes": routes["routes"],
                "promo_warnings": routes["promo_warnings"],
                "profile_issues": profile_issues,
                "next_action": action,
            }
        )

    output = {
        "db": args.db,
        "models": len(rows),
        "secret_safe": True,
        "current_env_ready": sorted({name for row in rows for name in row["current_env_names"]}),
        "missing_direct_env_names": sorted(missing_direct_env),
        "unknown_credential_routes": unknown_routes,
        "profile_issue_summary": dict(sorted(issue_summary.items())),
        "litellm": {
            "secretref_hint": any("litellm" in path.lower() for path in secret_paths),
            "configured_aliases": litellm_aliases,
            "openclaw_model_refs": openclaw_litellm_refs,
            "used_as_fit_score_input": False,
        },
        "models_detail": rows,
        "route_groups": {
            "runnable_now": [row["id"] for row in rows if row["route_readiness"] == "runnable_now"],
            "needs_key": [row["id"] for row in rows if row["route_readiness"] == "needs_key"],
            "needs_route": [row["id"] for row in rows if row["route_readiness"] == "needs_route"],
            "needs_route_discovery": [row["id"] for row in rows if row["route_readiness"] == "needs_route_discovery"],
        },
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_recommend(args: argparse.Namespace) -> int:
    task_path = Path(args.task) if args.task else Path(args.root) / "task-specs" / "paper-classification-v1.json"
    task_spec = load_json(task_path)
    run_id = args.run_id or f"{task_spec['id']}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    with connect(Path(args.db)) as conn:
        upsert_task(conn, task_spec)
        scored = []
        for row in fetch_models(conn):
            score, rationale = score_model(row, task_spec)
            scored.append((score, row, rationale))
        scored.sort(key=lambda item: item[0], reverse=True)

        if args.record:
            artifacts_dir = str(Path(args.root) / "runs" / run_id)
            Path(artifacts_dir).mkdir(parents=True, exist_ok=True)
            conn.execute(
                "INSERT OR REPLACE INTO runs (id, task_id, created_at, status, notes, artifacts_dir) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, task_spec["id"], now(), "advisory", args.notes, artifacts_dir),
            )
            conn.execute("DELETE FROM recommendations WHERE run_id = ?", (run_id,))
            for index, (score, row, rationale) in enumerate(scored[: args.limit], 1):
                conn.execute(
                    """
                    INSERT INTO recommendations (run_id, model_id, rank, score, role, rationale_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (run_id, row["id"], index, score, row["role"], json_dumps(rationale), now()),
                )
            conn.commit()

    recommendations = [
        {
            "rank": index,
            "score": score,
            "model_id": row["id"],
            "model": row["canonical_name"],
            "provider": row["provider"],
            "route": row["route"],
            "role": row["role"],
            "credential": rationale["availability"],
            "route_readiness": rationale["route_diagnostics"]["readiness"],
            "best_route": rationale["route_diagnostics"]["best_route"],
            "routes": rationale["route_diagnostics"]["routes"],
            "promo_warnings": rationale["route_diagnostics"]["promo_warnings"],
            "rationale": {
                "quality_prior": rationale["quality_prior"],
                "cost_prior": rationale["cost_prior"],
                "speed_prior": rationale["speed_prior"],
                "score_components": rationale["score_components"],
                "required_missing": rationale["required_missing"],
                "required_capability_status": rationale["required_capability_status"],
                "preferred_hits": rationale["preferred_hits"],
                "profile_issues": rationale["profile_issues"],
                "route_readiness": rationale["route_diagnostics"]["readiness"],
                "notes": rationale["notes"],
            },
        }
        for index, (score, row, rationale) in enumerate(scored[: args.limit], 1)
    ]
    result = {
        "run_id": run_id,
        "task_id": task_spec["id"],
        "advisory_only": True,
        "recommendations": recommendations,
        "route_groups": {
            "best_fit": [row["model_id"] for row in recommendations],
            "runnable_now": [row["model_id"] for row in recommendations if row["route_readiness"] == "runnable_now"],
            "needs_key": [row["model_id"] for row in recommendations if row["route_readiness"] == "needs_key"],
            "needs_route": [row["model_id"] for row in recommendations if row["route_readiness"] == "needs_route"],
            "needs_route_discovery": [row["model_id"] for row in recommendations if row["route_readiness"] == "needs_route_discovery"],
        },
        "caveat": "This is a benchmark-prior picker. Final production choice still needs local task eval results.",
    }
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_report(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    root = Path(args.root)
    with connect(db_path) as conn:
        run_id = args.run_id
        if not run_id:
            row = conn.execute("SELECT id FROM runs ORDER BY created_at DESC LIMIT 1").fetchone()
            if row is None:
                raise ValueError("no runs recorded yet")
            run_id = row["id"]
        run = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if run is None:
            raise ValueError(f"run not found: {run_id}")
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (run["task_id"],)).fetchone()
        rows = list(
            conn.execute(
                """
                SELECT
                    recommendations.rank,
                    recommendations.score,
                    recommendations.role AS recommendation_role,
                    recommendations.rationale_json,
                    models.id AS model_id,
                    models.canonical_name,
                    models.provider,
                    models.route
                FROM recommendations
                JOIN models ON models.id = recommendations.model_id
                WHERE recommendations.run_id = ?
                ORDER BY recommendations.rank
                """,
                (run_id,),
            )
        )
    if not rows:
        raise ValueError(f"run has no recommendations: {run_id}")

    report_dir = Path(args.output_dir) if args.output_dir else root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    output = Path(args.output) if args.output else report_dir / f"{run_id}.md"

    lines = [
        f"# Model a la Carte Report - {run_id}",
        "",
        f"- Task: {task['name'] if task else run['task_id']}",
        f"- Task ID: `{run['task_id']}`",
        f"- Created: {run['created_at']}",
        f"- Status: {run['status']}",
    ]
    if run["notes"]:
        lines.append(f"- Notes: {run['notes']}")
    route_groups: dict[str, list[str]] = {
        "Runnable Now": [],
        "Needs Key": [],
        "Needs Route": [],
        "Needs Route Discovery": [],
    }
    promo_warnings: list[str] = []
    for row in rows:
        rationale = json.loads(row["rationale_json"])
        route_info = rationale.get("route_diagnostics") or {}
        readiness = route_info.get("readiness")
        if readiness == "runnable_now":
            route_groups["Runnable Now"].append(row["canonical_name"])
        elif readiness == "needs_key":
            route_groups["Needs Key"].append(row["canonical_name"])
        elif readiness == "needs_route":
            route_groups["Needs Route"].append(row["canonical_name"])
        else:
            route_groups["Needs Route Discovery"].append(row["canonical_name"])
        for warning in route_info.get("promo_warnings") or []:
            warning_route = warning.get("route") or row["canonical_name"]
            promo_end = warning.get("promo_end") or "unknown"
            promo_warnings.append(f"- `{warning_route}` promo/temporary pricing should be rechecked after `{promo_end}`.")
    lines.extend(
        [
            "",
            "This is an advisory benchmark-prior recommendation. It does not replace a local task eval.",
            "",
            "## Route Readiness",
            "",
        ]
    )
    for title, names in route_groups.items():
        if names:
            lines.append(f"- **{title}:** " + ", ".join(names))
    if promo_warnings:
        lines.extend(["", "## Promotion / Price Warnings", ""])
        lines.extend(sorted(set(promo_warnings)))
    lines.extend(
        [
            "",
            "## Best Fit Ranking",
            "",
            "| Rank | Model | Provider | Role | Score | Best route now | Credential | Main rationale |",
            "|---:|---|---|---|---:|---|---|---|",
        ]
    )
    for row in rows:
        rationale = json.loads(row["rationale_json"])
        availability = rationale.get("availability", {})
        credential = availability.get("source", "unknown")
        route_info = rationale.get("route_diagnostics") or {}
        best_route = route_info.get("best_route") or {}
        if best_route:
            best_route_text = f"{best_route.get('layer')}: {best_route.get('route')} ({best_route.get('status')})"
        else:
            best_route_text = route_info.get("readiness", "unknown")
        hits = rationale.get("preferred_hits", [])
        missing = rationale.get("required_missing", [])
        parts = [
            f"quality {rationale.get('quality_prior')}",
            f"cost {rationale.get('cost_prior')}",
            f"speed {rationale.get('speed_prior')}",
        ]
        if hits:
            parts.append("hits " + ", ".join(hits))
        if missing:
            parts.append("missing " + ", ".join(missing))
        profile_issues = rationale.get("profile_issues", [])
        if profile_issues:
            parts.append("profile issues " + ", ".join(profile_issues))
        note = rationale.get("notes") or ""
        if note:
            parts.append(note)
        lines.append(
            "| {rank} | {model} | {provider} | {role} | {score:.3f} | `{best_route}` | `{credential}` | {reason} |".format(
                rank=row["rank"],
                model=row["canonical_name"],
                provider=row["provider"],
                role=row["recommendation_role"],
                score=float(row["score"]),
                best_route=str(best_route_text).replace("|", "\\|"),
                credential=credential,
                reason="; ".join(parts).replace("|", "\\|"),
            )
        )
    lines.extend(
        [
            "",
            "## Next Use",
            "",
            "- Use this report to pick live smoke-test order, not final production routing.",
            "- Add local eval metrics before changing OpenClaw defaults or running private corpora at scale.",
            "- Treat missing credentials as integration blockers, not model-quality evidence.",
        ]
    )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json_dumps({"run_id": run_id, "report": str(output)}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Model a la Carte advisory picker for task-specific price/quality selection.")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="model-selection artifact root")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite registry path")
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="create directories, registry schema, and default task spec")
    init_p.add_argument("--no-seed", action="store_true", help="do not seed default model profiles")
    init_p.set_defaults(func=lambda args: command_init(argparse.Namespace(**vars(args), seed=not args.no_seed)))

    seed_p = sub.add_parser("seed-defaults", help="upsert default benchmark-informed model profiles")
    seed_p.set_defaults(func=command_seed)

    status_p = sub.add_parser("status", help="show registry counts and secret-safe credential coverage")
    status_p.add_argument("--pretty", action="store_true")
    status_p.set_defaults(func=command_status)

    doctor_p = sub.add_parser("doctor", help="show secret-safe readiness and missing-key diagnostics")
    doctor_p.add_argument("--pretty", action="store_true")
    doctor_p.set_defaults(func=command_doctor)

    recommend_p = sub.add_parser("recommend", help="score model profiles against a task spec")
    recommend_p.add_argument("--task", help="task spec JSON path; defaults to <root>/task-specs/paper-classification-v1.json")
    recommend_p.add_argument("--limit", type=int, default=8)
    recommend_p.add_argument("--run-id")
    recommend_p.add_argument("--record", action="store_true", default=True)
    recommend_p.add_argument("--no-record", dest="record", action="store_false")
    recommend_p.add_argument("--notes", default="")
    recommend_p.add_argument("--pretty", action="store_true")
    recommend_p.set_defaults(func=command_recommend)

    report_p = sub.add_parser("report", help="render a recorded recommendation run to Markdown")
    report_p.add_argument("--run-id", help="run ID; defaults to latest run")
    report_p.add_argument("--output-dir", help="report directory; defaults to <root>/reports")
    report_p.add_argument("--output", help="explicit output Markdown path")
    report_p.set_defaults(func=command_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (OSError, sqlite3.Error, ValueError, json.JSONDecodeError) as exc:
        print(f"model-carte: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
