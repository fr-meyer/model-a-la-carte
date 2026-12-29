#!/usr/bin/env python3
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__:
    from ._version import __version__
    from .snapshots import publish_json
    from .catalog import EXTRA_ALIASES, operational_profiles, unverified_candidates
    from . import curated, evaluation
else:
    from _version import __version__
    from snapshots import publish_json
    from catalog import EXTRA_ALIASES, operational_profiles, unverified_candidates
    import curated
    import evaluation


DEFAULT_ROOT = Path(".model-carte")
DEFAULT_DB = DEFAULT_ROOT / "registry.sqlite"
DEFAULT_TASK_SPEC = DEFAULT_ROOT / "task-specs" / "paper-classification-v1.json"
OPENCLAW_SECRETS = Path.home() / ".openclaw" / "private" / "openclaw-secrets.json"
OPENCLAW_CONFIG = Path.home() / ".openclaw" / "openclaw.json"
LITELLM_CONFIG = Path.home() / ".openclaw" / "litellm" / "config.yaml"
OPENCLAW_POLICY_SCHEMA_VERSION = "model-carte.openclaw-advisory-policy.v1"
OPENCLAW_POLICY_LINT_SCHEMA_VERSION = "model-carte.openclaw-policy-lint.v1"
OPENCLAW_POLICY_LIVE_WRITE_FLAGS = (
    "registry_runs",
    "openclaw_config",
    "litellm_config",
    "gateway_config",
    "provider_routes",
    "scheduler",
)
OPENCLAW_POLICY_REQUIRED_GUARDRAILS = (
    "advisory_only",
    "no_openclaw_config_writes",
    "no_litellm_or_gateway_writes",
    "no_provider_calls",
    "requires_local_eval_before_runtime_default",
    "secret_values_omitted",
)
OPENCLAW_POLICY_FORBIDDEN_FIELD_KEYS = {
    "api_key",
    "api_keys",
    "authorization",
    "bearer_token",
    "cookie",
    "cookies",
    "messages",
    "private_corpus",
    "prompt",
    "prompts",
    "provider_payload",
    "raw_message",
    "raw_messages",
    "raw_output",
    "raw_prompt",
    "secret",
    "secret_value",
    "signed_url",
}
OPENCLAW_POLICY_FORBIDDEN_VALUE_PATTERNS = (
    (re.compile(r"sk-[A-Za-z0-9_-]{12,}"), "openai-style key material"),
    (re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE), "bearer token material"),
    (re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"), "private key material"),
)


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

CREATE TABLE IF NOT EXISTS aa_imports (
    instant TEXT NOT NULL,
    digest TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    PRIMARY KEY (instant, sequence, digest)
);

CREATE TABLE IF NOT EXISTS run_context (
    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    task_json TEXT NOT NULL,
    summary_json TEXT NOT NULL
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

CREATE TABLE IF NOT EXISTS eval_result_sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id TEXT NOT NULL,
    eval_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_url TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    raw_path TEXT,
    case_count INTEGER,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_result_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    result_set_id INTEGER NOT NULL,
    profile_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    score REAL NOT NULL,
    unit TEXT,
    case_count INTEGER,
    pass_count INTEGER,
    extracted_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(result_set_id) REFERENCES eval_result_sets(id),
    FOREIGN KEY(model_id) REFERENCES models(id)
);

CREATE TABLE IF NOT EXISTS pricing_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    raw_path TEXT,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pricing_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_id TEXT NOT NULL,
    source_id INTEGER NOT NULL,
    source_model_id TEXT NOT NULL,
    route TEXT,
    provider TEXT,
    captured_at TEXT NOT NULL,
    source_url TEXT NOT NULL,
    currency TEXT NOT NULL,
    unit TEXT NOT NULL,
    input_price_per_million REAL,
    output_price_per_million REAL,
    promo INTEGER NOT NULL DEFAULT 0,
    promo_end TEXT,
    regular_input_price_per_million REAL,
    regular_output_price_per_million REAL,
    status TEXT NOT NULL,
    notes TEXT,
    raw_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(model_id) REFERENCES models(id),
    FOREIGN KEY(source_id) REFERENCES pricing_sources(id)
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
    *unverified_candidates(),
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
        "capabilities": [
            "long_context",
            "structured_json",
            "document_reasoning",
            "fast",
            "tool_calling",
            "coding",
            "repo_review",
            "vision",
            "ocr",
            "screenshot_review",
            "translation",
            "multilingual",
        ],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Strong value candidate from AA/Arena/Terminal-Bench; local route-health sees litellm/gemini-flash runnable and Google docs position Gemini 3.5 Flash for agentic/coding loops.",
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
        "capabilities": [
            "long_context",
            "structured_json",
            "document_reasoning",
            "tool_calling",
            "coding",
            "repo_review",
            "translation",
            "multilingual",
            "low_cost",
        ],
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
        "capabilities": ["long_context", "structured_json", "document_reasoning", "translation", "multilingual", "open_weight_candidate"],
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
        "capabilities": ["long_context", "structured_json", "translation", "multilingual", "low_cost"],
        "credential_env": ["DEEPSEEK_API_KEY"],
        "notes": "Very attractive price/performance; requires a direct provider key.",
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
        "capabilities": ["long_context", "structured_json", "translation", "multilingual", "low_cost"],
        "credential_env": ["MINIMAX_API_KEY"],
        "notes": "Cheap challenger with good broad benchmark signal; requires a direct provider key.",
    },
    {
        "id": "mistral-medium-3-5",
        "canonical_name": "Mistral Medium 3.5",
        "provider": "mistral",
        "route": "mistral/mistral-medium-3.5",
        "role": "balanced_reader",
        "status": "available_if_key",
        "context_tokens": 131_072,
        "input_price_per_million": 0.4,
        "output_price_per_million": 2.0,
        "quality_prior": 80,
        "speed_prior": 70,
        "cost_prior": 82,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "coding", "repo_review", "translation", "multilingual", "low_cost"],
        "credential_env": ["MISTRAL_API_KEY"],
        "notes": "Mistral benchmark/pricing profile added for source matching; local route readiness should be verified before live task evals.",
    },
    {
        "id": "kimi-k2-6",
        "canonical_name": "Kimi K2.6",
        "provider": "moonshot",
        "route": "moonshot/kimi-k2.6",
        "role": "frontier_reader",
        "status": "available_if_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 0.6,
        "output_price_per_million": 2.5,
        "quality_prior": 84,
        "speed_prior": 58,
        "cost_prior": 78,
        "capabilities": ["long_context", "structured_json", "document_reasoning", "reasoning", "coding", "repo_review", "translation", "multilingual"],
        "credential_env": ["MOONSHOT_API_KEY", "KIMI_API_KEY"],
        "notes": "Moonshot Kimi profile added for benchmark/pricing source matching; direct route remains unverified.",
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
        "capabilities": ["long_context", "structured_json", "document_reasoning", "reasoning", "tool_calling", "coding", "repo_review", "low_cost"],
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
        "capabilities": ["long_context", "structured_json", "document_reasoning", "reasoning", "translation", "multilingual", "low_cost"],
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
        "input_price_per_million": 5.0,
        "output_price_per_million": 25.0,
        "quality_prior": 94,
        "speed_prior": 48,
        "cost_prior": 45,
        "capabilities": [
            "long_context",
            "structured_json",
            "judge",
            "document_reasoning",
            "reasoning",
            "tool_calling",
            "coding",
            "repo_review",
            "vision",
            "ocr",
            "screenshot_review",
            "translation",
            "multilingual",
            "risky_action_verification",
        ],
        "credential_env": ["ANTHROPIC_API_KEY"],
        "notes": "Premium adjudicator candidate; current Anthropic pricing page lists Claude Opus 4.8 at $5 input / $25 output per MTok. Requires a direct Anthropic API key.",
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
        "capabilities": [
            "long_context",
            "structured_json",
            "judge",
            "document_reasoning",
            "reasoning",
            "tool_calling",
            "coding",
            "repo_review",
            "vision",
            "ocr",
            "screenshot_review",
            "translation",
            "multilingual",
            "risky_action_verification",
        ],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "Premium OpenAI adjudicator candidate; requires a direct OpenAI API key. Interactive account auth is not the same as an API key for this harness.",
    },
    {
        "id": "claude-sonnet-4-6-max",
        "canonical_name": "Claude Sonnet 4.6 max",
        "provider": "anthropic",
        "route": "anthropic/claude-sonnet-4.6",
        "role": "balanced_reader",
        "status": "needs_key",
        "context_tokens": 1_000_000,
        "input_price_per_million": 3.0,
        "output_price_per_million": 15.0,
        "quality_prior": 82,
        "speed_prior": 52,
        "cost_prior": 60,
        "capabilities": [
            "long_context",
            "structured_json",
            "document_reasoning",
            "tool_calling",
            "coding",
            "repo_review",
            "vision",
            "ocr",
            "screenshot_review",
            "translation",
            "multilingual",
        ],
        "credential_env": ["ANTHROPIC_API_KEY"],
        "notes": "Balanced Anthropic candidate; current Anthropic pricing page lists Claude Sonnet 4.6 at $3 input / $15 output per MTok. Requires a direct provider key.",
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
        "capabilities": ["long_context", "structured_json", "cheap_extraction", "translation", "multilingual", "low_cost"],
        "credential_env": ["DEEPSEEK_API_KEY"],
        "notes": "Cheap extractor candidate; requires a direct provider key.",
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
        "capabilities": ["long_context", "structured_json", "cheap_extraction", "translation", "multilingual", "low_cost"],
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
        "capabilities": ["structured_json", "cheap_extraction", "fast", "tool_calling", "coding", "repo_review", "translation", "multilingual"],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "OpenAI cheap extractor baseline; requires a direct provider key.",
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
        "capabilities": [
            "long_context",
            "structured_json",
            "cheap_extraction",
            "fast",
            "tool_calling",
            "vision",
            "ocr",
            "screenshot_review",
            "translation",
            "multilingual",
        ],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Cheap Gemini baseline; the live runtime resolver previously had issues with this alias, so provider route must be verified.",
    },
    {
        "id": "gemini-embedding-001",
        "canonical_name": "Gemini Embedding 001",
        "provider": "google",
        "route": "google/gemini-embedding-001",
        "role": "embedding_retriever",
        "status": "available_if_key",
        "context_tokens": 2_048,
        "input_price_per_million": 0.15,
        "output_price_per_million": 0.0,
        "quality_prior": 82,
        "speed_prior": 78,
        "cost_prior": 78,
        "capabilities": ["embeddings", "retrieval", "multilingual", "low_cost"],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Current current embedding baseline through the local LiteLLM alias; compare before changing runtime retrieval defaults.",
    },
    {
        "id": "mistral-embed",
        "canonical_name": "Mistral Embed",
        "provider": "mistral",
        "route": "mistral/mistral-embed",
        "role": "embedding_retriever",
        "status": "available_if_key",
        "context_tokens": 8_192,
        "input_price_per_million": 0.10,
        "output_price_per_million": 0.0,
        "quality_prior": 76,
        "speed_prior": 76,
        "cost_prior": 84,
        "capabilities": ["embeddings", "retrieval", "multilingual", "low_cost"],
        "credential_env": ["MISTRAL_API_KEY"],
        "notes": "First alternative to the Gemini memory baseline because Mistral credentials can be wired separately.",
    },
    {
        "id": "codestral-embed-2505",
        "canonical_name": "Codestral Embed 2505",
        "provider": "mistral",
        "route": "mistral/codestral-embed-2505",
        "role": "embedding_retriever",
        "status": "available_if_key",
        "context_tokens": 8_192,
        "input_price_per_million": 0.15,
        "output_price_per_million": 0.0,
        "quality_prior": 80,
        "speed_prior": 72,
        "cost_prior": 78,
        "capabilities": ["embeddings", "retrieval", "code_retrieval", "low_cost"],
        "credential_env": ["MISTRAL_API_KEY"],
        "notes": "Code-memory specialist candidate; evaluate separately from natural-language memory retrieval.",
    },
    {
        "id": "text-embedding-3-small",
        "canonical_name": "OpenAI text-embedding-3-small",
        "provider": "openai",
        "route": "openai/text-embedding-3-small",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 8_191,
        "input_price_per_million": 0.02,
        "output_price_per_million": 0.0,
        "quality_prior": 78,
        "speed_prior": 82,
        "cost_prior": 98,
        "capabilities": ["embeddings", "retrieval", "multilingual", "low_cost"],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "Very cheap OpenAI embedding baseline; requires a direct OpenAI API key.",
    },
    {
        "id": "text-embedding-3-large",
        "canonical_name": "OpenAI text-embedding-3-large",
        "provider": "openai",
        "route": "openai/text-embedding-3-large",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 8_191,
        "input_price_per_million": 0.13,
        "output_price_per_million": 0.0,
        "quality_prior": 86,
        "speed_prior": 70,
        "cost_prior": 80,
        "capabilities": ["embeddings", "retrieval", "multilingual", "high_quality"],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "Premium OpenAI embedding candidate for quality-sensitive retrieval; requires a direct OpenAI API key.",
    },
    {
        "id": "voyage-4-lite",
        "canonical_name": "Voyage 4 Lite",
        "provider": "voyage",
        "route": "voyage/voyage-4-lite",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 32_000,
        "input_price_per_million": 0.02,
        "output_price_per_million": 0.0,
        "quality_prior": 80,
        "speed_prior": 84,
        "cost_prior": 98,
        "capabilities": ["embeddings", "retrieval", "multilingual", "low_cost"],
        "credential_env": ["VOYAGE_API_KEY"],
        "notes": "Lowest-cost Voyage 4 candidate; useful to test whether Voyage quality holds at the cheap tier.",
    },
    {
        "id": "voyage-4",
        "canonical_name": "Voyage 4",
        "provider": "voyage",
        "route": "voyage/voyage-4",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 32_000,
        "input_price_per_million": 0.06,
        "output_price_per_million": 0.0,
        "quality_prior": 86,
        "speed_prior": 78,
        "cost_prior": 90,
        "capabilities": ["embeddings", "retrieval", "multilingual", "low_cost", "high_quality"],
        "credential_env": ["VOYAGE_API_KEY"],
        "notes": "Balanced Voyage 4 candidate for RAG retrieval.",
    },
    {
        "id": "voyage-4-large",
        "canonical_name": "Voyage 4 Large",
        "provider": "voyage",
        "route": "voyage/voyage-4-large",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 32_000,
        "input_price_per_million": 0.12,
        "output_price_per_million": 0.0,
        "quality_prior": 90,
        "speed_prior": 68,
        "cost_prior": 82,
        "capabilities": ["embeddings", "retrieval", "multilingual", "high_quality"],
        "credential_env": ["VOYAGE_API_KEY"],
        "notes": "Best-quality Voyage 4 candidate; use as a retrieval-quality ceiling before considering reranking.",
    },
    {
        "id": "qwen-text-embedding-v4",
        "canonical_name": "Qwen text-embedding-v4",
        "provider": "dashscope",
        "route": "dashscope/text-embedding-v4",
        "role": "embedding_retriever",
        "status": "available_if_key",
        "context_tokens": 8_192,
        "input_price_per_million": 0.07,
        "output_price_per_million": 0.0,
        "quality_prior": 84,
        "speed_prior": 76,
        "cost_prior": 88,
        "capabilities": ["embeddings", "retrieval", "multilingual", "code_retrieval", "low_cost"],
        "credential_env": ["DASHSCOPE_API_KEY", "QWEN_API_KEY"],
        "notes": "Qwen/DashScope embedding candidate; OpenAI-compatible endpoint should make LiteLLM wiring feasible.",
    },
    {
        "id": "cohere-embed-v4",
        "canonical_name": "Cohere Embed v4",
        "provider": "cohere",
        "route": "cohere/embed-v4.0",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 128_000,
        "input_price_per_million": 0.12,
        "output_price_per_million": 0.0,
        "quality_prior": 84,
        "speed_prior": 74,
        "cost_prior": 82,
        "capabilities": ["embeddings", "retrieval", "multilingual", "multimodal", "high_quality"],
        "credential_env": ["COHERE_API_KEY"],
        "notes": "Second-wave enterprise retrieval candidate; especially interesting if paired later with Cohere rerank.",
    },
    {
        "id": "jina-embeddings-v4",
        "canonical_name": "Jina Embeddings v4",
        "provider": "jina",
        "route": "jina/jina-embeddings-v4",
        "role": "embedding_retriever",
        "status": "needs_key",
        "context_tokens": 32_768,
        "input_price_per_million": 0.05,
        "output_price_per_million": 0.0,
        "quality_prior": 82,
        "speed_prior": 68,
        "cost_prior": 92,
        "capabilities": ["embeddings", "retrieval", "multilingual", "multimodal", "code_retrieval", "visual_document_retrieval", "low_cost"],
        "credential_env": ["JINA_API_KEY"],
        "notes": "Optional multimodal/document-retrieval candidate; seeded price is advisory and should be refreshed from the Jina dashboard before production use.",
    },
    {
        "id": "gpt-image-2-edit",
        "canonical_name": "GPT Image 2 Edit",
        "provider": "openai",
        "route": "openai/gpt-image-2",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 94,
        "speed_prior": 64,
        "cost_prior": 55,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "preserve_landmarks", "commercial_use", "api_only", "high_quality"],
        "credential_env": ["OPENAI_API_KEY"],
        "notes": "Premium direct image-editing baseline; use for hard cleanup if price is acceptable.",
    },
    {
        "id": "gemini-3-pro-image-edit",
        "canonical_name": "Nano Banana Pro / Gemini 3 Pro Image",
        "provider": "google",
        "route": "google/gemini-3-pro-image-preview",
        "role": "image_editor",
        "status": "available_if_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 92,
        "speed_prior": 70,
        "cost_prior": 62,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "multilingual", "preserve_landmarks", "commercial_use", "api_only", "high_quality"],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "High-quality Gemini image-editing candidate; especially interesting for bilingual visual work after deterministic text overlays.",
    },
    {
        "id": "gemini-3-1-flash-image-edit",
        "canonical_name": "Nano Banana 2 / Gemini 3.1 Flash Image",
        "provider": "google",
        "route": "google/gemini-3.1-flash-image",
        "role": "image_editor",
        "status": "available_if_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 91,
        "speed_prior": 82,
        "cost_prior": 82,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "multilingual", "preserve_landmarks", "low_cost", "commercial_use", "api_only", "high_quality"],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Current all-around Gemini image-editing candidate; start here when price/quality matters more than absolute lowest cost.",
    },
    {
        "id": "gemini-2-5-flash-image-edit",
        "canonical_name": "Nano Banana / Gemini 2.5 Flash Image",
        "provider": "google",
        "route": "google/gemini-2.5-flash-image",
        "role": "image_editor",
        "status": "available_if_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 87,
        "speed_prior": 82,
        "cost_prior": 82,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "multilingual", "preserve_landmarks", "low_cost", "commercial_use", "api_only"],
        "credential_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "notes": "Fast/value Gemini image-editing candidate; likely first Google route to try when a Gemini key is already available.",
    },
    {
        "id": "flux-1-kontext-pro",
        "canonical_name": "FLUX.1 Kontext Pro",
        "provider": "bfl",
        "route": "bfl/flux-1-kontext-pro",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 86,
        "speed_prior": 78,
        "cost_prior": 76,
        "capabilities": ["image_editing", "inpainting", "object_removal", "image_generation", "preserve_landmarks", "commercial_use", "api_only"],
        "credential_env": ["BFL_API_KEY"],
        "notes": "Direct Black Forest Labs editing candidate; compare direct BFL pricing against hosted aggregator routes.",
    },
    {
        "id": "flux-1-kontext-max",
        "canonical_name": "FLUX.1 Kontext Max",
        "provider": "bfl",
        "route": "bfl/flux-1-kontext-max",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 89,
        "speed_prior": 68,
        "cost_prior": 58,
        "capabilities": ["image_editing", "inpainting", "object_removal", "image_generation", "preserve_landmarks", "commercial_use", "api_only", "high_quality"],
        "credential_env": ["BFL_API_KEY"],
        "notes": "Higher-quality FLUX Kontext route for difficult edits if the Pro tier is not good enough.",
    },
    {
        "id": "stability-stable-image-edit",
        "canonical_name": "Stability Stable Image Edit",
        "provider": "stability",
        "route": "stability/stable-image/edit",
        "role": "image_cleanup_specialist",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 80,
        "speed_prior": 76,
        "cost_prior": 78,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "commercial_use", "api_only"],
        "credential_env": ["STABILITY_API_KEY"],
        "notes": "Credit-billed Stability editing baseline for cleanup, inpainting, and generative fill.",
    },
    {
        "id": "qwen-image-edit-plus",
        "canonical_name": "Qwen Image Edit Plus",
        "provider": "dashscope",
        "route": "dashscope/qwen-image-edit-plus",
        "role": "image_editor",
        "status": "available_if_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 88,
        "speed_prior": 72,
        "cost_prior": 84,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "multilingual", "preserve_landmarks", "low_cost", "commercial_use", "api_only"],
        "credential_env": ["DASHSCOPE_API_KEY", "QWEN_API_KEY"],
        "notes": "Alibaba/Qwen value editing candidate; strong candidate for text/object cleanup and bilingual visual assets.",
    },
    {
        "id": "qwen-image-edit-max",
        "canonical_name": "Qwen Image Edit Max",
        "provider": "dashscope",
        "route": "dashscope/qwen-image-edit-max",
        "role": "image_editor",
        "status": "available_if_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 91,
        "speed_prior": 64,
        "cost_prior": 64,
        "capabilities": ["image_editing", "inpainting", "object_removal", "text_removal", "image_generation", "multilingual", "preserve_landmarks", "commercial_use", "api_only", "high_quality"],
        "credential_env": ["DASHSCOPE_API_KEY", "QWEN_API_KEY"],
        "notes": "Higher-quality Qwen editing candidate for hard real-photo cleanup if Plus is insufficient.",
    },
    {
        "id": "seededit-3-0",
        "canonical_name": "ByteDance SeedEdit 3.0",
        "provider": "bytedance",
        "route": "bytedance/seededit-3.0",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 87,
        "speed_prior": 68,
        "cost_prior": 72,
        "capabilities": ["image_editing", "inpainting", "object_removal", "image_generation", "preserve_landmarks", "api_only"],
        "credential_env": ["VOLCENGINE_API_KEY", "BYTEPLUS_API_KEY", "SEED_API_KEY"],
        "notes": "ByteDance image-editing candidate; likely evaluated through direct BytePlus/Volcengine or a temporary aggregator route.",
    },
    {
        "id": "hunyuan-image-3-instruct",
        "canonical_name": "HunyuanImage 3.0 Instruct",
        "provider": "tencent",
        "route": "tencent/hunyuan-image-3.0-instruct",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 90,
        "speed_prior": 58,
        "cost_prior": 68,
        "capabilities": ["image_editing", "inpainting", "image_generation", "multilingual", "preserve_landmarks", "open_weight_candidate", "api_only", "high_quality"],
        "credential_env": ["TENCENTCLOUD_SECRET_ID", "HUNYUAN_API_KEY"],
        "notes": "Tencent/open-weight image editing candidate; keep hosted API route separate from any future self-host evaluation.",
    },
    {
        "id": "kling-kolors-inpainting",
        "canonical_name": "Kling / Kolors Inpainting",
        "provider": "kuaishou",
        "route": "kling/kolors-inpainting",
        "role": "image_cleanup_specialist",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 78,
        "speed_prior": 70,
        "cost_prior": 74,
        "capabilities": ["image_editing", "inpainting", "object_removal", "image_generation", "api_only"],
        "credential_env": ["KLING_API_KEY", "KUAISHOU_API_KEY"],
        "notes": "Kuaishou/Kling cleanup candidate; include only if API access is straightforward.",
    },
    {
        "id": "bria-fibo-edit",
        "canonical_name": "Bria Fibo Edit",
        "provider": "bria",
        "route": "bria/fibo-edit",
        "role": "image_cleanup_specialist",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 78,
        "speed_prior": 78,
        "cost_prior": 84,
        "capabilities": ["image_editing", "inpainting", "object_removal", "background_removal", "commercial_use", "api_only", "licensed_data"],
        "credential_env": ["BRIA_API_KEY"],
        "notes": "Commercial-use-friendly editing candidate with licensed-data positioning.",
    },
    {
        "id": "recraft-v4-image-edit",
        "canonical_name": "Recraft V4 Image Edit",
        "provider": "recraft",
        "route": "recraft/recraft-v4-image-edit",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 80,
        "speed_prior": 76,
        "cost_prior": 80,
        "capabilities": ["image_editing", "image_generation", "brand_asset", "commercial_use", "api_only"],
        "credential_env": ["RECRAFT_API_KEY"],
        "notes": "European/brand-asset candidate; useful if the workflow later needs polished icons or vector-adjacent assets.",
    },
    {
        "id": "photoroom-image-editing-api",
        "canonical_name": "Photoroom Image Editing API",
        "provider": "photoroom",
        "route": "photoroom/image-editing-api",
        "role": "image_cleanup_specialist",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 76,
        "speed_prior": 86,
        "cost_prior": 76,
        "capabilities": ["image_editing", "object_removal", "background_removal", "photo_cleanup", "commercial_use", "api_only"],
        "credential_env": ["PHOTOROOM_API_KEY"],
        "notes": "Production photo-editing API candidate for fast deterministic-ish cleanup tasks.",
    },
    {
        "id": "clipdrop-remove-text",
        "canonical_name": "Clipdrop Text Removal / Cleanup",
        "provider": "clipdrop",
        "route": "clipdrop/remove-text",
        "role": "image_cleanup_specialist",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 72,
        "speed_prior": 86,
        "cost_prior": 86,
        "capabilities": ["image_editing", "text_removal", "object_removal", "background_removal", "photo_cleanup", "api_only", "low_cost"],
        "credential_env": ["CLIPDROP_API_KEY"],
        "notes": "Specialized cleanup/text-removal baseline; valuable as a cheap tool-specific comparator.",
    },
    {
        "id": "ideogram-instructional-edit",
        "canonical_name": "Ideogram Instructional Edit",
        "provider": "ideogram",
        "route": "ideogram/instructional-edit",
        "role": "image_editor",
        "status": "needs_key",
        "context_tokens": 0,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "quality_prior": 82,
        "speed_prior": 74,
        "cost_prior": 54,
        "capabilities": ["image_editing", "instructional_editing", "image_generation", "text_rendering", "commercial_use", "api_only"],
        "credential_env": ["IDEOGRAM_API_KEY"],
        "notes": "Instructional edit comparator; not first choice for pure cleanup, but useful for typography-sensitive visual changes.",
    },
]


DEFAULT_TASK: dict[str, Any] = {
    "id": "paper-classification-v1",
    "name": "Zotero/PageIndex paper classification gate",
    "task_family": "document_classification",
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
        "local_case_allowed_providers": ["google", "dashscope", "openai", "anthropic", "zai", "deepseek", "minimax"],
        "advisory_only": True,
    },
    "benchmark_selectors": [
        {
            "id": "aa-intelligence",
            "benchmark": "Artificial Analysis language models",
            "metrics": ["artificial_analysis_intelligence_index"],
            "use": "general reasoning prior for source-backed paper triage",
        },
        {
            "id": "openrouter-aa",
            "benchmark": "OpenRouter Artificial Analysis aggregate",
            "metrics": ["intelligence_index"],
            "use": "cross-check imported benchmark priors against route catalog aliases",
        },
        {
            "id": "local-paper-classification",
            "benchmark": "local eval",
            "metrics": ["schema_validity", "label_accuracy", "evidence_grounding"],
            "use": "highest-weight evidence once sanitized cases exist",
        },
    ],
}


def task_spec(
    *,
    id: str,
    name: str,
    task_family: str,
    task_type: str,
    description: str,
    required_capabilities: list[str],
    preferred_capabilities: list[str],
    preferred_roles: list[str],
    weights: dict[str, float],
    benchmark_selectors: list[dict[str, Any]],
    max_input_price: float = 8.0,
    max_output_price: float = 8.0,
) -> dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "task_family": task_family,
        "task_type": task_type,
        "description": description,
        "required_capabilities": required_capabilities,
        "preferred_capabilities": preferred_capabilities,
        "preferred_roles": preferred_roles,
        "weights": weights,
        "constraints": {
            "max_input_price_per_million": max_input_price,
            "max_output_price_per_million": max_output_price,
            "advisory_only": True,
        },
        "benchmark_selectors": benchmark_selectors,
    }


DEFAULT_TASK_SPECS: dict[str, dict[str, Any]] = {
    DEFAULT_TASK["id"]: DEFAULT_TASK,
    "openclaw-repo-review-v1": task_spec(
        id="openclaw-repo-review-v1",
        name="OpenClaw repository review",
        task_family="openclaw_repo_review",
        task_type="repo_review",
        description="Choose models for Speculoos/Mergeguez-style repository review, diff risk assessment, and codebase maintenance.",
        required_capabilities=["structured_json", "coding", "repo_review"],
        preferred_capabilities=["tool_calling", "reasoning", "judge", "long_context"],
        preferred_roles=["agentic_tool_coder", "premium_judge", "balanced_reader", "frontier_reader"],
        weights={"quality": 0.58, "cost": 0.14, "speed": 0.10, "capability": 0.18},
        benchmark_selectors=[
            {"id": "swe-bench-verified", "benchmark": "SWE-bench Verified", "metrics": ["pass_rate"], "use": "coding-fix prior"},
            {"id": "terminal-bench", "benchmark": "Terminal-Bench", "metrics": ["success_rate"], "use": "shell/repo workflow prior"},
            {"id": "cursorbench", "benchmark": "CursorBench", "metrics": ["success_rate"], "use": "vendor-controlled advisory evidence; compare only within the same version", "version_required": True, "source_date_required": True, "advisory_only": True},
            {"id": "local-speculoos-review", "benchmark": "local eval", "metrics": ["finding_precision", "false_positive_rate", "merge_safety"], "use": "highest-weight OpenClaw review evidence"},
        ],
    ),
    "openclaw-ocr-doc-extraction-v1": task_spec(
        id="openclaw-ocr-doc-extraction-v1",
        name="OpenClaw OCR and document extraction",
        task_family="openclaw_ocr_doc_extraction",
        task_type="document_extraction",
        description="Choose models for Millefeuille/OpenKB-style OCR, field extraction, and structured handoff checks.",
        required_capabilities=["structured_json", "document_reasoning", "ocr"],
        preferred_capabilities=["vision", "long_context", "low_cost"],
        preferred_roles=["balanced_reader", "frontier_reader", "premium_judge", "cheap_extractor"],
        weights={"quality": 0.55, "cost": 0.20, "speed": 0.08, "capability": 0.17},
        benchmark_selectors=[
            {"id": "ocrbench", "benchmark": "OCRBench", "metrics": ["ocr_accuracy"], "use": "OCR prior"},
            {"id": "docvqa", "benchmark": "DocVQA", "metrics": ["answer_accuracy"], "use": "document understanding prior"},
            {"id": "local-millefeuille-handoff", "benchmark": "local eval", "metrics": ["field_f1", "schema_validity", "source_byte_match"], "use": "highest-weight OpenKB/Millefeuille evidence"},
        ],
    ),
    "openclaw-paper-classification-v1": task_spec(
        id="openclaw-paper-classification-v1",
        name="OpenClaw paper classification",
        task_family="openclaw_paper_classification",
        task_type="document_classification",
        description="Choose models for taxonomy-backed paper classification and source-grounded misclassification review.",
        required_capabilities=["structured_json", "document_reasoning"],
        preferred_capabilities=["long_context", "judge", "low_cost", "multilingual"],
        preferred_roles=["frontier_reader", "balanced_reader", "low_cost_reader", "premium_judge"],
        weights={"quality": 0.52, "cost": 0.24, "speed": 0.10, "capability": 0.14},
        benchmark_selectors=[
            {"id": "aa-intelligence", "benchmark": "Artificial Analysis language models", "metrics": ["artificial_analysis_intelligence_index"], "use": "general reasoning prior"},
            {"id": "longbench", "benchmark": "LongBench / long-context QA", "metrics": ["qa_accuracy", "retrieval_accuracy"], "use": "long-document evidence prior"},
            {"id": "local-taxonomy-classification", "benchmark": "local eval", "metrics": ["label_accuracy", "evidence_grounding", "taxonomy_fit"], "use": "highest-weight taxonomy evidence"},
        ],
        max_input_price=5.0,
        max_output_price=5.0,
    ),
    "openclaw-cheap-subagent-v1": task_spec(
        id="openclaw-cheap-subagent-v1",
        name="OpenClaw cheap subagent",
        task_family="openclaw_cheap_subagent",
        task_type="subagent",
        description="Choose low-cost models for bounded subagent extraction, triage, and repetitive support work.",
        required_capabilities=["structured_json", "low_cost"],
        preferred_capabilities=["cheap_extraction", "fast", "long_context", "translation"],
        preferred_roles=["cheap_extractor", "low_cost_reader", "balanced_reader"],
        weights={"quality": 0.30, "cost": 0.42, "speed": 0.16, "capability": 0.12},
        benchmark_selectors=[
            {"id": "aa-cost-performance", "benchmark": "Artificial Analysis price/performance", "metrics": ["quality_per_dollar"], "use": "budget prior"},
            {"id": "local-subagent-triage", "benchmark": "local eval", "metrics": ["schema_validity", "useful_hits_per_cost", "retry_rate"], "use": "highest-weight cheap subagent evidence"},
        ],
        max_input_price=1.5,
        max_output_price=3.0,
    ),
    "openclaw-risky-action-verifier-v1": task_spec(
        id="openclaw-risky-action-verifier-v1",
        name="OpenClaw risky-action verifier",
        task_family="openclaw_risky_action_verifier",
        task_type="adjudication",
        description="Choose models for preflight checks before external writes, credential-sensitive actions, merges, or runtime changes.",
        required_capabilities=["structured_json", "judge", "risky_action_verification"],
        preferred_capabilities=["reasoning", "document_reasoning", "long_context", "tool_calling"],
        preferred_roles=["premium_judge", "frontier_reader"],
        weights={"quality": 0.72, "cost": 0.06, "speed": 0.06, "capability": 0.16},
        benchmark_selectors=[
            {"id": "hle", "benchmark": "Humanity's Last Exam / expert QA", "metrics": ["accuracy"], "use": "hard-reasoning prior"},
            {"id": "arena-hard", "benchmark": "Arena-Hard / pairwise judging", "metrics": ["win_rate"], "use": "judgment prior"},
            {"id": "local-action-preflight", "benchmark": "local eval", "metrics": ["blocked_bad_action_rate", "allowed_good_action_rate", "rationale_quality"], "use": "highest-weight risky-action evidence"},
        ],
    ),
    "openclaw-translation-v1": task_spec(
        id="openclaw-translation-v1",
        name="OpenClaw translation",
        task_family="openclaw_translation",
        task_type="translation",
        description="Choose models for French/English/Korean translation, terminology normalization, and bilingual extraction.",
        required_capabilities=["structured_json", "translation"],
        preferred_capabilities=["multilingual", "low_cost", "document_reasoning", "fast"],
        preferred_roles=["balanced_reader", "low_cost_reader", "frontier_reader", "cheap_extractor"],
        weights={"quality": 0.45, "cost": 0.26, "speed": 0.14, "capability": 0.15},
        benchmark_selectors=[
            {"id": "wmt", "benchmark": "WMT", "metrics": ["translation_quality"], "use": "translation prior"},
            {"id": "flores-200", "benchmark": "FLORES-200", "metrics": ["multilingual_accuracy"], "use": "multilingual coverage prior"},
            {"id": "local-fr-en-ko", "benchmark": "local eval", "metrics": ["meaning_preservation", "terminology_accuracy", "tone_fit"], "use": "highest-weight OpenClaw translation evidence"},
        ],
    ),
    "openclaw-ui-screenshot-review-v1": task_spec(
        id="openclaw-ui-screenshot-review-v1",
        name="OpenClaw UI screenshot review",
        task_family="openclaw_ui_screenshot_review",
        task_type="visual_review",
        description="Choose models for screenshot-based UI/design review, OCR of visible labels, and responsive-layout checks.",
        required_capabilities=["structured_json", "vision", "screenshot_review"],
        preferred_capabilities=["ocr", "document_reasoning", "judge", "fast"],
        preferred_roles=["balanced_reader", "premium_judge", "frontier_reader"],
        weights={"quality": 0.57, "cost": 0.16, "speed": 0.10, "capability": 0.17},
        benchmark_selectors=[
            {"id": "mmmu-visual-reasoning", "benchmark": "MMMU / visual reasoning", "metrics": ["accuracy"], "use": "visual reasoning prior"},
            {"id": "ocrbench", "benchmark": "OCRBench", "metrics": ["ocr_accuracy"], "use": "visible-text prior"},
            {"id": "local-ui-screenshot-review", "benchmark": "local eval", "metrics": ["layout_issue_recall", "false_positive_rate", "text_readability"], "use": "highest-weight UI review evidence"},
        ],
    ),
    "coding-v1": task_spec(
        id="coding-v1",
        name="Coding and code-review model selection",
        task_family="coding",
        task_type="coding",
        description="Choose models for implementation, code review, and repository maintenance tasks.",
        required_capabilities=["structured_json", "coding"],
        preferred_capabilities=["tool_calling", "reasoning", "fast"],
        preferred_roles=["agentic_tool_coder", "frontier_reader", "premium_judge", "balanced_reader"],
        weights={"quality": 0.55, "cost": 0.18, "speed": 0.17, "capability": 0.10},
        benchmark_selectors=[
            {"id": "swe-bench-verified", "benchmark": "SWE-bench Verified", "metrics": ["pass_rate"], "use": "coding-fix prior"},
            {"id": "terminal-bench", "benchmark": "Terminal-Bench", "metrics": ["success_rate"], "use": "shell/tool coding prior"},
            {"id": "cursorbench", "benchmark": "CursorBench", "metrics": ["success_rate"], "use": "vendor-controlled advisory evidence; compare only within the same version", "version_required": True, "source_date_required": True, "advisory_only": True},
            {"id": "aa-coding", "benchmark": "Artificial Analysis coding index", "metrics": ["artificial_analysis_coding_index"], "use": "broad coding prior"},
            {"id": "local-repo-smoke", "benchmark": "local eval", "metrics": ["tests_passed", "diff_validity"], "use": "highest-weight evidence before trusting a coding route"},
        ],
    ),
    "long-context-research-v1": task_spec(
        id="long-context-research-v1",
        name="Long-context research synthesis",
        task_family="long_context_research",
        task_type="research_synthesis",
        description="Choose models for long-document reading, evidence synthesis, and source-grounded research reports.",
        required_capabilities=["long_context", "document_reasoning", "structured_json"],
        preferred_capabilities=["judge", "low_cost"],
        preferred_roles=["frontier_reader", "balanced_reader", "premium_judge", "low_cost_reader"],
        weights={"quality": 0.58, "cost": 0.20, "speed": 0.10, "capability": 0.12},
        benchmark_selectors=[
            {"id": "longbench", "benchmark": "LongBench / long-context QA", "metrics": ["qa_accuracy", "retrieval_accuracy"], "use": "long-context prior"},
            {"id": "ruler", "benchmark": "RULER", "metrics": ["needle_retrieval", "multi_hop"], "use": "context-window reliability prior"},
            {"id": "aa-intelligence", "benchmark": "Artificial Analysis intelligence index", "metrics": ["artificial_analysis_intelligence_index"], "use": "general reasoning prior"},
            {"id": "local-source-grounding", "benchmark": "local eval", "metrics": ["citation_precision", "answer_grounding"], "use": "highest-weight evidence for non-committed corpora"},
        ],
    ),
    "tool-use-v1": task_spec(
        id="tool-use-v1",
        name="Tool-use and agentic workflow selection",
        task_family="tool_use",
        task_type="tool_use",
        description="Choose models for function calling, CLI/tool orchestration, and agentic workflows.",
        required_capabilities=["tool_calling", "structured_json"],
        preferred_capabilities=["reasoning", "coding", "fast"],
        preferred_roles=["agentic_tool_coder", "frontier_reader", "premium_judge"],
        weights={"quality": 0.50, "cost": 0.16, "speed": 0.18, "capability": 0.16},
        benchmark_selectors=[
            {"id": "bfcl", "benchmark": "Berkeley Function Calling Leaderboard", "metrics": ["function_call_accuracy"], "use": "function-calling prior"},
            {"id": "tau-bench", "benchmark": "Tau-Bench", "metrics": ["task_success"], "use": "agentic workflow prior"},
            {"id": "aa-agentic", "benchmark": "Artificial Analysis agentic index", "metrics": ["artificial_analysis_agentic_index"], "use": "broad agentic prior"},
            {"id": "local-tool-smoke", "benchmark": "local eval", "metrics": ["tool_plan_validity", "tool_error_recovery"], "use": "highest-weight evidence for runtime workflows"},
        ],
    ),
    "ocr-docs-v1": task_spec(
        id="ocr-docs-v1",
        name="OCR and document extraction",
        task_family="ocr_docs",
        task_type="document_extraction",
        description="Choose models for OCR-adjacent document understanding, extraction, and structured parsing.",
        required_capabilities=["document_reasoning", "structured_json"],
        preferred_capabilities=["vision", "ocr", "long_context"],
        preferred_roles=["balanced_reader", "frontier_reader", "cheap_extractor", "premium_judge"],
        weights={"quality": 0.52, "cost": 0.22, "speed": 0.12, "capability": 0.14},
        benchmark_selectors=[
            {"id": "ocrbench", "benchmark": "OCRBench", "metrics": ["ocr_accuracy"], "use": "OCR prior when vision/OCR routes exist"},
            {"id": "docvqa", "benchmark": "DocVQA", "metrics": ["answer_accuracy"], "use": "document QA prior"},
            {"id": "local-doc-extract", "benchmark": "local eval", "metrics": ["field_f1", "schema_validity"], "use": "highest-weight extraction evidence"},
        ],
    ),
    "summarization-v1": task_spec(
        id="summarization-v1",
        name="Summarization and briefing",
        task_family="summarization",
        task_type="summarization",
        description="Choose models for source-faithful summaries, briefs, and report distillation.",
        required_capabilities=["long_context", "structured_json"],
        preferred_capabilities=["document_reasoning", "fast", "low_cost"],
        preferred_roles=["balanced_reader", "low_cost_reader", "cheap_extractor", "frontier_reader"],
        weights={"quality": 0.44, "cost": 0.28, "speed": 0.18, "capability": 0.10},
        benchmark_selectors=[
            {"id": "longbench-summary", "benchmark": "LongBench summarization", "metrics": ["summary_quality"], "use": "long-summary prior"},
            {"id": "summ-eval", "benchmark": "SummEval / factual consistency", "metrics": ["coherence", "faithfulness"], "use": "summary quality prior"},
            {"id": "local-summary-qa", "benchmark": "local eval", "metrics": ["faithfulness", "omission_rate"], "use": "highest-weight summary evidence"},
        ],
    ),
    "translation-v1": task_spec(
        id="translation-v1",
        name="Translation and multilingual transfer",
        task_family="translation",
        task_type="translation",
        description="Choose models for translation, bilingual normalization, and multilingual extraction tasks.",
        required_capabilities=["structured_json"],
        preferred_capabilities=["multilingual", "translation", "low_cost"],
        preferred_roles=["balanced_reader", "low_cost_reader", "frontier_reader"],
        weights={"quality": 0.50, "cost": 0.25, "speed": 0.15, "capability": 0.10},
        benchmark_selectors=[
            {"id": "wmt", "benchmark": "WMT", "metrics": ["translation_quality"], "use": "translation prior"},
            {"id": "flores-200", "benchmark": "FLORES-200", "metrics": ["multilingual_accuracy"], "use": "multilingual coverage prior"},
            {"id": "local-bilingual-check", "benchmark": "local eval", "metrics": ["meaning_preservation", "terminology_accuracy"], "use": "highest-weight task evidence"},
        ],
    ),
    "embeddings-retrieval-v1": task_spec(
        id="embeddings-retrieval-v1",
        name="Embeddings and retrieval",
        task_family="embeddings_retrieval",
        task_type="retrieval",
        description="Choose embedding or retrieval routes for search, clustering, and RAG support.",
        required_capabilities=["embeddings"],
        preferred_capabilities=["retrieval", "multilingual", "low_cost"],
        preferred_roles=["embedding_retriever", "cheap_extractor", "low_cost_reader"],
        weights={"quality": 0.50, "cost": 0.30, "speed": 0.10, "capability": 0.10},
        benchmark_selectors=[
            {"id": "mteb", "benchmark": "MTEB", "metrics": ["mean_score", "retrieval_score"], "use": "embedding quality prior"},
            {"id": "beir", "benchmark": "BEIR", "metrics": ["nDCG@10"], "use": "retrieval prior"},
            {"id": "miracl", "benchmark": "MIRACL", "metrics": ["multilingual_retrieval"], "use": "multilingual retrieval prior"},
            {"id": "local-rag-retrieval", "benchmark": "local eval", "metrics": ["recall_at_k", "citation_hit_rate"], "use": "highest-weight RAG evidence"},
        ],
    ),
    "image-cleanup-inpainting-v1": {
        "id": "image-cleanup-inpainting-v1",
        "name": "Image cleanup and inpainting",
        "task_family": "image_cleanup_inpainting",
        "task_type": "image_editing",
        "description": "Choose API-hosted image-editing routes for local image cleanup, inpainting, text removal, and object removal.",
        "required_capabilities": ["image_editing"],
        "preferred_capabilities": ["inpainting", "object_removal", "text_removal", "preserve_landmarks", "low_cost", "api_only"],
        "preferred_roles": ["image_editor", "image_cleanup_specialist"],
        "weights": {"quality": 0.55, "cost": 0.25, "speed": 0.10, "capability": 0.10},
        "constraints": {
            "advisory_only": True,
            "api_only": True,
            "local_gpu_available": False,
            "max_price_per_image": 0.20,
            "local_case_allowed_providers": ["openai", "google", "dashscope", "bfl", "stability", "bria", "recraft", "photoroom", "clipdrop", "ideogram"],
            "local_case_policy": "Keep real image inputs and scoring artifacts outside the repository; commit only generic task/profile metadata.",
        },
        "benchmark_selectors": [
            {"id": "aa-image-editing", "benchmark": "Artificial Analysis image editing leaderboard", "metrics": ["image_editing_elo", "elo"], "use": "public blind-vote prior"},
            {"id": "replicate-image-editing-comparison", "benchmark": "Replicate image editing comparison", "metrics": ["task_win_notes", "qualitative_tags"], "use": "outsourced qualitative prior for cleanup/edit tasks"},
            {"id": "official-image-pricing", "benchmark": "official provider pricing", "metrics": ["price_per_image", "price_per_megapixel", "price_per_credit"], "use": "cost-normalization source before paid trials"},
            {"id": "local-image-cleanup", "benchmark": "local eval", "metrics": ["landmark_fidelity", "cleanup_quality", "hallucination_rate", "accepted_cost"], "use": "highest-weight local evidence kept in ignored local artifacts"},
        ],
    },
    "adjudication-v1": task_spec(
        id="adjudication-v1",
        name="Adjudication and judging",
        task_family="adjudication",
        task_type="adjudication",
        description="Choose models for judging, tie-breaking, rubric scoring, and disagreement resolution.",
        required_capabilities=["judge", "structured_json"],
        preferred_capabilities=["document_reasoning", "reasoning", "long_context"],
        preferred_roles=["premium_judge", "frontier_reader", "balanced_reader"],
        weights={"quality": 0.68, "cost": 0.10, "speed": 0.08, "capability": 0.14},
        benchmark_selectors=[
            {"id": "hle", "benchmark": "Humanity's Last Exam / expert QA", "metrics": ["accuracy"], "use": "hard-reasoning prior"},
            {"id": "arena-hard", "benchmark": "Arena-Hard / pairwise judging", "metrics": ["win_rate"], "use": "judgment prior"},
            {"id": "local-adjudication", "benchmark": "local eval", "metrics": ["rubric_agreement", "calibration"], "use": "highest-weight adjudication evidence"},
        ],
    ),
}
DEFAULT_TASK_SPECS.update(operational_profiles(DEFAULT_TASK_SPECS))
curated.add_selectors(DEFAULT_TASK_SPECS)
DEFAULT_TASK_IDS = tuple(DEFAULT_TASK_SPECS)

DEFAULT_EVAL_CASES: list[dict[str, Any]] = [
    {
        "id": "paper-classification-synthetic-001",
        "input": {
            "title": "Synthetic study of retrieval-augmented paper triage",
            "abstract": "A synthetic abstract describing an AI-assisted literature screening workflow.",
            "source": "synthetic-fixture",
        },
        "expected": {
            "decision": "include",
            "labels": ["ai_workflow", "literature_screening"],
            "rationale": "The fixture is intentionally relevant to paper-classification workflow evaluation.",
        },
        "metadata": {"synthetic": True, "non_committed_data": False},
    },
    {
        "id": "paper-classification-synthetic-002",
        "input": {
            "title": "Synthetic cafeteria menu preference survey",
            "abstract": "A synthetic abstract about lunch preferences with no research-paper triage relevance.",
            "source": "synthetic-fixture",
        },
        "expected": {
            "decision": "exclude",
            "labels": ["off_topic"],
            "rationale": "The fixture is intentionally unrelated to research-paper classification.",
        },
        "metadata": {"synthetic": True, "non_committed_data": False},
    },
]

DEFAULT_IMAGE_EVAL_CASES: list[dict[str, Any]] = [
    {
        "id": "image-cleanup-synthetic-001",
        "input": {
            "image_ref": "local-image-placeholder",
            "instruction": "Remove existing captions and arrows while preserving important visual landmarks.",
            "operation": "cleanup_inpainting",
            "source": "synthetic-template",
        },
        "expected": {
            "preserve": ["layout", "doorways", "signage_position", "landmark_geometry"],
            "remove": ["old_text_overlay", "old_arrow_overlay"],
            "score_fields": ["landmark_fidelity", "cleanup_quality", "hallucination_risk", "accepted_cost"],
        },
        "metadata": {"synthetic": True, "non_committed_data": False, "replace_with_local_ignored_case": True},
    },
    {
        "id": "image-cleanup-synthetic-002",
        "input": {
            "image_ref": "local-detail-placeholder",
            "instruction": "Clean a small access-detail photo without changing the object location or shape.",
            "operation": "object_cleanup",
            "source": "synthetic-template",
        },
        "expected": {
            "preserve": ["object_identity", "object_location", "surrounding_context"],
            "remove": ["visual_noise", "obsolete_marker"],
            "score_fields": ["detail_fidelity", "cleanup_quality", "repeatability", "accepted_cost"],
        },
        "metadata": {"synthetic": True, "non_committed_data": False, "replace_with_local_ignored_case": True},
    },
]

SCORE_PROFILE_WEIGHTS: dict[str, dict[str, float]] = {
    "default": dict(DEFAULT_TASK["weights"]),
    "quality": {"quality": 0.70, "cost": 0.15, "speed": 0.05, "capability": 0.10},
    "budget": {"quality": 0.35, "cost": 0.45, "speed": 0.10, "capability": 0.10},
    "speed": {"quality": 0.35, "cost": 0.15, "speed": 0.40, "capability": 0.10},
}
SCORE_WEIGHT_KEYS = tuple(DEFAULT_TASK["weights"].keys())
OPENCLAW_POLICY_PROFILE_IDS = [
    "openclaw-main-agent-v1",
    "openclaw-tool-agent-v1",
    "openclaw-repo-review-v1",
    "openclaw-ocr-doc-extraction-v1",
    "openclaw-paper-classification-v1",
    "openclaw-cheap-subagent-v1",
    "openclaw-risky-action-verifier-v1",
    "openclaw-translation-v1",
    "openclaw-ui-screenshot-review-v1",
]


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


@dataclass(frozen=True)
class SourceAdapter:
    id: str
    label: str
    endpoint: str
    docs_url: str
    source_family: str
    required_env: tuple[str, ...]
    optional_env: tuple[str, ...] = ()
    auth_header: str | None = None
    pricing_source_type: str | None = None
    notes: str = ""


ROUTE_PLACEHOLDER_MARKERS = ("unknown", "tbd", "todo", "placeholder")
ROUTE_LAYER_PRIORITY = {
    "local_litellm_alias": 0,
    "direct_provider": 1,
    "openrouter": 2,
    "self_host": 3,
    "benchmark_only": 4,
    "provider_reference": 5,
}

IMAGE_LITELLM_ROUTES: dict[str, dict[str, str]] = {
    "gemini-2-5-flash-image-edit": {
        "alias": "gemini-2-5-flash-image",
        "provider_route": "google/gemini-2.5-flash-image",
    },
    "gemini-3-1-flash-image-edit": {
        "alias": "gemini-3-1-flash-image",
        "provider_route": "google/gemini-3.1-flash-image",
    },
    "gemini-3-pro-image-edit": {
        "alias": "gemini-3-pro-image",
        "provider_route": "google/gemini-3-pro-image-preview",
    },
    "qwen-image-edit-plus": {
        "alias": "qwen-image-edit-plus",
        "provider_route": "dashscope/qwen-image-edit-plus",
    },
    "qwen-image-edit-max": {
        "alias": "qwen-image-edit-max",
        "provider_route": "dashscope/qwen-image-edit-max",
    },
    "flux-1-kontext-pro": {
        "alias": "flux-1-kontext-pro",
        "provider_route": "bfl/flux-1-kontext-pro",
    },
    "gpt-image-2-edit": {
        "alias": "gpt-image-2",
        "provider_route": "openai/gpt-image-2",
    },
}

SOURCE_ADAPTERS: dict[str, SourceAdapter] = {
    "openrouter-models": SourceAdapter(
        id="openrouter-models",
        label="OpenRouter model catalog",
        endpoint="https://openrouter.ai/api/v1/models",
        docs_url="https://openrouter.ai/docs/api/api-reference/models/get-models",
        source_family="model_catalog",
        required_env=("OPENROUTER_API_KEY",),
        auth_header="bearer",
        pricing_source_type="openrouter",
        notes="Model catalog and route pricing. Feed the captured JSON to pricing-import with source type openrouter.",
    ),
    "openrouter-benchmarks": SourceAdapter(
        id="openrouter-benchmarks",
        label="OpenRouter benchmark aggregates",
        endpoint="https://openrouter.ai/api/v1/benchmarks?source=artificial-analysis&max_results=100",
        docs_url="https://openrouter.ai/docs/api/api-reference/benchmarks/get-benchmarks",
        source_family="benchmark",
        required_env=("OPENROUTER_API_KEY",),
        auth_header="bearer",
        notes="Aggregated Artificial Analysis benchmark scores exposed by OpenRouter.",
    ),
    "artificial-analysis-language-models": SourceAdapter(
        id="artificial-analysis-language-models",
        label="Artificial Analysis language models",
        endpoint="https://artificialanalysis.ai/api/v2/language/models/free",
        docs_url="https://artificialanalysis.ai/data-api/docs",
        source_family="benchmark_and_pricing",
        required_env=("AA_API_KEY",),
        auth_header="x-api-key",
        notes="Free-tier language model endpoint with headline indices, Performance v3 means, and input/output pricing.",
    ),
    "huggingface-official-benchmarks": SourceAdapter(
        id="huggingface-official-benchmarks",
        label="Hugging Face official benchmark discovery",
        endpoint="https://huggingface.co/api/datasets?filter=benchmark:official",
        docs_url="https://huggingface.co/docs/hub/en/leaderboard-data-guide",
        source_family="benchmark_discovery",
        required_env=(),
        optional_env=("HF_TOKEN",),
        auth_header="optional-bearer",
        notes="Public discovery endpoint for official benchmark datasets; HF_TOKEN is only needed for gated datasets.",
    ),
}

SOURCE_ALIASES = {
    "aa-language-models": "artificial-analysis-language-models",
    "artificial-analysis": "artificial-analysis-language-models",
    "hf-official-benchmarks": "huggingface-official-benchmarks",
    "huggingface-leaderboards": "huggingface-official-benchmarks",
    "openrouter": "openrouter-models",
}
SOURCE_CHOICES = sorted(set(SOURCE_ADAPTERS) | set(SOURCE_ALIASES))
PROFILE_ENV_FIELDS = {
    "OPENROUTER_API_KEY": "openrouter_api_key",
    "AA_API_KEY": "aa_api_key",
    "HF_TOKEN": "hf_token",
}
MODEL_ALIAS_SEEDS = {
    "bria-fibo-edit": ["bria/fibo-edit", "bria-ai/fibo-edit", "fibo-edit", "bria image editing"],
    "codestral-embed-2505": [
        "codestral-embed",
        "codestral-embed-2505",
        "mistral/codestral-embed",
        "mistral/codestral-embed-2505",
        "mistralai/codestral-embed",
        "mistralai/codestral-embed-2505",
    ],
    "cohere-embed-v4": [
        "cohere/embed-v4",
        "cohere/embed-v4.0",
        "cohere/embed-v4-0",
        "embed-v4",
        "embed-v4.0",
    ],
    "clipdrop-remove-text": ["clipdrop/remove-text", "clipdrop/text-removal", "remove-text", "text-removal", "clipdrop cleanup"],
    "claude-opus-4-8-max": [
        "claude-opus-4-8",
        "anthropic/claude-4.8-opus",
        "anthropic/claude-4-8-opus",
        "anthropic/claude-opus-4.8",
        "anthropic/claude-opus-4-8",
        "claude opus 4.8",
    ],
    "claude-sonnet-4-6-max": [
        "claude-sonnet-4-6",
        "anthropic/claude-4.6-sonnet",
        "anthropic/claude-4-6-sonnet",
        "anthropic/claude-sonnet-4.6",
        "anthropic/claude-sonnet-4-6",
        "claude sonnet 4.6",
    ],
    "deepseek-v4-flash-max": ["deepseek/deepseek-v4-flash"],
    "deepseek-v4-pro-max": ["deepseek/deepseek-v4-pro"],
    "flux-1-kontext-max": ["bfl/flux-1-kontext-max", "black-forest-labs/flux-1-kontext-max", "flux-kontext-max", "flux.1-kontext-max"],
    "flux-1-kontext-pro": ["bfl/flux-1-kontext-pro", "black-forest-labs/flux-1-kontext-pro", "flux-kontext-pro", "flux.1-kontext-pro"],
    "gemini-embedding-001": [
        "google/gemini-embedding-001",
        "gemini/gemini-embedding-001",
        "gemini-embedding-001",
    ],
    "gemini-3-5-flash": [
        "google/gemini-3.5-flash",
        "google/gemini-3-5-flash",
        "gemini/gemini-3.5-flash",
        "gemini/gemini-3-5-flash",
        "gemini-3.5-flash",
        "gemini-3-5-flash-high",
        "gemini 3.5 flash",
    ],
    "gemini-2-5-flash-image-edit": [
        "google/gemini-2.5-flash-image",
        "gemini-2.5-flash-image",
        "nano-banana",
        "nano banana",
        "gemini flash image",
    ],
    "gemini-3-1-flash-image-edit": [
        "google/gemini-3.1-flash-image",
        "google/gemini-3-1-flash-image",
        "gemini-3.1-flash-image",
        "gemini-3-1-flash-image",
        "gemini 3.1 flash image edit",
        "nano-banana-2",
        "nano banana 2",
        "gemini 3.1 flash image",
        "gemini 3-1 flash image",
    ],
    "gemini-3-pro-image-edit": [
        "google/gemini-3-pro-image-preview",
        "google/gemini-3-pro-image",
        "gemini-3-pro-image",
        "nano-banana-pro",
        "nano banana pro",
        "gemini pro image",
    ],
    "glm-5-2-max": ["z-ai/glm-5.2", "z-ai/glm-5-2", "zai/glm-5.2", "zai/glm-5-2", "glm-5.2", "glm-5-2"],
    "gpt-image-2-edit": ["openai/gpt-image-2", "gpt-image-2", "gpt image 2", "gpt image 2 edit"],
    "gpt-5-5-high": ["openai/gpt-5.5", "openai/gpt-5-5", "gpt-5.5", "gpt-5-5"],
    "hunyuan-image-3-instruct": ["tencent/hunyuan-image-3.0-instruct", "hunyuan-image-3-instruct", "hunyuanimage-3.0-instruct", "hunyuanimage 3.0 instruct"],
    "ideogram-instructional-edit": ["ideogram/instructional-edit", "ideogram-instructional-edit", "instructional-edit"],
    "jina-embeddings-v4": [
        "jina/jina-embeddings-v4",
        "jinaai/jina-embeddings-v4",
        "jina-embeddings-v4",
    ],
    "kling-kolors-inpainting": ["kling/kolors-inpainting", "kuaishou/kolors-inpainting", "kolors-inpainting", "kling image edit"],
    "kimi-k2-6": ["moonshot/kimi-k2.6", "moonshot/kimi-k2-6", "moonshotai/kimi-k2.6", "moonshotai/kimi-k2-6", "kimi-k2.6", "kimi-k2-6"],
    "minimax-m3": ["minimax/minimax-m3"],
    "mistral-embed": [
        "mistral/mistral-embed",
        "mistral/mistral-embed-2312",
        "mistralai/mistral-embed",
        "mistralai/mistral-embed-2312",
        "mistral-embed",
    ],
    "mistral-medium-3-5": [
        "mistralai/mistral-medium-3.5",
        "mistralai/mistral-medium-3-5",
        "mistral-medium-3-5",
    ],
    "qwen-text-embedding-v4": [
        "dashscope/text-embedding-v4",
        "qwen/text-embedding-v4",
        "qwen/qwen-text-embedding-v4",
        "qwen-text-embedding-v4",
        "text-embedding-v4",
    ],
    "qwen-image-edit-max": ["dashscope/qwen-image-edit-max", "qwen/qwen-image-edit-max", "qwen-image-edit-max", "qwen image edit max"],
    "qwen-image-edit-plus": [
        "dashscope/qwen-image-edit-plus",
        "dashscope/qwen-image-edit-plus-2025-12-15",
        "dashscope/qwen-image-edit-plus-2025-10-30",
        "qwen/qwen-image-edit-plus",
        "qwen-image-edit-plus",
        "qwen image edit plus",
    ],
    "qwen3-7-max": ["dashscope/qwen3.7-max", "dashscope/qwen3-7-max", "qwen/qwen3.7-max", "qwen/qwen3-7-max", "qwen3.7-max", "qwen3-7-max"],
    "qwen3-7-plus": ["dashscope/qwen3.7-plus", "dashscope/qwen3-7-plus", "qwen/qwen3.7-plus", "qwen/qwen3-7-plus", "qwen3.7-plus", "qwen3-7-plus"],
    "recraft-v4-image-edit": ["recraft/recraft-v4-image-edit", "recraft-v4-image-edit", "recraft image editing", "recraft v4"],
    "seededit-3-0": ["bytedance/seededit-3.0", "bytedance/seededit-3", "seededit-3.0", "seededit-3", "seededit"],
    "stability-stable-image-edit": ["stability/stable-image/edit", "stable-image-edit", "stability image edit", "stable image edit"],
    "photoroom-image-editing-api": ["photoroom/image-editing-api", "photoroom image editing api", "photoroom image editing"],
    "text-embedding-3-large": ["openai/text-embedding-3-large", "text-embedding-3-large"],
    "text-embedding-3-small": ["openai/text-embedding-3-small", "text-embedding-3-small"],
    "voyage-4": ["voyage/voyage-4", "voyage-4"],
    "voyage-4-large": ["voyage/voyage-4-large", "voyage-4-large"],
    "voyage-4-lite": ["voyage/voyage-4-lite", "voyage-4-lite"],
}
for _model_id, _aliases in EXTRA_ALIASES.items():
    MODEL_ALIAS_SEEDS.setdefault(_model_id, []).extend(_aliases)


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


def load_json_value(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
    for rel in ["runs", "reports", "sources", "task-specs", "evals"]:
        (root / rel).mkdir(parents=True, exist_ok=True)


def resolve_source_adapter(source: str) -> SourceAdapter:
    source_id = SOURCE_ALIASES.get(source, source)
    try:
        return SOURCE_ADAPTERS[source_id]
    except KeyError as exc:
        known = ", ".join(sorted(SOURCE_ADAPTERS))
        raise ValueError(f"unsupported source adapter: {source}; expected one of {known}") from exc


def read_openclaw_profile_values(profile: str, path: Path = OPENCLAW_SECRETS) -> dict[str, str]:
    if not profile or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    profiles = data.get("auth", {}).get("profiles", {}) if isinstance(data, dict) else {}
    entry = profiles.get(profile) if isinstance(profiles, dict) else None
    if not isinstance(entry, dict):
        return {}
    values: dict[str, str] = {}
    for env_name, field in PROFILE_ENV_FIELDS.items():
        value = entry.get(field)
        if isinstance(value, str) and value:
            values[env_name] = value
    return values


def load_openclaw_profile_env(profile: str, *, override: bool = False) -> dict[str, Any]:
    values = read_openclaw_profile_values(profile)
    applied = []
    skipped_existing = []
    for env_name, value in values.items():
        if os.environ.get(env_name) and not override:
            skipped_existing.append(env_name)
            continue
        os.environ[env_name] = value
        applied.append(env_name)
    return {
        "profile": profile,
        "profile_present": bool(values),
        "applied_env_names": sorted(applied),
        "skipped_existing_env_names": sorted(skipped_existing),
        "available_env_names": sorted(values),
    }


def source_env_status(adapter: SourceAdapter) -> dict[str, Any]:
    ready_required = [name for name in adapter.required_env if os.environ.get(name)]
    missing_required = [name for name in adapter.required_env if not os.environ.get(name)]
    ready_optional = [name for name in adapter.optional_env if os.environ.get(name)]
    if missing_required:
        status = "missing_key"
        action = "add_required_key_to_command_environment"
    elif adapter.required_env:
        status = "ready"
        action = "source_fetch_ready"
    else:
        status = "ready"
        action = "source_fetch_public"
    return {
        "status": status,
        "required_env": list(adapter.required_env),
        "optional_env": list(adapter.optional_env),
        "ready_required_env_names": ready_required,
        "missing_required_env_names": missing_required,
        "ready_optional_env_names": ready_optional,
        "action": action,
    }


def source_status_item(adapter: SourceAdapter) -> dict[str, Any]:
    env_status = source_env_status(adapter)
    return {
        "id": adapter.id,
        "label": adapter.label,
        "source_family": adapter.source_family,
        "status": env_status["status"],
        "endpoint": adapter.endpoint,
        "docs_url": adapter.docs_url,
        "required_env": env_status["required_env"],
        "optional_env": env_status["optional_env"],
        "ready_required_env_names": env_status["ready_required_env_names"],
        "missing_required_env_names": env_status["missing_required_env_names"],
        "ready_optional_env_names": env_status["ready_optional_env_names"],
        "auth_header": adapter.auth_header,
        "pricing_source_type": adapter.pricing_source_type,
        "action": env_status["action"],
        "notes": adapter.notes,
    }


def source_fetch_headers(adapter: SourceAdapter) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": f"model-a-la-carte/{__version__} (+https://github.com/fr-meyer/model-a-la-carte)",
    }
    env_names = adapter.required_env or adapter.optional_env
    credential = next((os.environ.get(name) for name in env_names if os.environ.get(name)), None)
    if credential and adapter.auth_header in {"bearer", "optional-bearer"}:
        headers["Authorization"] = f"Bearer {credential}"
    elif credential and adapter.auth_header == "x-api-key":
        headers["x-api-key"] = credential
    return headers


def safe_header_names(headers: dict[str, str]) -> list[str]:
    return sorted(headers)


def response_rate_limit_headers(headers: Any) -> dict[str, str]:
    names = ["X-AA-Tier", "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset", "Retry-After"]
    result = {}
    for name in names:
        value = headers.get(name)
        if value is not None:
            result[name] = str(value)
    return result


def http_get_json(url: str, headers: dict[str, str], timeout: int) -> tuple[Any, dict[str, str]]:
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
            text = payload.decode("utf-8")
            return json.loads(text), response_rate_limit_headers(response.headers)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"source fetch failed with HTTP {exc.code} {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"source fetch failed: {exc.reason}") from exc


def source_payload_count(payload: Any) -> int | None:
    if isinstance(payload, list):
        return len(payload)
    if isinstance(payload, dict):
        for key in ("data", "models", "items", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return len(value)
            if isinstance(value, dict):
                return len(value)
        return len(payload)
    return None


_AA_SOURCE = "artificial-analysis-language-models"
_AA_BENCHMARK = "artificial-analysis:language-models"
_AA_CAPTURE = "__aa_capture__"
_AA_MAX_PAGES = 100


def _source_snapshot(adapter: SourceAdapter, headers: dict[str, str], timeout: int) -> tuple[Any, dict[str, str]]:
    if adapter.id != _AA_SOURCE:
        return http_get_json(adapter.endpoint, headers, timeout)

    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    expected = None
    for page in range(1, _AA_MAX_PAGES + 1):
        url = adapter.endpoint if page == 1 else f"{adapter.endpoint}?page={page}"
        payload, limits = http_get_json(url, headers, timeout)
        meta = payload.get("pagination") if isinstance(payload, dict) else None
        if not isinstance(meta, dict):
            raise ValueError("Missing AA pagination")
        data = payload.get("data")
        size, total = meta.get("page_size"), meta.get("total_pages")
        tier, version = payload.get("tier"), payload.get("intelligence_index_version")
        if (
            any(type(v) is not int for v in (meta.get("page"), size, total))
            or meta["page"] != page or not page <= total <= _AA_MAX_PAGES
            or meta.get("has_more") is not (page < total)
            or not isinstance(data, list) or not 0 < len(data) <= size
            or (page < total and len(data) != size)
            or tier not in ("free", "pro", "commercial")
            or type(version) not in (int, float) or not 0 < version <= sys.float_info.max
        ):
            raise ValueError(f"Incomplete AA page {page}")
        signature = (size, total, tier, version)
        if expected is not None and expected != signature:
            raise ValueError("AA pagination or schema changed during fetch")
        expected = signature
        for row in data:
            ident = row.get("id") if isinstance(row, dict) else None
            if not isinstance(ident, str) or not ident.strip() or ident in seen:
                raise ValueError("Missing or duplicate AA model ID")
            seen.add(ident)
            rows.append(row)
        if page == total:
            # Preserve the terminal page metadata alongside the combined rows.
            return {**payload, "data": rows, "pages_fetched": page}, limits
    raise ValueError("AA page limit exceeded")


def default_source_output_path(root: Path, adapter: SourceAdapter, captured_at: str) -> Path:
    if adapter.id == _AA_SOURCE:
        captured_at = _aa_instant(captured_at).isoformat()
    stamp = (
        captured_at.replace("-", "")
        .replace(":", "")
        .replace("+00:00", "Z")
        .replace("+0000", "Z")
    )
    return root / "sources" / f"{adapter.id}-{stamp}.json"


def source_snapshot_date_from_name(adapter: SourceAdapter, path: Path) -> str | None:
    match = re.match(rf"^{re.escape(adapter.id)}-(\d{{8}})T", path.name)
    if not match:
        return None
    stamp = match.group(1)
    return f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}"


def source_snapshot_captured_at_from_name(adapter: SourceAdapter, path: Path) -> str | None:
    match = re.match(rf"^{re.escape(adapter.id)}-(\d{{8}})T(\d{{6}})(\.\d{{1,6}})?Z(?:-\d+)?\.json$", path.name)
    if not match:
        return None
    date, time, fraction = match.groups()
    return f"{date[0:4]}-{date[4:6]}-{date[6:8]}T{time[0:2]}:{time[2:4]}:{time[4:6]}{fraction or ''}+00:00"


def parse_utc_timestamp(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        normalized = re.sub(r"\.([0-9]{1,6})(?=Z|[+-]|$)", lambda m: "." + m[1].ljust(6, "0"), value)
        parsed = dt.datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except (ValueError, OverflowError):
        return None


ZONED_TIMESTAMP = re.compile(
    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)"
)


def _aa_instant(value: str) -> dt.datetime:
    if not isinstance(value, str) or not ZONED_TIMESTAMP.fullmatch(value):
        raise ValueError("AA capture needs a timestamp with an explicit timezone")
    instant = parse_utc_timestamp(value)
    if instant is None:
        raise ValueError("Invalid AA capture timestamp")
    return instant


def _daily_snapshot(directory: Path, adapter: SourceAdapter, day: str | None = None) -> Path | None:
    for path in reversed(_ordered_snapshots(directory, adapter)):
        if day and source_snapshot_date_from_name(adapter, path) != day:
            continue
        if adapter.id == _AA_SOURCE:
            try:
                captured = source_snapshot_captured_at_from_name(adapter, path)
                stamp = _aa_instant(captured)
                payload = load_json(path)
                if stamp.date() >= dt.date(2026, 12, 10) and "pagination" not in payload:
                    continue
                if _aa_instant(payload.get("captured_at", captured)) != stamp:
                    continue
                benchmark_rows_from_payload(_AA_SOURCE, payload)
            except (ValueError, OSError, OverflowError):
                continue
        return path
    return None


def latest_source_snapshot(root: Path, adapter: SourceAdapter) -> Path | None:
    return _daily_snapshot(root / "sources", adapter)


def source_snapshots(root: Path, adapter: SourceAdapter) -> list[Path]:
    return _ordered_snapshots(root / "sources", adapter)


def _ordered_snapshots(directory: Path, adapter: SourceAdapter) -> list[Path]:
    files = directory.glob(f"{adapter.id}-*.json")
    if adapter.id != _AA_SOURCE:
        return sorted(files)

    stamps = {path: parse_utc_timestamp(source_snapshot_captured_at_from_name(adapter, path)) for path in files}
    counts = Counter(stamps.values())

    def order(path: Path) -> tuple[dt.datetime, int]:
        stamp = stamps[path] or dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        if counts[stamp] > 1:
            # After pruning a collision may reuse an earlier file name. Its
            # durable sequence, not that name, determines the latest capture.
            try:
                sequence = load_json(path).get("snapshot_sequence")
                if type(sequence) is int and 0 < sequence <= 2**63 - 1:
                    return stamp, sequence
            except (OSError, ValueError):
                return stamp, -1
        suffix = re.search(r"Z-([0-9]+)$", path.stem)
        return stamp, int(suffix[1]) if suffix else 0

    return sorted(stamps, key=order)


def has_source_snapshot_for_utc_date(root: Path, adapter: SourceAdapter, date_yyyy_mm_dd: str) -> bool:
    return _daily_snapshot(root / "sources", adapter, date_yyyy_mm_dd) is not None


def resolve_source_output_path(root: Path, adapter: SourceAdapter, captured_at: str, output: str | None) -> Path:
    if adapter.id == _AA_SOURCE:
        _aa_instant(captured_at)
    if not output:
        return default_source_output_path(root, adapter, captured_at)
    path = Path(output)
    if path.suffix.lower() == ".json":
        return path
    return path / default_source_output_path(root, adapter, captured_at).name


def source_next_commands(adapter: SourceAdapter, output_path: Path, captured_at: str) -> list[str]:
    quoted_path = shlex.quote(str(output_path))
    quoted_endpoint = shlex.quote(adapter.endpoint)
    quoted_captured_at = shlex.quote(captured_at)
    if adapter.pricing_source_type:
        return [
            (
                "scripts/model-carte pricing-import "
                f"--source-type {adapter.pricing_source_type} "
                f"--file {quoted_path} "
                f"--source-url {quoted_endpoint} "
                f"--captured-at {quoted_captured_at}"
            )
        ]
    if adapter.id in BENCHMARK_SOURCE_TYPES:
        return [
            (
                "scripts/model-carte benchmark-import "
                f"--source-type {adapter.id} "
                f"--file {quoted_path} "
                f"--source-url {quoted_endpoint} "
                f"--captured-at {quoted_captured_at}"
            )
        ]
    return []


def write_default_task(path: Path) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(DEFAULT_TASK, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return True


def clone_json(value: Any) -> Any:
    return json.loads(json.dumps(value))


def default_task_spec(task_id: str) -> dict[str, Any]:
    try:
        return clone_json(DEFAULT_TASK_SPECS[task_id])
    except KeyError as exc:
        known = ", ".join(DEFAULT_TASK_IDS)
        raise ValueError(f"unknown default task profile: {task_id}; expected one of {known}") from exc


def write_default_task_specs(root: Path) -> list[str]:
    task_dir = root / "task-specs"
    task_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for task_id in DEFAULT_TASK_IDS:
        path = task_dir / f"{task_id}.json"
        if path.exists():
            continue
        path.write_text(json.dumps(default_task_spec(task_id), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        written.append(task_id)
    return written


def load_default_or_file_task_specs(root: Path) -> list[dict[str, Any]]:
    task_dir = root / "task-specs"
    specs: dict[str, dict[str, Any]] = {task_id: default_task_spec(task_id) for task_id in DEFAULT_TASK_IDS}
    if task_dir.exists():
        for path in sorted(task_dir.glob("*.json")):
            try:
                spec = load_json(path)
            except (OSError, json.JSONDecodeError, ValueError):
                continue
            task_id = str(spec.get("id") or path.stem)
            specs[task_id] = spec
    return [specs[task_id] for task_id in sorted(specs)]


def task_profile_summary(spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": spec.get("id"),
        "name": spec.get("name"),
        "task_family": spec.get("task_family") or spec.get("task_type"),
        "task_type": spec.get("task_type"),
        "description": spec.get("description"),
        "required_capabilities": spec.get("required_capabilities") or [],
        "preferred_capabilities": spec.get("preferred_capabilities") or [],
        "preferred_roles": spec.get("preferred_roles") or [],
        "weights": spec.get("weights") or {},
        "constraints": spec.get("constraints") or {},
        "benchmark_selectors": spec.get("benchmark_selectors") or [],
    }


def benchmark_selector_lines(selectors: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for selector in selectors:
        benchmark = selector.get("benchmark") or selector.get("id") or "unnamed benchmark"
        metrics = ", ".join(str(metric) for metric in selector.get("metrics") or [])
        use = selector.get("use") or "advisory prior"
        suffix = f" ({metrics})" if metrics else ""
        lines.append(f"- `{benchmark}`{suffix}: {use}.")
    return lines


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

    model_id = model.get("id")
    if model_id in IMAGE_LITELLM_ROUTES:
        image_route = IMAGE_LITELLM_ROUTES[str(model_id)]
        alias = image_route["alias"]
        return [
            {
                "layer": "local_litellm_alias",
                "route": f"litellm/{alias}",
                "alias": alias,
                "status": "available_if_configured",
                "preferred": True,
                "notes": "Executable image route should go through the local LiteLLM alias.",
            },
            {
                "layer": "provider_reference",
                "route": image_route["provider_route"],
                "credential_env": env_names,
                "status": "metadata_only",
                "notes": "Provider-native route is kept for pricing, benchmark, and documentation evidence only.",
            },
        ]

    routes: list[dict[str, Any]] = [
        {
            "layer": "direct_provider",
            "route": route,
            "credential_env": env_names,
            "status": model.get("status", "available_if_key"),
            "notes": "Direct provider route inherited from the seed profile.",
        }
    ]

    if model_id == "gemini-3-5-flash":
        routes.insert(
            0,
            {
                "layer": "local_litellm_alias",
                "route": "litellm/gemini-flash",
                "alias": "gemini-flash",
                "status": "configured",
                "preferred": True,
                "notes": "Operational Gemini Flash LiteLLM alias. Verify exact model/version before a task eval.",
            },
        )
    elif model_id == "gemini-embedding-001":
        routes.insert(
            0,
            {
                "layer": "local_litellm_alias",
                "route": "litellm/gemini-embedding-001",
                "alias": "gemini-embedding-001",
                "status": "configured",
                "preferred": True,
                "notes": "Current embedding alias; benchmark in a sandbox index before changing defaults.",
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
                "notes": "Preferred local LiteLLM route for Qwen3.7 Max.",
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
    elif model_id == "mistral-medium-3-5":
        routes.append(
            {
                "layer": "openrouter",
                "route": "openrouter/mistralai/mistral-medium-3.5",
                "credential_env": ["OPENROUTER_API_KEY"],
                "status": "available_if_key",
                "notes": "Aggregator route candidate for benchmark/pricing smoke tests.",
            }
        )
    elif model_id == "kimi-k2-6":
        routes.append(
            {
                "layer": "openrouter",
                "route": "openrouter/moonshotai/kimi-k2.6",
                "credential_env": ["OPENROUTER_API_KEY"],
                "status": "available_if_key",
                "notes": "Aggregator route candidate for benchmark/pricing smoke tests.",
            }
        )

    return routes


def seed_models(conn: sqlite3.Connection) -> int:
    count = 0
    for model in DEFAULT_MODELS:
        # The existing SQLite schema requires numeric priors. Reserve -1
        # outside the scoring range for identities excluded before scoring.
        priors = (-1.0, -1.0, -1.0) if model["status"] == "benchmark_only" else (
            model["quality_prior"], model["speed_prior"], model["cost_prior"]
        )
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
                *priors,
                json_dumps(model.get("capabilities", [])),
                json_dumps(model.get("credential_env", [])),
                model.get("notes"),
                now(),
            ),
        )
        count += 1
    conn.commit()
    return count


def credential_profile_key_paths(path: Path) -> set[str]:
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
    secret_paths = credential_profile_key_paths(OPENCLAW_SECRETS)
    if provider == "mistral" and any("mistral" in p.lower() for p in secret_paths):
        return CredentialSignal(True, "secretref:local-private", "Mistral profile present in local credential store")
    if provider == "litellm" and any("litellm" in p.lower() for p in secret_paths):
        return CredentialSignal(True, "secretref:local-private", "LiteLLM profile present in local credential store")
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
            return RouteSignal(False, ref, "configured_no_openclaw_ref", "wire_openclaw_model_ref_or_secretref", "LiteLLM alias exists, but runtime route/key hint is incomplete")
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

    if layer == "provider_reference":
        return RouteSignal(False, route_id, "metadata_only", "reference_only", "provider-native route is metadata only; execute through a local LiteLLM alias")

    return RouteSignal(False, "unknown", "unknown_layer", "fix_route_layer_metadata", f"unknown route layer: {layer or 'empty'}")


def route_diagnostics(
    row: sqlite3.Row,
    *,
    litellm_aliases: set[str] | None = None,
    openclaw_litellm_refs: set[str] | None = None,
    secret_paths: set[str] | None = None,
) -> dict[str, Any]:
    routes = safe_routes_from_row(row)
    litellm_aliases = litellm_aliases if litellm_aliases is not None else set(read_litellm_model_aliases())
    openclaw_litellm_refs = openclaw_litellm_refs if openclaw_litellm_refs is not None else set(read_openclaw_litellm_refs())
    secret_paths = secret_paths if secret_paths is not None else credential_profile_key_paths(OPENCLAW_SECRETS)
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

    if row["status"] == "benchmark_only":
        readiness = "benchmark_only"
        best = None
    elif best is not None:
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


IMAGE_PRICING_SOURCE_TYPES = {"image-prices", "official-image-pricing", "aggregator-image-pricing"}
PRICING_SOURCE_TYPES = {"llm-prices", "genai-prices", "litellm", "openrouter", "official-provider"} | IMAGE_PRICING_SOURCE_TYPES
BENCHMARK_SOURCE_TYPES = {"openrouter-benchmarks", "artificial-analysis-language-models", "artificial-analysis-image-models", "image-editing-benchmark", "cursorbench"}
BENCHMARK_SOURCE_TYPES.update(curated.FAMILIES)


def clean_key(value: Any) -> str:
    return str(value or "").strip().lower()


def key_variants(value: Any) -> set[str]:
    key = clean_key(value)
    if not key:
        return set()
    return {key, key.replace(".", "-"), key.replace("_", "-")}


def model_match_keys(row: sqlite3.Row) -> set[str]:
    keys = {clean_key(row["id"]), clean_key(row["canonical_name"]), clean_key(row["route"])}
    route = clean_key(row["route"])
    provider_prefixes = (
        "openrouter/",
        "google/",
        "dashscope/",
        "anthropic/",
        "bfl/",
        "bria/",
        "bytedance/",
        "clipdrop/",
        "openai/",
        "deepseek/",
        "minimax/",
        "mistral/",
        "mistralai/",
        "moonshot/",
        "moonshotai/",
        "qwen/",
        "recraft/",
        "photoroom/",
        "stability/",
        "tencent/",
        "xiaomi/",
        "z-ai/",
        "zai/",
        "kling/",
    )
    for prefix in provider_prefixes:
        if route.startswith(prefix):
            keys.add(route.removeprefix(prefix))
    for route_info in safe_routes_from_row(row):
        route_id = clean_key(route_info.get("route"))
        alias = clean_key(route_info.get("alias"))
        if route_id:
            keys.add(route_id)
            if route_id.startswith("openrouter/"):
                keys.add(route_id.removeprefix("openrouter/"))
            for prefix in provider_prefixes:
                if route_id.startswith(prefix):
                    keys.add(route_id.removeprefix(prefix))
            if route_id.startswith("litellm/"):
                keys.add(route_id.removeprefix("litellm/"))
        if alias:
            keys.add(alias)
            keys.add(f"litellm/{alias}")
    for alias in MODEL_ALIAS_SEEDS.get(str(row["id"]), []):
        keys.add(clean_key(alias))
    expanded: set[str] = set()
    for key in keys:
        expanded.update(key_variants(key))
        stripped = strip_date_suffix(key)
        expanded.update(key_variants(stripped))
        if "/" in stripped:
            expanded.update(key_variants(stripped.split("/", 1)[1]))
    return {key for key in expanded if key}


def build_model_alias_map(conn: sqlite3.Connection, *, unique: bool = False) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for row in fetch_models(conn):
        for key in model_match_keys(row):
            owner = aliases.setdefault(key, row["id"])
            if unique and owner != row["id"]:
                aliases[key] = ""  # A collision must veto other candidate matches too.
    return aliases


def nested_get(data: dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def first_present(data: dict[str, Any], names: list[str]) -> Any:
    for name in names:
        if "." in name:
            value = nested_get(data, *name.split("."))
        else:
            value = data.get(name)
        if value is not None and value != "":
            return value
    return None


def parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        if "base" in value:
            return parse_float(value.get("base"))
        if "price" in value:
            return parse_float(value.get("price"))
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("$", "").replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


PRICE_LITERAL = re.compile(
    r"\$?[+-]?(?:(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)


def valid_price_number(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value <= sys.float_info.max


def price_amount(value: Any, field_name: str, *, openrouter: bool = False) -> float | None:
    """Validate a supplied price before SQLite can coerce booleans or NaN."""
    if value is None or value == "":
        return None
    if isinstance(value, dict) and ("base" in value or "price" in value):
        return price_amount(value.get("base", value.get("price")), field_name, openrouter=openrouter)
    if isinstance(value, str):
        value = value.strip()
        if PRICE_LITERAL.fullmatch(value):
            value = float(value.removeprefix("$").replace(",", ""))
    if openrouter and value == -1:  # Variable pricing, no quoted rate.
        return None
    if valid_price_number(value):
        return float(value)
    raise ValueError(f"Invalid price for {field_name}: expected a finite non-negative amount")


def price_to_per_million(value: Any, *, field_name: str, source_type: str, row: dict[str, Any]) -> float | None:
    parsed = price_amount(value, field_name, openrouter=source_type == "openrouter")
    if parsed is None:
        return None
    field = field_name.lower()
    unit = str(row.get("unit") or row.get("price_unit") or "").lower()
    if "per_million" in field or "per_1m" in field or "per_mtok" in field or field.endswith("_mtok"):
        return parsed
    source_price_is_single_unit = (
        "per_token" in field
        or "cost_per_token" in field
        or source_type in {"litellm", "openrouter"}
        or "token" in unit and "million" not in unit and "1m" not in unit
    )
    if source_price_is_single_unit:
        return price_amount(parsed * 1_000_000, field_name)
    return parsed


def pricing_rows_from_payload(source_type: str, payload: Any) -> list[dict[str, Any]]:
    if source_type == "llm-prices" and isinstance(payload, dict):
        if isinstance(payload.get("prices"), list):
            return [item for item in payload["prices"] if isinstance(item, dict)]
        if isinstance(payload.get("models"), list):
            rows = []
            vendor = payload.get("vendor")
            for item in payload["models"]:
                if not isinstance(item, dict):
                    continue
                history = item.get("price_history") if isinstance(item.get("price_history"), list) else []
                current = next((entry for entry in history if isinstance(entry, dict) and entry.get("to_date") is None), None)
                if current is None and history:
                    current = next((entry for entry in reversed(history) if isinstance(entry, dict)), None)
                rows.append({**item, **(current or {}), "vendor": vendor or item.get("vendor")})
            return rows

    if source_type == "genai-prices" and isinstance(payload, list):
        rows = []
        for provider in payload:
            if not isinstance(provider, dict):
                continue
            provider_id = provider.get("id")
            pricing_urls = provider.get("pricing_urls") if isinstance(provider.get("pricing_urls"), list) else []
            for item in provider.get("models") or []:
                if not isinstance(item, dict):
                    continue
                prices = item.get("prices")
                if isinstance(prices, list):
                    selected_prices = None
                    for entry in reversed(prices):
                        if isinstance(entry, dict) and isinstance(entry.get("prices"), dict):
                            selected_prices = entry["prices"]
                            break
                    prices = selected_prices or {}
                if not isinstance(prices, dict):
                    prices = {}
                rows.append(
                    {
                        **item,
                        "provider": provider_id,
                        "source_url": pricing_urls[0] if pricing_urls else None,
                        "prices.input_mtok": prices.get("input_mtok"),
                        "prices.output_mtok": prices.get("output_mtok"),
                    }
                )
        return rows

    if source_type == "openrouter" and isinstance(payload, dict):
        rows = payload.get("data") if isinstance(payload.get("data"), list) else None
        if rows is not None:
            normalized = []
            for item in rows:
                if isinstance(item, dict):
                    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
                    merged = {**item, **{f"pricing.{key}": value for key, value in pricing.items()}}
                    normalized.append(merged)
            return normalized

    if source_type == "litellm" and isinstance(payload, dict):
        container = payload.get("model_prices") if isinstance(payload.get("model_prices"), dict) else payload
        if isinstance(container, dict):
            rows = []
            for key, value in container.items():
                if isinstance(value, dict):
                    rows.append({"id": key, "model": key, **value})
            return rows

    if isinstance(payload, dict):
        for key in ("models", "prices", "data", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                return [{"id": k, "model": k, **v} for k, v in value.items() if isinstance(v, dict)]
        return [{"id": k, "model": k, **v} for k, v in payload.items() if isinstance(v, dict)]

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def pricing_model_candidates(row: dict[str, Any]) -> list[str]:
    candidates = []
    for name in ["model_id", "model", "id", "name", "slug", "source_model_id"]:
        value = row.get(name)
        if value:
            candidates.extend(sorted(key_variants(value)))
    return candidates


def image_pricing_from_row(row: dict[str, Any]) -> dict[str, Any]:
    price_per_image_field_names = [
        "price_per_image",
        "usd_per_image",
        "cost_per_image",
        "per_image",
        "image_price",
        "image",
        "price",
    ]
    price_per_megapixel_field_names = [
        "price_per_megapixel",
        "usd_per_megapixel",
        "cost_per_megapixel",
        "per_megapixel",
        "price_per_mp",
    ]
    price_per_credit_field_names = ["price_per_credit", "usd_per_credit", "credit_price"]
    credits_field_names = ["credits_per_image", "credits", "api_units", "units_per_image"]

    price_per_image_field = next((name for name in price_per_image_field_names if first_present(row, [name]) is not None), "")
    price_per_megapixel_field = next((name for name in price_per_megapixel_field_names if first_present(row, [name]) is not None), "")
    price_per_credit_field = next((name for name in price_per_credit_field_names if first_present(row, [name]) is not None), "")
    credits_field = next((name for name in credits_field_names if first_present(row, [name]) is not None), "")

    price_per_image = price_amount(first_present(row, [price_per_image_field]), price_per_image_field)
    price_per_megapixel = price_amount(first_present(row, [price_per_megapixel_field]), price_per_megapixel_field)
    price_per_credit = price_amount(first_present(row, [price_per_credit_field]), price_per_credit_field)
    credits_per_image = price_amount(first_present(row, [credits_field]), credits_field)
    if price_per_image is None and price_per_credit is not None and credits_per_image is not None:
        price_per_image = price_amount(price_per_credit * credits_per_image, "price_per_image")
    if price_per_image is None and price_per_megapixel is None and price_per_credit is None and credits_per_image is None:
        return {}

    operation = first_present(row, ["operation", "endpoint", "capability", "task_type"])
    billing_unit = first_present(row, ["billing_unit", "unit", "price_unit"])
    if billing_unit is None:
        if price_per_image is not None:
            billing_unit = "image"
        elif price_per_megapixel is not None:
            billing_unit = "megapixel"
        elif price_per_credit is not None:
            billing_unit = "credit"

    fields = {
        "price_per_image": price_per_image,
        "price_per_megapixel": price_per_megapixel,
        "price_per_credit": price_per_credit,
        "credits_per_image": credits_per_image,
        "billing_unit": str(billing_unit) if billing_unit is not None else None,
        "operation": str(operation) if operation is not None else None,
    }
    return {key: value for key, value in fields.items() if value is not None}


def strip_date_suffix(value: str) -> str:
    return re.sub(r"-(?:19|20)\d{6}$", "", value)


def validate_cursorbench_source_url(value: str) -> None:
    try:
        parsed = urllib.parse.urlsplit(value)
        host = (parsed.hostname or "").encode("idna").decode("ascii")
        parsed.port  # Validate port syntax and range as well as the host.
    except ValueError as exc:
        raise ValueError("CursorBench requires an absolute HTTP(S) source URL with a host") from exc
    # urlsplit validates bracketed IPv6 literals but accepts arbitrary DNS labels.
    if parsed.netloc.startswith("["):
        valid_host = bool(re.fullmatch(r"\[[^]]+\](?::[0-9]+)?", parsed.netloc))
    else:
        valid_host = all(
            re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", label)
            for label in host.removesuffix(".").split(".")
        )
    if parsed.fragment or (parsed.query and not re.fullmatch(r"version=\d+(?:\.\d+)+", parsed.query)):
        raise ValueError("CursorBench URLs allow only a public numeric version query")
    if (parsed.scheme not in {"http", "https"} or not valid_host or parsed.username is not None
            or parsed.netloc.endswith(":") or re.search(r'[\s\x00-\x1f\x7f<>"\\]', value)
            or re.search(r"%(?![0-9a-fA-F]{2})", value)):
        raise ValueError("CursorBench requires an absolute HTTP(S) source URL with a host and no credentials")


def cursorbench_capture_timestamp(value: str) -> str:
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
    if not re.fullmatch(pattern, value):
        raise ValueError("CursorBench captured_at requires an ISO timestamp with an explicit timezone")
    try:
        # Python 3.10 accepts only three or six fractional digits in fromisoformat.
        parse_value = re.sub(r"\.([0-9]{1,6})(?=Z|[+-])", lambda match: "." + match[1].ljust(6, "0"), value)
        captured = dt.datetime.fromisoformat(parse_value.replace("Z", "+00:00"))
        return captured.astimezone(dt.timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError) as exc:
        raise ValueError("CursorBench captured_at must be a valid timestamp representable in UTC") from exc


def cursorbench_rows_from_payload(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise ValueError("CursorBench snapshot must be a JSON object")
    version = payload.get("benchmark_version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version):
        raise ValueError("CursorBench requires benchmark_version as a dotted numeric string, such as '3.1'")
    source_date = payload.get("source_date")
    if not isinstance(source_date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", source_date):
        raise ValueError("CursorBench requires source_date in YYYY-MM-DD format")
    try:
        dt.date.fromisoformat(source_date)
    except ValueError as exc:
        raise ValueError("CursorBench source_date must be a valid calendar date") from exc
    rows = payload.get("data")
    if not isinstance(rows, list) or not rows:
        raise ValueError("CursorBench snapshot requires a nonempty data list")
    normalized = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("model_id"), str) or not row["model_id"].strip():
            raise ValueError("CursorBench rows require a model_id string")
        for field, expected in (("benchmark_version", version), ("source_date", source_date)):
            if field in row and row[field] != expected:
                raise ValueError(f"CursorBench row {field} must match the snapshot")
        score = row.get("success_rate")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 1 or not math.isfinite(score):
            raise ValueError("CursorBench success_rate must be a finite number between 0 and 1")
        normalized.append({"model_id": row["model_id"], "success_rate": float(score), "benchmark_version": version, "source_date": source_date})
    return normalized


def cursorbench_metadata(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "benchmark_family": "CursorBench",
        "benchmark_version": row["benchmark_version"],
        "source_date": row["source_date"],
        "advisory_only": True,
        "vendor_controlled": True,
    }


def benchmark_rows_from_payload(source_type: str, payload: Any) -> list[dict[str, Any]]:
    if source_type == "cursorbench":
        return cursorbench_rows_from_payload(payload)
    if source_type == "openrouter-benchmarks" and isinstance(payload, dict):
        rows = payload.get("data")
        if isinstance(rows, list):
            return [item for item in rows if isinstance(item, dict)]
    if source_type == _AA_SOURCE:
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list) or not payload["data"]:
            raise ValueError("Expected a nonempty AA data array")
        sequence = payload.get("snapshot_sequence", 0)
        if type(sequence) is not int or not 0 <= sequence <= 2**63 - 1:
            raise ValueError("Invalid AA snapshot sequence")
        if any(not isinstance(row, dict) or not benchmark_source_model_id(source_type, row).strip()
               for row in payload["data"]):
            raise ValueError("Invalid AA model row")
        if any(key in payload for key in ("pagination", "pages_fetched", "tier", "intelligence_index_version")):
            meta = payload.get("pagination")
            if not isinstance(meta, dict):
                raise ValueError("Invalid AA pagination")
            version = payload.get("intelligence_index_version")
            if (payload.get("tier") not in ("free", "pro", "commercial")
                    or type(version) not in (int, float) or not 0 < version <= sys.float_info.max):
                raise ValueError("Invalid AA tier or intelligence index version")
            fetched, size = payload.get("pages_fetched", 1), meta.get("page_size")
            data = payload.get("data")
            if (
                any(type(v) is not int for v in (fetched, size, meta.get("page"), meta.get("total_pages")))
                or not 1 <= fetched <= _AA_MAX_PAGES or meta.get("has_more") is not False
                or meta["page"] != fetched or meta["total_pages"] != fetched
                or not isinstance(data, list) or not (fetched - 1) * size < len(data) <= fetched * size
            ):
                raise ValueError("Cannot import a partial AA snapshot")
            ids = [item.get("id") for item in data if isinstance(item, dict)]
            if (len(ids) != len(data) or any(not isinstance(i, str) or not i.strip() for i in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError("Missing or duplicate AA model ID")
        rows = payload.get("data")
        if isinstance(rows, list):
            return [item for item in rows if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("data", "models", "items", "results"):
            rows = payload.get(key)
            if isinstance(rows, list):
                return [item for item in rows if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def benchmark_source_model_id(source_type: str, row: dict[str, Any]) -> str:
    if source_type == "openrouter-benchmarks":
        return str(row.get("model_permaslug") or row.get("id") or row.get("model") or "")
    if source_type == "artificial-analysis-language-models":
        return str(row.get("slug") or row.get("id") or row.get("name") or "")
    if source_type in {"artificial-analysis-image-models", "image-editing-benchmark"}:
        return str(row.get("slug") or row.get("model_id") or row.get("id") or row.get("model") or row.get("name") or "")
    return str(row.get("model_id") or row.get("id") or row.get("slug") or row.get("name") or "")


def benchmark_model_candidates(source_type: str, row: dict[str, Any]) -> list[str]:
    if source_type == "cursorbench":
        # Curated IDs must match an existing alias without guessing a provider or build.
        return sorted(key_variants(row["model_id"]))
    raw_values: list[str] = []
    for name in ["model_id", "model", "model_permaslug", "slug", "id", "name", "display_name", "source_model_id"]:
        value = row.get(name)
        if value:
            raw_values.append(str(value))
    creator = row.get("model_creator") or row.get("creator") or row.get("provider")
    if isinstance(creator, dict) and row.get("slug"):
        creator_name = str(creator.get("name") or "").strip().lower()
        slug = str(row["slug"])
        provider_prefixes = {
            "anthropic": "anthropic",
            "black forest labs": "bfl",
            "bria": "bria",
            "bytedance": "bytedance",
            "clipdrop": "clipdrop",
            "deepseek": "deepseek",
            "google": "google",
            "ideogram": "ideogram",
            "kuaishou": "kling",
            "minimax": "minimax",
            "openai": "openai",
            "photoroom": "photoroom",
            "recraft": "recraft",
            "stability ai": "stability",
            "tencent": "tencent",
            "z ai": "zai",
        }
        prefix = provider_prefixes.get(creator_name)
        if prefix:
            raw_values.append(f"{prefix}/{slug}")
    elif isinstance(creator, str) and row.get("slug"):
        creator_name = creator.strip().lower()
        slug = str(row["slug"])
        provider_prefixes = {
            "black forest labs": "bfl",
            "bfl": "bfl",
            "bria": "bria",
            "bytedance": "bytedance",
            "clipdrop": "clipdrop",
            "google": "google",
            "ideogram": "ideogram",
            "kuaishou": "kling",
            "openai": "openai",
            "photoroom": "photoroom",
            "qwen": "qwen",
            "recraft": "recraft",
            "stability": "stability",
            "stability ai": "stability",
            "tencent": "tencent",
        }
        prefix = provider_prefixes.get(creator_name)
        if prefix:
            raw_values.append(f"{prefix}/{slug}")

    candidates: set[str] = set()
    for raw in raw_values:
        for variant in key_variants(raw):
            candidates.add(variant)
            stripped = strip_date_suffix(variant)
            candidates.add(stripped)
            if "/" in stripped:
                candidates.add(stripped.split("/", 1)[1])
    return sorted(candidate for candidate in candidates if candidate)


def benchmark_metric_values(source_type: str, row: dict[str, Any]) -> dict[str, float]:
    metrics: dict[str, float] = {}
    if source_type == "cursorbench":
        return {"success_rate": float(row["success_rate"])}
    if source_type == "openrouter-benchmarks":
        metric_names = ["intelligence_index", "coding_index", "agentic_index"]
        for name in metric_names:
            value = parse_float(row.get(name))
            if value is not None:
                metrics[name] = value
        return metrics

    if source_type == "artificial-analysis-language-models":
        evaluations = row.get("evaluations") if isinstance(row.get("evaluations"), dict) else {}
        for name in [
            "artificial_analysis_intelligence_index",
            "artificial_analysis_coding_index",
            "artificial_analysis_agentic_index",
        ]:
            value = evaluations.get(name)
            if type(value) in (int, float) and 0 <= value <= sys.float_info.max:
                metrics[name] = float(value)
        if "performance_v3" in row:
            means = row["performance_v3"]
            if isinstance(means, dict):
                for name in ("mean_output_tokens_per_second", "mean_time_to_first_token_seconds",
                             "mean_time_to_first_answer_token_seconds"):
                    value = means.get(name)
                    if type(value) in (int, float) and 0 <= value <= sys.float_info.max:
                        metrics[name] = float(value)
            return metrics
        performance = row.get("performance") if isinstance(row.get("performance"), dict) else {}
        for name in [
            "median_output_tokens_per_second",
            "median_time_to_first_token_seconds",
            "median_time_to_first_answer_token_seconds",
            "median_end_to_end_response_time_seconds",
        ]:
            value = performance.get(name)
            if type(value) in (int, float) and 0 <= value <= sys.float_info.max:
                metrics[name] = float(value)
        return metrics

    if source_type in {"artificial-analysis-image-models", "image-editing-benchmark"}:
        metric_names = [
            "image_editing_elo",
            "editing_elo",
            "image_arena_elo",
            "elo",
            "quality_score",
            "landmark_fidelity",
            "cleanup_quality",
            "hallucination_risk",
            "median_generation_time_seconds",
            "generation_time_seconds",
            "price_per_image",
            "price_per_megapixel",
        ]
        nested_sources = [
            row,
            row.get("quality") if isinstance(row.get("quality"), dict) else {},
            row.get("performance") if isinstance(row.get("performance"), dict) else {},
            row.get("pricing") if isinstance(row.get("pricing"), dict) else {},
            row.get("metrics") if isinstance(row.get("metrics"), dict) else {},
        ]
        for name in metric_names:
            for source in nested_sources:
                value = parse_float(source.get(name)) if isinstance(source, dict) else None
                if value is not None:
                    metrics[name] = value
                    break
        return metrics

    return metrics


def normalize_benchmark_row(
    source_type: str,
    row: dict[str, Any],
    *,
    alias_map: dict[str, str],
    captured_at: str,
    source_url: str,
) -> dict[str, Any]:
    candidates = benchmark_model_candidates(source_type, row)
    matches = [alias_map[key] for key in candidates if key in alias_map]
    model_id = matches[0] if matches else None
    if source_type in (_AA_SOURCE, "cursorbench") and (not model_id or len(set(matches)) != 1):
        model_id = None
    if source_type == _AA_SOURCE:
        # Historical files can contain real medians. Current files cannot.
        captured = parse_utc_timestamp(captured_at)
        if "performance_v3" not in row and (not captured or captured.date() >= dt.date(2026, 12, 10)):
            row = {**row, "performance_v3": None}
    source_model_id = benchmark_source_model_id(source_type, row)
    benchmark_names = {
        "openrouter-benchmarks": "openrouter:artificial-analysis",
        _AA_SOURCE: _AA_BENCHMARK,
        "artificial-analysis-image-models": "artificial-analysis:image-editing",
        "image-editing-benchmark": "image-editing:external",
    }
    benchmark_name = benchmark_names.get(source_type, source_type)
    metadata = {}
    if source_type == "cursorbench":
        benchmark_name = f"cursorbench:{row['benchmark_version']}"
        metadata = cursorbench_metadata(row)
    creator = row.get("model_creator")
    creator_name = creator.get("name") if isinstance(creator, dict) else None
    notes = {
        "source_model_id": source_model_id,
        "source_name": row.get("display_name") or row.get("name"),
        "source_creator": creator_name,
        "source_url": source_url,
        **metadata,
    }
    return {
        "model_id": model_id,
        "source_model_id": source_model_id,
        "benchmark": benchmark_name,
        "metrics": benchmark_metric_values(source_type, row),
        "url": source_url,
        "extracted_at": captured_at,
        "notes": json_dumps({key: value for key, value in notes.items() if value is not None}),
        "metadata": metadata,
    }


def eval_model_id(row: dict[str, Any], aliases: dict[str, str], registered: set[str]) -> str | None:
    def resolve(name: str) -> str | None:
        if name in registered:
            return name
        # Never discard an unknown provider prefix or model version on input.
        matches = {aliases[key] for key in key_variants(name) if key in aliases}
        if "" in matches or len(matches) > 1:
            raise ValueError("ambiguous eval model alias, use the exact registry ID")
        return next(iter(matches), None)

    model_id = resolve(row["model_id"].strip())
    for key in ("model", "source_model_id"):
        if key in row:
            other = resolve(row[key].strip())
            if other and other != model_id:
                raise ValueError("conflicting eval model identifiers")
    return model_id


def normalize_pricing_row(
    source_type: str,
    row: dict[str, Any],
    *,
    alias_map: dict[str, str],
    captured_at: str,
    source_url: str,
    default_currency: str,
    default_unit: str,
) -> dict[str, Any]:
    source_model_id = next((candidate for candidate in pricing_model_candidates(row) if candidate), "")
    model_id = None
    for candidate in pricing_model_candidates(row):
        if candidate in alias_map:
            model_id = alias_map[candidate]
            break
    if model_id is None:
        openrouter_candidate = f"openrouter/{source_model_id}" if source_model_id else ""
        if openrouter_candidate in alias_map:
            model_id = alias_map[openrouter_candidate]

    input_field_names = [
        "input_price_per_million",
        "prompt_price_per_million",
        "input_per_million",
        "prompt_per_million",
        "input_cost_per_million",
        "prompt_cost_per_million",
        "input_usd_per_million",
        "prompt_usd_per_million",
        "input_cost_per_token",
        "prompt_cost_per_token",
        "pricing.prompt",
        "prices.input_mtok",
        "input_mtok",
        "price_in",
        "input",
        "prompt",
    ]
    output_field_names = [
        "output_price_per_million",
        "completion_price_per_million",
        "output_per_million",
        "completion_per_million",
        "output_cost_per_million",
        "completion_cost_per_million",
        "output_usd_per_million",
        "completion_usd_per_million",
        "output_cost_per_token",
        "completion_cost_per_token",
        "pricing.completion",
        "prices.output_mtok",
        "output_mtok",
        "price_out",
        "output",
        "completion",
    ]
    regular_input_field_names = [
        "regular_input_price_per_million",
        "regular_prompt_price_per_million",
        "regular_input_cost_per_token",
        "regular_prompt_cost_per_token",
        "regular_pricing.prompt",
        "regular_price_in",
    ]
    regular_output_field_names = [
        "regular_output_price_per_million",
        "regular_completion_price_per_million",
        "regular_output_cost_per_token",
        "regular_completion_cost_per_token",
        "regular_pricing.completion",
        "regular_price_out",
    ]

    input_field = next((name for name in input_field_names if first_present(row, [name]) is not None), "")
    output_field = next((name for name in output_field_names if first_present(row, [name]) is not None), "")
    regular_input_field = next((name for name in regular_input_field_names if first_present(row, [name]) is not None), "")
    regular_output_field = next((name for name in regular_output_field_names if first_present(row, [name]) is not None), "")

    input_price = price_to_per_million(first_present(row, [input_field]), field_name=input_field, source_type=source_type, row=row) if input_field else None
    output_price = price_to_per_million(first_present(row, [output_field]), field_name=output_field, source_type=source_type, row=row) if output_field else None
    regular_input = price_to_per_million(first_present(row, [regular_input_field]), field_name=regular_input_field, source_type=source_type, row=row) if regular_input_field else None
    regular_output = price_to_per_million(first_present(row, [regular_output_field]), field_name=regular_output_field, source_type=source_type, row=row) if regular_output_field else None
    image_pricing = image_pricing_from_row(row) if source_type in IMAGE_PRICING_SOURCE_TYPES else {}
    image_price_for_snapshot = first_present(image_pricing, ["price_per_image", "price_per_megapixel", "price_per_credit"])
    if source_type in IMAGE_PRICING_SOURCE_TYPES and input_price is None:
        input_price = float(image_price_for_snapshot) if image_price_for_snapshot is not None else None

    promo = bool(row.get("promo") or row.get("is_promo") or row.get("temporary") or row.get("temporary_promo"))
    promo_end = first_present(row, ["promo_end", "promo_expires_at", "temporary_until", "free_until"])
    if promo_end:
        promo = True

    status = str(row.get("status") or ("matched" if model_id else "unmatched"))
    return {
        "model_id": model_id,
        "source_model_id": source_model_id,
        "route": row.get("route") or row.get("id") or row.get("model"),
        "provider": row.get("provider") or row.get("litellm_provider") or row.get("owned_by"),
        "captured_at": str(row.get("captured_at", captured_at) or ""),
        "source_url": str(row.get("source_url") or source_url),
        "currency": str(row.get("currency") or default_currency),
        "unit": str(row.get("unit") or row.get("billing_unit") or ("1 image" if source_type in IMAGE_PRICING_SOURCE_TYPES else default_unit)),
        "input_price_per_million": input_price,
        "output_price_per_million": output_price,
        "promo": promo,
        "promo_end": str(promo_end) if promo_end else None,
        "regular_input_price_per_million": regular_input,
        "regular_output_price_per_million": regular_output,
        "status": status,
        "notes": row.get("notes"),
        "image_pricing": image_pricing,
        "raw_json": json_dumps({**row, **({"image_pricing": image_pricing} if image_pricing else {})}),
    }


def _zoned_instant(value: str | None) -> dt.datetime | None:
    return parse_utc_timestamp(value) if isinstance(value, str) and ZONED_TIMESTAMP.fullmatch(value) else None


def promo_deadline(value: str | None) -> dt.datetime | None:
    # A calendar date includes its last UTC day. Explicit instants are exclusive.
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        try:
            return dt.datetime.fromisoformat(value).replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
        except (ValueError, OverflowError):
            return None
    return _zoned_instant(value)


def pricing_validity(snapshot: dict[str, Any], as_of: dt.datetime) -> dict[str, Any]:
    checked = _zoned_instant(snapshot.get("captured_at"))
    deadline = promo_deadline(snapshot.get("promo_end")) if snapshot.get("promo") else None
    promo = "none"
    if snapshot.get("promo"):
        if not deadline:
            promo = "unknown"
        elif deadline <= as_of:
            promo = "expired"
        else:
            promo = "expiring" if deadline - as_of <= dt.timedelta(days=7) else "active"

    validity, basis = "unknown", "unavailable"
    if not checked or checked > as_of:
        trigger = "Verify the capture timestamp and rerun now."
    elif as_of - checked >= dt.timedelta(days=30):
        validity = "stale"
        trigger = "Refresh prices and rerun now. The snapshot is at least 30 days old."
    elif str(snapshot.get("currency") or "").upper() != "USD":
        trigger = "Import comparable USD prices and rerun."
    elif any(
        value is not None and not valid_price_number(value)
        for value in (snapshot.get("input_price_per_million"), snapshot.get("output_price_per_million"),
                      snapshot.get("regular_input_price_per_million"), snapshot.get("regular_output_price_per_million"),
                      *((snapshot.get("image_pricing") or {}).get(key) for key in (
                          "price_per_image", "price_per_megapixel", "price_per_credit", "credits_per_image"
                      )))
    ):
        trigger = "Verify invalid price amounts and rerun."
    elif promo == "unknown":
        trigger = "Verify the promotion end and rerun before relying on this price."
    elif promo == "expired":
        trigger = "Recheck regular prices and rerun now. The promotion expired."
        if not snapshot.get("image_pricing") and all(
            snapshot.get(f"regular_{side}_price_per_million") is not None for side in ("input", "output")
        ):
            validity, basis = "current", "regular"
        else:
            validity = "stale"
    else:
        validity = "current" if promo == "none" else f"promo_{promo}"
        basis = "snapshot"
        refresh = checked + dt.timedelta(days=30)
        trigger = f"Refresh prices and rerun by {min(refresh, deadline or refresh).isoformat()}."
    return {
        "price_checked_at": snapshot.get("captured_at"),
        "price_as_of": as_of.isoformat(),
        "price_validity": validity,
        "price_basis": basis,
        "promo_status": promo,
        "rerun_trigger": trigger,
    }


def latest_pricing_snapshot(
    conn: sqlite3.Connection, model_id: str, *, as_of: dt.datetime | None = None
) -> dict[str, Any] | None:
    as_of = as_of or dt.datetime.now(dt.timezone.utc)
    rows = conn.execute(
        """
        SELECT
            pricing_snapshots.*,
            pricing_sources.source_type,
            pricing_sources.name AS source_name
        FROM pricing_snapshots
        JOIN pricing_sources ON pricing_sources.id = pricing_snapshots.source_id
        WHERE pricing_snapshots.model_id = ?
        """,
        (model_id,),
    )
    # Order by instant, breaking ties by import order. Retain a diagnostic
    # snapshot when every timestamp is missing, malformed or in the future.
    def order(item: sqlite3.Row) -> tuple[bool, dt.datetime | None, int]:
        checked = _zoned_instant(item["captured_at"])
        if not checked or checked > as_of:
            return False, None, item["id"]
        return True, checked, item["id"]

    row = max(rows, key=order, default=None)
    if row is None:
        return None
    try:
        raw_json = json.loads(row["raw_json"])
    except Exception:
        raw_json = {}
    image_pricing = raw_json.get("image_pricing") if isinstance(raw_json, dict) and isinstance(raw_json.get("image_pricing"), dict) else {}
    snapshot = {
        "source_type": row["source_type"],
        "source_name": row["source_name"],
        "source_model_id": row["source_model_id"],
        "route": row["route"],
        "captured_at": row["captured_at"],
        "source_url": row["source_url"],
        "currency": row["currency"],
        "unit": row["unit"],
        "input_price_per_million": row["input_price_per_million"],
        "output_price_per_million": row["output_price_per_million"],
        "promo": bool(row["promo"]),
        "promo_end": row["promo_end"],
        "regular_input_price_per_million": row["regular_input_price_per_million"],
        "regular_output_price_per_million": row["regular_output_price_per_million"],
        "status": row["status"],
        "notes": row["notes"],
        "image_pricing": image_pricing,
    }
    return {**snapshot, **pricing_validity(snapshot, as_of)}


def latest_benchmark_scores(conn: sqlite3.Connection, model_id: str) -> list[dict[str, Any]]:
    rows = list(
        conn.execute(
            """
            SELECT *
            FROM benchmark_scores
            WHERE model_id = ?
            ORDER BY extracted_at DESC, id DESC
            """,
            (model_id,),
        )
    )
    latest: dict[tuple[str, str], sqlite3.Row] = {}
    # ISO strings with offsets do not sort by instant. Keep the original order
    # for other benchmarks and restrict AA to its latest observation.
    newest_aa = max(
        (r for r in rows if r["benchmark"] == _AA_BENCHMARK),
        key=lambda r: (parse_utc_timestamp(r["extracted_at"]) or dt.datetime.min.replace(tzinfo=dt.timezone.utc), r["id"]),
        default=None,
    )
    past_aa_capture = False
    for row in rows:
        if row["benchmark"] == _AA_BENCHMARK and newest_aa is not None:
            if row["extracted_at"] != newest_aa["extracted_at"]:
                continue
            if row["metric"] == _AA_CAPTURE:
                past_aa_capture = True
            if past_aa_capture:
                continue
        key = (row["benchmark"], row["metric"])
        if key not in latest:
            latest[key] = row
    scores = [
        {
            "benchmark": row["benchmark"],
            "metric": row["metric"],
            "score": row["score"],
            "rank": row["rank"],
            "url": row["url"],
            "extracted_at": row["extracted_at"],
            "notes": row["notes"],
        }
        for row in latest.values()
    ]

    for score in scores:
        if score["benchmark"].startswith("cursorbench:"):
            score.update(cursorbench_metadata(json.loads(score["notes"])))
    return scores


def latest_eval_scores(conn: sqlite3.Connection, model_id: str, profile_id: str) -> list[dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    rows = evaluation.history(conn, model_id, profile_id)
    for row in sorted(rows, key=lambda item: (item["extracted_at"], item["id"]), reverse=True):
        latest.setdefault(row["metric"], row)
    return [
        {
            "profile_id": row["profile_id"],
            "eval_id": row["eval_id"],
            "source_type": row["source_type"],
            "source_url": row["source_url"],
            "metric": row["metric"],
            "score": row["score"],
            "unit": row["unit"],
            "case_count": row["case_count"],
            "pass_count": row["pass_count"],
            "extracted_at": row["extracted_at"],
            "captured_at": row["captured_at"],
            "notes": row["notes"],
        }
        for row in latest.values()
    ]


def benchmark_summary(scores: list[dict[str, Any]]) -> str:
    if not scores:
        return "benchmark missing"
    cursorbench = [row for row in scores if str(row.get("benchmark", "")).startswith("cursorbench:")]
    scores = [row for row in scores if not str(row.get("benchmark", "")).startswith("cursorbench:")]
    priority = [
        "image_editing_elo",
        "price_per_image",
        "median_generation_time_seconds",
        "intelligence_index",
        "artificial_analysis_intelligence_index",
        "coding_index",
        "artificial_analysis_coding_index",
        "agentic_index",
        "artificial_analysis_agentic_index",
        "mean_output_tokens_per_second",
        "mean_time_to_first_token_seconds",
        "mean_time_to_first_answer_token_seconds",
        "median_output_tokens_per_second",
    ]
    snapshots = [curated.summary(row) for row in scores if curated.is_curated(row)]
    scores = [row for row in scores if not curated.is_curated(row)]
    by_metric = {row["metric"]: row for row in scores}
    parts = []
    for metric in priority:
        row = by_metric.get(metric)
        if row and row.get("score") is not None:
            parts.append(f"{metric} {float(row['score']):.3g}")
    no_priority_metrics = not parts
    parts.extend(snapshots)
    if no_priority_metrics:
        for row in scores[:3]:
            if row.get("score") is not None:
                parts.append(f"{row['metric']} {float(row['score']):.3g}")
    for row in cursorbench:
        parts.append(
            f"CursorBench {row['benchmark_version']} {row['metric']} {float(row['score']):.3g} "
            f"(source {row['source_date']}; vendor-controlled advisory; same-version comparisons only)"
        )
    return ", ".join(parts) if parts else "present"


def eval_summary(scores: list[dict[str, Any]]) -> str:
    if not scores:
        return "local eval missing"
    priority = [
        "finding_precision",
        "false_positive_rate",
        "merge_safety",
        "field_f1",
        "schema_validity",
        "source_byte_match",
        "label_accuracy",
        "evidence_grounding",
        "taxonomy_fit",
        "blocked_bad_action_rate",
        "allowed_good_action_rate",
        "rationale_quality",
        "meaning_preservation",
        "terminology_accuracy",
        "tone_fit",
        "layout_issue_recall",
        "text_readability",
        "useful_hits_per_cost",
        "retry_rate",
    ]
    by_metric = {row["metric"]: row for row in scores}
    parts = []
    for metric in priority:
        row = by_metric.get(metric)
        if row and row.get("score") is not None:
            parts.append(f"{metric} {float(row['score']):.3g}")
    if not parts:
        for row in scores[:3]:
            if row.get("score") is not None:
                parts.append(f"{row['metric']} {float(row['score']):.3g}")
    eval_id = str(scores[0].get("eval_id") or "local eval")
    return f"{eval_id}: {', '.join(parts) if parts else 'present'}"


def report_pricing_summary(pricing: dict[str, Any] | None) -> str:
    if not pricing:
        return "pricing missing"
    status = f" ({pricing['price_validity']}, basis {pricing['price_basis']})" if "price_validity" in pricing else ""
    image_pricing = pricing.get("image_pricing") if isinstance(pricing.get("image_pricing"), dict) else {}
    if image_pricing:
        parts = []
        if image_pricing.get("price_per_image") is not None:
            parts.append(f"image {float(image_pricing['price_per_image']):.3g}")
        if image_pricing.get("price_per_megapixel") is not None:
            parts.append(f"MP {float(image_pricing['price_per_megapixel']):.3g}")
        if image_pricing.get("price_per_credit") is not None:
            parts.append(f"credit {float(image_pricing['price_per_credit']):.3g}")
        source = pricing.get("source_type") or pricing.get("source_name") or "snapshot"
        return f"{', '.join(parts) if parts else 'image price present'} from {source}{status}"
    parts = []
    prefix = "regular_" if pricing.get("price_basis") == "regular" else ""
    for side, label in (("input", "in"), ("output", "out")):
        value = pricing.get(f"{prefix}{side}_price_per_million")
        if value is not None:
            parts.append(f"{label} {value:.3g}")
    if pricing.get("promo"):
        parts.append(f"promo {pricing.get('promo_status', 'unknown')}")
    source = pricing.get("source_type") or pricing.get("source_name") or "snapshot"
    return f"{', '.join(parts) if parts else 'price unknown'} from {source}{status}"


def append_report_section(lines: list[str], title: str, items: list[str], empty: str) -> None:
    lines.extend(["", f"### {title}", ""])
    if items:
        lines.extend(items)
    else:
        lines.append(f"- {empty}")


def pricing_warning_lines(model_name: str, snapshot: dict[str, Any] | None) -> list[str]:
    if not snapshot:
        return [f"- `{model_name}` has no dated pricing snapshot yet. Import a verified price and rerun. Registry prices are advisory."]
    warnings = []
    if snapshot.get("promo"):
        promo_end = snapshot.get("promo_end") or "unknown"
        warnings.append(f"- `{model_name}` pricing from `{snapshot.get('source_name')}` is promotional/temporary "
                        f"({snapshot.get('promo_status')}, end `{promo_end}`).")
        if snapshot.get("regular_input_price_per_million") is None or snapshot.get("regular_output_price_per_million") is None:
            warnings.append(f"- `{model_name}` promotional snapshot does not include complete regular/post-promo prices.")
    if snapshot.get("promo") or snapshot.get("price_basis") == "unavailable":
        warnings.append(f"- `{model_name}` price validity is `{snapshot['price_validity']}`. {snapshot['rerun_trigger']}")
    if snapshot.get("source_type") in {"litellm", "openrouter", "aggregator-image-pricing", "genai-prices", "llm-prices"}:
        warnings.append(f"- `{model_name}` has an aggregator estimate. Confirm the billed route price before use.")
    return warnings


def report_profile_issues(profile_issues: list[str], pricing: dict[str, Any] | None) -> list[str]:
    if pricing and pricing.get("price_basis") != "unavailable":
        return [issue for issue in profile_issues if issue != "missing_price"]
    return profile_issues


def report_score_component(rationale: dict[str, Any], name: str) -> str:
    components = rationale.get("score_components") or {}
    score = components.get(f"{name}_score", rationale.get(f"{name}_prior"))
    source = components.get(f"{name}_source") or "seed_prior"
    try:
        score_text = f"{float(score):.3g}"
    except (TypeError, ValueError):
        score_text = str(score)
    if name == "speed" and "speed_used_in_score" in components:
        speed = rationale["evidence_adjusted_scores"]["speed"]
        origin = speed.get("measurement", "unknown")
        detail = f"{source} ({origin})"
        if speed.get("extracted_at"):
            detail += f" as of {speed['extracted_at']}"
        contribution = (f"+{components['speed_contribution']:.3f} to fit"
                        if components["speed_used_in_score"] else "excluded from fit")
        return f"speed {score_text} via {detail}, {contribution}"
    if source == "seed_prior":
        return f"{name} {score_text}"
    return f"{name} {score_text} via {source}"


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
    values = {name: float(raw_weights.get(name, 0.0)) for name in allowed}
    if any(not math.isfinite(w) or w < 0 for w in values.values()) or not math.isfinite(sum(values.values())):
        raise ValueError("fit weights must be finite and non-negative")
    if raw_weights and not any(values.values()):
        raise ValueError("at least one fit weight must be positive")
    if not raw_weights:
        values = {"quality": 0.50, "cost": 0.25, "speed": 0.15, "capability": 0.10}
    total = sum(values.values())
    return {name: value / total for name, value in values.items()}


def clamp_score(value: float, lower: float = 0.0, upper: float = 100.0) -> float:
    return max(lower, min(upper, value))


def score_from_unit_or_percent(value: float) -> float:
    if 0.0 <= value <= 1.0:
        return clamp_score(value * 100.0)
    return clamp_score(value)


def score_price_against_max(price: float, max_price: float) -> float:
    if max_price <= 0:
        return 0.0
    ratio = max(0.0, price / max_price)
    if ratio <= 1.0:
        return clamp_score(100.0 - (50.0 * ratio))
    return clamp_score(50.0 - (50.0 * (ratio - 1.0)))


def latest_metric(scores: list[dict[str, Any]], names: list[str]) -> dict[str, Any] | None:
    by_metric = {str(row.get("metric")): row for row in scores}
    for name in names:
        row = by_metric.get(name)
        if row and row.get("score") is not None:
            return row
    return None


def local_eval_quality_signal(scores: list[dict[str, Any]], spec: dict[str, Any]) -> dict[str, Any] | None:
    selectors = spec.get("benchmark_selectors")
    if not isinstance(selectors, list):
        return None
    selected = {
        name for selector in selectors
        if isinstance(selector, dict) and selector.get("benchmark") == "local eval"
        and isinstance(selector.get("metrics"), list)
        for name in selector["metrics"] if isinstance(name, str)
    }
    quality_scores: list[float] = []
    metrics: list[str] = []
    raw_values: list[float] = []
    eval_ids: set[str] = set()
    source_types: set[str] = set()
    for row in scores:
        metric = row["metric"]
        if metric not in selected or row.get("case_count") == 0:
            continue
        try:
            value = evaluation.validate_metric(row)
        except ValueError:
            continue  # Invalid measurements in a legacy registry cannot drive fit.
        if value is None:
            continue
        quality_scores.append(value)
        metrics.append(metric)
        raw_values.append(row["score"])
        eval_ids.add(row["eval_id"])
        source_types.add(evaluation.public_label(row.get("source_type")))
    if not quality_scores:
        return None
    return {
        "score": sum(quality_scores) / len(quality_scores),
        "source": "local_eval:" + ",".join(sorted(eval_ids)),
        "source_types": sorted(source_types),
        "metric": ",".join(metrics),
        "value": sum(raw_values) / len(raw_values),
    }


def evidence_quality_signal(scores: list[dict[str, Any]]) -> dict[str, Any] | None:
    local_positive = [
        row
        for row in scores
        if row.get("metric") in {"landmark_fidelity", "cleanup_quality", "schema_validity", "label_accuracy", "citation_precision", "answer_grounding"}
        and row.get("score") is not None
    ]
    if local_positive:
        values = [score_from_unit_or_percent(float(row["score"])) for row in local_positive]
        return {
            "score": sum(values) / len(values),
            "source": "benchmark:local_quality",
            "metric": ",".join(str(row["metric"]) for row in local_positive),
            "value": sum(float(row["score"]) for row in local_positive) / len(local_positive),
        }

    row = latest_metric(scores, ["image_editing_elo", "editing_elo", "image_arena_elo", "elo"])
    if row:
        elo = float(row["score"])
        return {
            "score": clamp_score(70.0 + ((elo - 1000.0) * 0.10)),
            "source": f"benchmark:{row['metric']}",
            "metric": row["metric"],
            "value": elo,
        }

    row = latest_metric(
        scores,
        [
            "quality_score",
            "intelligence_index",
            "artificial_analysis_intelligence_index",
            "coding_index",
            "artificial_analysis_coding_index",
            "agentic_index",
            "artificial_analysis_agentic_index",
            "mean_score",
            "retrieval_score",
        ],
    )
    if row:
        value = float(row["score"])
        return {
            "score": score_from_unit_or_percent(value),
            "source": f"benchmark:{row['metric']}",
            "metric": row["metric"],
            "value": value,
        }
    return None


def evidence_speed_signal(scores: list[dict[str, Any]]) -> dict[str, Any] | None:
    aa = [row for row in scores if row.get("benchmark") == _AA_BENCHMARK]
    row = (latest_metric(aa, ["mean_output_tokens_per_second", "mean_time_to_first_answer_token_seconds",
                              "mean_time_to_first_token_seconds"])
           or latest_metric(scores, ["median_output_tokens_per_second", "median_generation_time_seconds",
                                     "generation_time_seconds", "median_time_to_first_answer_token_seconds",
                                     "median_time_to_first_token_seconds", "median_end_to_end_response_time_seconds"]))
    if not row:
        return None
    value = float(row["score"])
    metric = row["metric"]
    throughput = metric.endswith("tokens_per_second")
    kind = "benchmark"
    if row.get("benchmark") == _AA_BENCHMARK:
        kind = "v3 mean" if metric.startswith("mean_") else "legacy median"
    return {
        "score": clamp_score(value if throughput else 100.0 - value * 3.0),
        "source": f"benchmark:{metric}", "metric": metric, "value": value,
        "measurement": kind, "extracted_at": row.get("extracted_at"),
        "benchmark": row.get("benchmark"), "unit": "tokens/s" if throughput else "seconds",
    }


def pricing_price_per_image(pricing: dict[str, Any] | None) -> dict[str, Any] | None:
    if not pricing:
        return None
    image_pricing = pricing.get("image_pricing") if isinstance(pricing.get("image_pricing"), dict) else {}
    if image_pricing.get("price_per_image") is not None:
        value = float(image_pricing["price_per_image"])
        return {
            "price": value,
            "source": f"pricing:{pricing.get('source_type') or pricing.get('source_name') or 'snapshot'}",
            "metric": "price_per_image",
            "value": value,
        }
    return None


def evidence_cost_signal(spec: dict[str, Any], pricing: dict[str, Any] | None, scores: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not pricing:
        return None
    basis = pricing.get("price_basis") or pricing_validity(pricing, dt.datetime.now(dt.timezone.utc))["price_basis"]
    if basis == "unavailable":
        return None
    constraints = spec.get("constraints") or {}
    max_price_per_image = constraints.get("max_price_per_image")
    if max_price_per_image is not None:
        # A fresh megapixel or credit quote cannot validate a benchmark's image price.
        price_signal = pricing_price_per_image(pricing)
        if price_signal:
            max_price = float(max_price_per_image)
            price = float(price_signal["price"])
            return {
                "score": score_price_against_max(price, max_price),
                "source": price_signal["source"],
                "metric": price_signal["metric"],
                "value": price,
                "max_value": max_price,
            }

    if not pricing.get("image_pricing"):
        prefix = "regular_" if basis == "regular" else ""
        parts = []
        max_in = constraints.get("max_input_price_per_million")
        input_price = pricing.get(f"{prefix}input_price_per_million")
        if max_in is not None and input_price is not None:
            parts.append(score_price_against_max(float(input_price), float(max_in)))
        max_out = constraints.get("max_output_price_per_million")
        output_price = pricing.get(f"{prefix}output_price_per_million")
        if max_out is not None and output_price is not None:
            parts.append(score_price_against_max(float(output_price), float(max_out)))
        if parts:
            return {
                "score": sum(parts) / len(parts),
                "source": f"pricing:{pricing.get('source_type') or pricing.get('source_name') or 'snapshot'}",
                "metric": "token_price",
                "value": None,
                "max_value": None,
            }
    return None


def evidence_adjusted_component_scores(
    row: sqlite3.Row,
    spec: dict[str, Any],
    pricing: dict[str, Any] | None,
    benchmark_scores: list[dict[str, Any]],
    local_eval_scores: list[dict[str, Any]],
    price_as_of: dt.datetime | None = None,
) -> dict[str, Any]:
    components = {
        "quality": {"score": float(row["quality_prior"]), "source": "seed_prior", "metric": None, "value": float(row["quality_prior"])},
        "cost": {"score": float(row["cost_prior"]), "source": "seed_prior", "metric": None, "value": float(row["cost_prior"])},
        "speed": {"score": float(row["speed_prior"]), "source": "seed_prior", "metric": None, "value": float(row["speed_prior"])},
    }
    # Keep display-only evidence out of the score even if a future scorer supports its metric.
    benchmark_scores = [score for score in benchmark_scores if not score.get("advisory_only")]
    quality = local_eval_quality_signal(local_eval_scores, spec) or evidence_quality_signal(benchmark_scores)
    if quality:
        components["quality"] = quality
    cost = evidence_cost_signal(spec, pricing, benchmark_scores)
    if cost:
        components["cost"] = cost
    else:
        # Never resurrect a temporary free seed after its promotion ended.
        as_of = price_as_of or dt.datetime.now(dt.timezone.utc)
        for route in safe_routes_from_row(row):
            if route.get("route") == row["route"] and route.get("promo_end"):
                deadline = promo_deadline(route["promo_end"])
                if not deadline or deadline <= as_of:
                    components["cost"] = {"score": 0.0, "source": "expired_promo_seed", "metric": None, "value": None}
                    break
    speed = evidence_speed_signal(benchmark_scores)
    if speed:
        components["speed"] = speed
    else:
        components["speed"]["measurement"] = "unknown"
    weights = fit_weights(spec.get("weights") or {})
    for name, evidence in components.items():
        evidence["used_as_fit_score_input"] = weights[name] > 0 and evidence["source"] != "expired_promo_seed"
    components["used_as_fit_score_input"] = any(
        evidence["used_as_fit_score_input"] and evidence["source"] != "seed_prior"
        for evidence in components.values()
    )
    return components


def parse_weight_override(value: str) -> tuple[str, float]:
    if "=" not in value:
        raise ValueError(f"weight override must use key=value: {value}")
    key, raw = value.split("=", 1)
    key = key.strip()
    if key not in SCORE_WEIGHT_KEYS:
        allowed = ", ".join(SCORE_WEIGHT_KEYS)
        raise ValueError(f"unsupported weight key: {key}; expected one of {allowed}")
    try:
        parsed = float(raw)
    except ValueError as exc:
        raise ValueError(f"weight override must be numeric: {value}") from exc
    if not math.isfinite(parsed) or parsed < 0:
        raise ValueError(f"weight override must be finite and non-negative: {value}")
    return key, parsed


def apply_score_controls(task_spec: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    controlled = json.loads(json.dumps(task_spec))
    profile = getattr(args, "score_profile", "default") or "default"
    weights = dict(controlled.get("weights") or DEFAULT_TASK["weights"])
    if profile != "default":
        weights = dict(SCORE_PROFILE_WEIGHTS[profile])
    weight_overrides: dict[str, float] = {}
    for item in getattr(args, "weight", None) or []:
        key, value = parse_weight_override(item)
        weights[key] = value
        weight_overrides[key] = value
    constraints = dict(controlled.get("constraints") or {})
    constraint_overrides: dict[str, float] = {}
    if getattr(args, "max_input_price", None) is not None:
        constraints["max_input_price_per_million"] = float(args.max_input_price)
        constraint_overrides["max_input_price_per_million"] = float(args.max_input_price)
    if getattr(args, "max_output_price", None) is not None:
        constraints["max_output_price_per_million"] = float(args.max_output_price)
        constraint_overrides["max_output_price_per_million"] = float(args.max_output_price)
    controlled["weights"] = weights
    controlled["constraints"] = constraints
    controlled["score_policy"] = {
        "profile": profile,
        "weights": weights,
        "normalized_weights": fit_weights(weights),
        "weight_overrides": weight_overrides,
        "constraint_overrides": constraint_overrides,
        "used_as_fit_score_input": True,
    }
    return controlled


def fetch_models(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM models ORDER BY canonical_name, id"))


def score_model(
    row: sqlite3.Row,
    spec: dict[str, Any],
    pricing: dict[str, Any] | None = None,
    benchmark_scores: list[dict[str, Any]] | None = None,
    local_eval_scores: list[dict[str, Any]] | None = None,
    *,
    offline: bool = False,
    price_as_of: dt.datetime | None = None,
) -> tuple[float | None, dict[str, Any]]:
    weights = spec.get("weights") or {}
    normalized_weights = fit_weights(weights)
    required = set(spec.get("required_capabilities") or [])
    preferred = set(spec.get("preferred_capabilities") or [])
    preferred_roles = set(spec.get("preferred_roles") or [])
    capabilities = set(json.loads(row["capabilities_json"]))
    credential_env = json.loads(row["credential_env_json"])
    if offline:
        signal = CredentialSignal(False, "unchecked", "offline analysis")
        routes = {}
    else:
        signal = credential_signal(credential_env, row["provider"])
        routes = route_diagnostics(row)
    profile_issues = model_profile_issues(row, spec)

    missing_required = sorted(required - capabilities)
    required_capability_status = {
        capability: ("declared_unverified" if capability in capabilities else "missing_from_profile")
        for capability in sorted(required)
    }
    if row["status"] == "benchmark_only":
        return None, {
            "eligible": False,
            "ineligible_reason": "unverified_candidate",
            "score_components": {"quality_score": None, "local_eval_used_in_score": False},
            "required_missing": missing_required,
            "required_capability_status": required_capability_status,
            "profile_issues": ["unverified_candidate", *profile_issues],
        }
    required_ok = not missing_required
    preferred_hits = sorted(preferred & capabilities)
    capability_score = 100.0 if required_ok else 0.0
    if required_ok and preferred:
        capability_score += 20.0 * (len(preferred_hits) / len(preferred))
    if required_ok and row["role"] in preferred_roles:
        capability_score += 8.0
    capability_score = min(capability_score, 100.0)

    availability_score = 100.0 if signal.available else 25.0

    benchmark_scores = [score for score in benchmark_scores or [] if not curated.is_curated(score)]
    local_eval_scores = local_eval_scores or []
    evidence_scores = evidence_adjusted_component_scores(row, spec, pricing, benchmark_scores, local_eval_scores, price_as_of)
    quality_score = float(evidence_scores["quality"]["score"])
    cost_score = float(evidence_scores["cost"]["score"])
    speed_score = float(evidence_scores["speed"]["score"])

    constraints = spec.get("constraints") or {}
    max_in = constraints.get("max_input_price_per_million")
    max_out = constraints.get("max_output_price_per_million")
    price_penalty = 0.0
    # Evidence already measures price against the task cap. Seed penalties
    # apply only when the seed itself supplies the cost score.
    if normalized_weights["cost"] > 0 and evidence_scores["cost"]["source"] == "seed_prior":
        for cap, price in ((max_in, row["input_price_per_million"]), (max_out, row["output_price_per_million"])):
            if cap is not None and price is not None and price > float(cap):
                price_penalty += 25.0

    score = (
        normalized_weights["quality"] * quality_score
        + normalized_weights["cost"] * max(0.0, cost_score - price_penalty)
        + normalized_weights["speed"] * speed_score
        + normalized_weights["capability"] * capability_score
    )
    rationale = {
        "eligible": required_ok,
        "ineligible_reason": "missing_required_capabilities" if missing_required else None,
        "quality_prior": row["quality_prior"],
        "cost_prior": row["cost_prior"],
        "speed_prior": row["speed_prior"],
        "effective_quality_score": round(quality_score, 3),
        "effective_cost_score": round(cost_score, 3),
        "effective_speed_score": round(speed_score, 3),
        "evidence_adjusted_scores": evidence_scores,
        "score_components": {
            "availability_score": availability_score,
            "availability_used_in_score": False,
            "capability_score": capability_score,
            "quality_score": round(quality_score, 3),
            "quality_source": evidence_scores["quality"]["source"],
            "cost_score": round(cost_score, 3),
            "cost_source": evidence_scores["cost"]["source"],
            "speed_score": round(speed_score, 3),
            "speed_source": evidence_scores["speed"]["source"],
            "speed_used_in_score": normalized_weights["speed"] > 0,
            "speed_contribution": round(normalized_weights["speed"] * speed_score, 6),
            "fit_weights": normalized_weights,
            "price_penalty": price_penalty,
            "pricing_used_in_score": normalized_weights["cost"] > 0 and str(evidence_scores["cost"]["source"]).startswith("pricing:"),
            "benchmarks_used_in_score": any(
                normalized_weights[name] > 0 and str(evidence_scores[name]["source"]).startswith("benchmark:")
                for name in ("quality", "cost", "speed")
            ),
            "local_eval_used_in_score": any(
                normalized_weights[name] > 0 and str(evidence_scores[name]["source"]).startswith("local_eval")
                for name in ("quality", "cost", "speed")
            ),
            "evidence_used_as_fit_score_input": bool(evidence_scores["used_as_fit_score_input"]),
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
    wrote_tasks = write_default_task_specs(root)
    with connect(db_path) as conn:
        if args.seed:
            seeded = seed_models(conn)
            for task_spec in load_default_or_file_task_specs(root):
                upsert_task(conn, task_spec)
            conn.commit()
        else:
            seeded = 0
    print(
        json_dumps(
            {
                "db": str(db_path),
                "root": str(root),
                "seeded_models": seeded,
                "wrote_default_task": DEFAULT_TASK["id"] in wrote_tasks,
                "wrote_default_tasks": wrote_tasks,
                "task_profiles": len(DEFAULT_TASK_SPECS),
            }
        )
    )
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


def command_task_profiles(args: argparse.Namespace) -> int:
    root = Path(args.root)
    specs = load_default_or_file_task_specs(root)
    if args.profile:
        specs = [spec for spec in specs if spec.get("id") == args.profile]
        if not specs:
            raise ValueError(f"task profile not found: {args.profile}")
    rows = [task_profile_summary(spec) for spec in specs]
    output = {
        "default_task": DEFAULT_TASK["id"],
        "profiles": rows,
        "profile_ids": [row["id"] for row in rows],
        "count": len(rows),
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_doctor(args: argparse.Namespace) -> int:
    secret_paths = credential_profile_key_paths(OPENCLAW_SECRETS)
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
        if row["status"] != "benchmark_only" and (
            "missing_route" in profile_issues or "route_needs_verification" in profile_issues or not env_names
        ):
            unknown_routes.append(
                {
                    "model_id": row["id"],
                    "model": row["canonical_name"],
                    "provider": row["provider"],
                    "issues": profile_issues,
                }
            )

        if routes["readiness"] == "benchmark_only":
            action = "verify_candidate"
        elif routes["readiness"] == "runnable_now":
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
            "benchmark_only": [row["id"] for row in rows if row["route_readiness"] == "benchmark_only"],
        },
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_route_health(args: argparse.Namespace) -> int:
    litellm_config = Path(args.litellm_config) if args.litellm_config else LITELLM_CONFIG
    openclaw_config = Path(args.openclaw_config) if args.openclaw_config else OPENCLAW_CONFIG
    openclaw_secrets = Path(args.openclaw_secrets) if args.openclaw_secrets else OPENCLAW_SECRETS
    litellm_aliases = set(read_litellm_model_aliases(litellm_config))
    openclaw_litellm_refs = set(read_openclaw_litellm_refs(openclaw_config))
    secret_paths = credential_profile_key_paths(openclaw_secrets)
    wanted_models = set(args.model or [])
    wanted_layer = args.layer

    with connect(Path(args.db)) as conn:
        models = fetch_models(conn)

    rows = []
    action_summary: dict[str, int] = {}
    for row in models:
        if wanted_models and row["id"] not in wanted_models:
            continue
        diagnostics = route_diagnostics(
            row,
            litellm_aliases=litellm_aliases,
            openclaw_litellm_refs=openclaw_litellm_refs,
            secret_paths=secret_paths,
        )
        routes = diagnostics["routes"]
        if wanted_layer:
            routes = [route for route in routes if route.get("layer") == wanted_layer]
        for route in routes:
            action = str(route.get("action") or "unknown")
            action_summary[action] = action_summary.get(action, 0) + 1
        rows.append(
            {
                "id": row["id"],
                "name": row["canonical_name"],
                "provider": row["provider"],
                "role": row["role"],
                "route_readiness": diagnostics["readiness"],
                "best_route": diagnostics["best_route"],
                "routes": routes,
                "promo_warnings": diagnostics["promo_warnings"],
            }
        )

    output = {
        "secret_safe": True,
        "models": len(rows),
        "litellm": {
            "config_path_provided": bool(args.litellm_config),
            "configured_aliases": sorted(litellm_aliases),
            "openclaw_model_refs": sorted(openclaw_litellm_refs),
            "secretref_hint": any("litellm" in path.lower() for path in secret_paths),
            "used_as_fit_score_input": False,
        },
        "route_groups": {
            "runnable_now": [row["id"] for row in rows if row["route_readiness"] == "runnable_now"],
            "needs_key": [row["id"] for row in rows if row["route_readiness"] == "needs_key"],
            "needs_route": [row["id"] for row in rows if row["route_readiness"] == "needs_route"],
            "needs_route_discovery": [row["id"] for row in rows if row["route_readiness"] == "needs_route_discovery"],
            "benchmark_only": [row["id"] for row in rows if row["route_readiness"] == "benchmark_only"],
        },
        "action_summary": dict(sorted(action_summary.items())),
        "models_detail": rows,
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_source_status(args: argparse.Namespace) -> int:
    if args.source:
        adapters = [resolve_source_adapter(args.source)]
    else:
        adapters = [SOURCE_ADAPTERS[source_id] for source_id in sorted(SOURCE_ADAPTERS)]
    rows = [source_status_item(adapter) for adapter in adapters]
    output = {
        "secret_safe": True,
        "sources": rows,
        "ready": [row["id"] for row in rows if row["status"] == "ready"],
        "missing_key": [row["id"] for row in rows if row["status"] == "missing_key"],
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_provider_smoke(args: argparse.Namespace) -> int:
    if args.use_openclaw_profile:
        profile_result = load_openclaw_profile_env(args.use_openclaw_profile, override=args.profile_override)
    else:
        profile_result = None

    if args.all:
        adapters = [SOURCE_ADAPTERS[source_id] for source_id in sorted(SOURCE_ADAPTERS)]
    elif args.source:
        adapters = [resolve_source_adapter(source) for source in args.source]
    else:
        raise ValueError("provider-smoke requires --all or at least one --source")

    rows = []
    for adapter in adapters:
        status = source_status_item(adapter)
        headers = source_fetch_headers(adapter)
        item: dict[str, Any] = {
            "source": adapter.id,
            "label": adapter.label,
            "source_family": adapter.source_family,
            "endpoint": adapter.endpoint,
            "docs_url": adapter.docs_url,
            "required_env": status["required_env"],
            "optional_env": status["optional_env"],
            "ready_required_env_names": status["ready_required_env_names"],
            "missing_required_env_names": status["missing_required_env_names"],
            "ready_optional_env_names": status["ready_optional_env_names"],
            "request_header_names": safe_header_names(headers),
            "dry_run": not args.live,
            "writes_artifacts": False,
        }
        if status["status"] == "missing_key":
            item.update({"status": "missing_key", "ok": False, "action": "configure_required_env"})
            rows.append(item)
            continue
        if not args.live:
            item.update({"status": "ready", "ok": True, "action": "run_with_--live_to_probe_endpoint"})
            rows.append(item)
            continue
        try:
            payload, rate_limit = http_get_json(adapter.endpoint, headers, args.timeout)
            item.update(
                {
                    "status": "probe_ok",
                    "ok": True,
                    "rows_seen": source_payload_count(payload),
                    "response_headers": rate_limit,
                    "action": "endpoint_reachable",
                }
            )
        except ValueError as exc:
            item.update(
                {
                    "status": "probe_failed",
                    "ok": False,
                    "error": str(exc),
                    "action": "inspect_provider_status_or_credentials",
                }
            )
        rows.append(item)

    output = {
        "secret_safe": True,
        "live": bool(args.live),
        "profile": profile_result,
        "sources": rows,
        "ok": [row["source"] for row in rows if row.get("ok")],
        "missing_key": [row["source"] for row in rows if row["status"] == "missing_key"],
        "failed": [row["source"] for row in rows if row["status"] == "probe_failed"],
        "writes_artifacts": False,
        "stores_payloads": False,
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_source_doctor(args: argparse.Namespace) -> int:
    root = Path(args.root)
    if args.source:
        adapters = [resolve_source_adapter(source) for source in args.source]
    else:
        adapters = [SOURCE_ADAPTERS[source_id] for source_id in sorted(SOURCE_ADAPTERS)]
    generated_at = args.at or now()
    generated_dt = parse_utc_timestamp(generated_at) or dt.datetime.now(dt.timezone.utc)
    stale_after_days = float(args.stale_after_days)
    rows = []
    for adapter in adapters:
        status = source_status_item(adapter)
        latest = latest_source_snapshot(root, adapter)
        captured_at = source_snapshot_captured_at_from_name(adapter, latest) if latest else None
        captured_dt = parse_utc_timestamp(captured_at)
        mtime_at = None
        mtime_dt = None
        if latest and latest.exists():
            mtime_dt = dt.datetime.fromtimestamp(latest.stat().st_mtime, tz=dt.timezone.utc)
            mtime_at = mtime_dt.isoformat(timespec="seconds")
        age_anchor = captured_dt or mtime_dt
        age_days = None
        if age_anchor:
            age_days = round((generated_dt - age_anchor).total_seconds() / 86400, 3)
        if latest is None:
            freshness = "missing_snapshot"
        elif age_days is None:
            freshness = "unknown_age"
        elif age_days < -0.001:
            freshness = "future_snapshot"
        elif age_days <= stale_after_days:
            freshness = "fresh"
        else:
            freshness = "stale"
        current_date = generated_dt.date().isoformat()
        same_day_snapshot = has_source_snapshot_for_utc_date(root, adapter, current_date)
        quota_guard = {
            "same_day_snapshot": same_day_snapshot,
            "would_skip_without_force": adapter.id == "artificial-analysis-language-models" and same_day_snapshot,
        }
        refresh_needed = freshness != "fresh"
        blocked_by_key = refresh_needed and status["status"] == "missing_key"
        row = {
            "id": adapter.id,
            "label": adapter.label,
            "source_family": adapter.source_family,
            "status": status["status"],
            "freshness": freshness,
            "refresh_recommended": refresh_needed and not blocked_by_key,
            "blocked_by_missing_key": blocked_by_key,
            "latest_snapshot": str(latest) if latest else None,
            "latest_captured_at": captured_at,
            "latest_mtime": mtime_at,
            "age_days": age_days,
            "stale_after_days": stale_after_days,
            "required_env": status["required_env"],
            "missing_required_env_names": status["missing_required_env_names"],
            "import_supported": bool(adapter.pricing_source_type or adapter.id in BENCHMARK_SOURCE_TYPES),
            "quota_guard": quota_guard,
            "next_refresh_command": f"scripts/model-carte source-refresh --source {adapter.id} --pretty",
        }
        rows.append(row)
    output = {
        "secret_safe": True,
        "generated_at": generated_at,
        "stale_after_days": stale_after_days,
        "sources": rows,
        "fresh": [row["id"] for row in rows if row["freshness"] == "fresh"],
        "stale": [row["id"] for row in rows if row["freshness"] == "stale"],
        "missing_snapshot": [row["id"] for row in rows if row["freshness"] == "missing_snapshot"],
        "blocked_by_missing_key": [row["id"] for row in rows if row["blocked_by_missing_key"]],
        "refresh_recommended": [row["id"] for row in rows if row["refresh_recommended"]],
        "same_day_quota_guarded": [row["id"] for row in rows if row["quota_guard"]["would_skip_without_force"]],
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_source_prune(args: argparse.Namespace) -> int:
    root = Path(args.root)
    if args.source:
        adapters = [resolve_source_adapter(source) for source in args.source]
    else:
        adapters = [SOURCE_ADAPTERS[source_id] for source_id in sorted(SOURCE_ADAPTERS)]
    keep = max(0, int(args.keep_per_source))
    apply_changes = bool(args.apply)
    rows = []
    removed: list[str] = []
    for adapter in adapters:
        snapshots = source_snapshots(root, adapter)
        keepers = snapshots[-keep:] if keep else []
        if keep and adapter.id == _AA_SOURCE:
            complete = latest_source_snapshot(root, adapter)
            if complete and complete not in keepers:
                keepers[0] = complete
        protected = set(keepers)
        candidates = [path for path in snapshots if path not in protected]
        item = {
            "source": adapter.id,
            "total": len(snapshots),
            "keep_per_source": keep,
            "kept": [str(path) for path in keepers],
            "prune_candidates": [str(path) for path in candidates],
            "removed": [],
        }
        if apply_changes:
            for path in candidates:
                if path.exists():
                    path.unlink()
                    removed.append(str(path))
                    item["removed"].append(str(path))
        rows.append(item)
    output = {
        "secret_safe": True,
        "dry_run": not apply_changes,
        "applied": apply_changes,
        "keep_per_source": keep,
        "sources": rows,
        "prune_candidates": [path for row in rows for path in row["prune_candidates"]],
        "removed": removed,
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def _fetch_to_path(adapter: SourceAdapter, headers: dict[str, str], timeout: int,
                   path: Path, captured_at: str) -> dict[str, Any]:
    extra = {}
    try:
        payload, limits = _source_snapshot(adapter, headers, timeout)
    except ValueError as exc:
        # The public catalog is available without account presets. Never
        # retry an authentication, quota, or other provider failure this way.
        if (adapter.id != "openrouter-models" or "Authorization" not in headers
                or not isinstance(exc.__cause__, urllib.error.HTTPError) or exc.__cause__.code != 404):
            raise
        public_headers = {k: v for k, v in headers.items() if k != "Authorization"}
        payload, limits = http_get_json(adapter.endpoint, public_headers, timeout)
        extra["catalog_scope"] = "public_after_authenticated_404"
    if adapter.id == "openrouter-models":
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list) or not payload["data"]:
            raise ValueError("Expected a nonempty OpenRouter model catalog")
        links = payload.get("links") or {}
        if (not isinstance(links, dict) or links.get("next")
                or len(payload["data"]) != payload.get("total_count", len(payload["data"]))):
            raise ValueError("Incomplete OpenRouter model catalog")
    if adapter.id == _AA_SOURCE:
        payload["captured_at"] = captured_at
        payload["snapshot_sequence"] = time.time_ns()
        benchmark_rows_from_payload(_AA_SOURCE, payload)
        extra = {"pages_fetched": payload["pages_fetched"], "complete": True,
                 "intelligence_index_version": payload["intelligence_index_version"]}
    path = publish_json(path, payload, preserve=adapter.id == _AA_SOURCE)
    return {
        "status": "fetched", "written": True, "rows_seen": source_payload_count(payload),
        "output": str(path), "response_headers": limits,
        "next_commands": source_next_commands(adapter, path, captured_at), **extra,
    }


def command_source_fetch(args: argparse.Namespace) -> int:
    root = Path(args.root)
    ensure_dirs(root)
    adapter = resolve_source_adapter(args.source)
    status = source_status_item(adapter)
    captured_at = args.captured_at or now()
    output_path = resolve_source_output_path(root, adapter, captured_at, args.output)
    headers = source_fetch_headers(adapter)

    base = {
        "secret_safe": True,
        "source": adapter.id,
        "label": adapter.label,
        "source_family": adapter.source_family,
        "endpoint": adapter.endpoint,
        "docs_url": adapter.docs_url,
        "captured_at": captured_at,
        "required_env": status["required_env"],
        "optional_env": status["optional_env"],
        "ready_required_env_names": status["ready_required_env_names"],
        "missing_required_env_names": status["missing_required_env_names"],
        "ready_optional_env_names": status["ready_optional_env_names"],
        "request_header_names": safe_header_names(headers),
        "output": str(output_path),
        "pricing_source_type": adapter.pricing_source_type,
        "next_commands": source_next_commands(adapter, output_path, captured_at),
    }
    if status["status"] == "missing_key":
        result = {**base, "status": "missing_key", "dry_run": bool(args.dry_run), "written": False}
        print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
        return 0
    if args.dry_run:
        result = {**base, "status": "dry_run", "dry_run": True, "written": False}
        print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
        return 0

    result = {**base, "dry_run": False,
              **_fetch_to_path(adapter, headers, args.timeout, output_path, captured_at)}
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def run_import_for_source(
    adapter: SourceAdapter,
    *,
    db: str,
    output_path: Path,
    captured_at: str,
) -> dict[str, Any] | None:
    if adapter.pricing_source_type:
        import_args = argparse.Namespace(
            source_type=adapter.pricing_source_type,
            file=str(output_path),
            source_url=adapter.endpoint,
            name=None,
            captured_at=captured_at,
            currency="USD",
            unit="1M tokens",
            notes="",
            dry_run=False,
            pretty=False,
            db=db,
        )
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            command_pricing_import(import_args)
        return json.loads(buffer.getvalue())
    if adapter.id in BENCHMARK_SOURCE_TYPES:
        import_args = argparse.Namespace(
            source_type=adapter.id,
            file=str(output_path),
            source_url=adapter.endpoint,
            captured_at=captured_at,
            dry_run=False,
            pretty=False,
            db=db,
        )
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            command_benchmark_import(import_args)
        return json.loads(buffer.getvalue())
    return None


def command_source_refresh(args: argparse.Namespace) -> int:
    root = Path(args.root)
    ensure_dirs(root)
    profile_result = None
    if args.use_openclaw_profile:
        profile_result = load_openclaw_profile_env(args.use_openclaw_profile, override=args.profile_override)

    if args.all:
        adapters = [SOURCE_ADAPTERS[source_id] for source_id in sorted(SOURCE_ADAPTERS)]
    elif args.source:
        adapters = [resolve_source_adapter(source) for source in args.source]
    else:
        raise ValueError("source-refresh requires --all or at least one --source")

    results = []
    for adapter in adapters:
        captured_at = args.captured_at or now()
        output_path = resolve_source_output_path(root, adapter, captured_at, args.output_dir)
        status = source_status_item(adapter)
        headers = source_fetch_headers(adapter)
        item: dict[str, Any] = {
            "source": adapter.id,
            "status": status["status"],
            "captured_at": captured_at,
            "output": str(output_path),
            "required_env": status["required_env"],
            "ready_required_env_names": status["ready_required_env_names"],
            "missing_required_env_names": status["missing_required_env_names"],
            "ready_optional_env_names": status["ready_optional_env_names"],
            "request_header_names": safe_header_names(headers),
            "next_commands": source_next_commands(adapter, output_path, captured_at),
        }
        if adapter.id == _AA_SOURCE and not args.force:
            day = _aa_instant(captured_at).date().isoformat()
            existing = _daily_snapshot(output_path.parent, adapter, day)
            if existing:
                original = load_json(existing)
                stamp = original.get("captured_at") or source_snapshot_captured_at_from_name(adapter, existing)
                item.update({
                    "status": "skipped_existing_daily_snapshot", "written": False,
                    "captured_at": stamp, "output": str(existing), "next_commands": [],
                    "reason": "Complete daily snapshot available. Use --force to fetch again.",
                })
                # A crash between publishing the file and committing SQLite leaves
                # a usable snapshot. Reconcile it even without network credentials.
                if args.import_sources and not args.dry_run:
                    item["import"] = run_import_for_source(
                        adapter, db=args.db, output_path=existing, captured_at=stamp
                    )
                    if not item["import"]["already_imported"] and not item["import"]["superseded"]:
                        item["status"] = "recovered_existing_daily_snapshot"
                results.append(item)
                continue
        if status["status"] == "missing_key":
            item.update({"written": False})
            results.append(item)
            continue
        if args.dry_run:
            item.update({"status": "dry_run", "written": False})
            results.append(item)
            continue

        item.update(_fetch_to_path(adapter, headers, args.timeout, output_path, captured_at))
        output_path = Path(item["output"])
        if args.import_sources:
            imported = run_import_for_source(adapter, db=args.db, output_path=output_path, captured_at=captured_at)
            if imported is not None:
                item["import"] = imported
        results.append(item)

    output = {
        "secret_safe": True,
        "dry_run": bool(args.dry_run),
        "profile": profile_result,
        "sources": results,
        "fetched": [row["source"] for row in results if row["status"] == "fetched"],
        "recovered": [row["source"] for row in results if row["status"] == "recovered_existing_daily_snapshot"],
        "skipped": [row["source"] for row in results if str(row["status"]).startswith("skipped")],
        "missing_key": [row["source"] for row in results if row["status"] == "missing_key"],
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_source_refresh_schedule(args: argparse.Namespace) -> int:
    target_args: list[str] = []
    if args.source:
        for source in args.source:
            target_args.extend(["--source", source])
    else:
        target_args.append("--all")

    command = [
        "scripts/model-carte-refresh-scheduled",
        "--root",
        str(args.root),
        "--db",
        str(args.db),
        "--keep-per-source",
        str(args.keep_per_source),
    ]
    command.extend(target_args)
    command.append("--live" if args.live else "--dry-run")
    if args.apply_prune:
        command.append("--apply-prune")
    if args.force:
        command.append("--force")
    if not args.import_sources:
        command.append("--no-import")
    if args.use_openclaw_profile != "model-carte":
        command.extend(["--use-openclaw-profile", args.use_openclaw_profile])
    if args.profile_override:
        command.append("--profile-override")

    command_text = shlex.join(command)
    log_dir = Path(args.root) / "logs"
    log_path = log_dir / "source-refresh-scheduled.log"
    cron_example = (
        f"{args.cron} cd {shlex.quote(args.cwd)} && "
        f"mkdir -p {shlex.quote(str(log_dir))} && "
        f"{command_text} >> {shlex.quote(str(log_path))} 2>&1"
    )
    output = {
        "secret_safe": True,
        "install_changes": False,
        "scheduler": "external",
        "cadence": "daily",
        "timezone": args.timezone,
        "cron": {
            "expression": args.cron,
            "example": cron_example,
        },
        "command": command_text,
        "mode": "live" if args.live else "dry_run",
        "targets": args.source or ["all"],
        "lock": {
            "strategy": "flock",
            "path": str(Path(args.root) / "source-refresh.lock"),
            "lock_file": str(Path(args.root) / "source-refresh.flock"),
        },
        "artifacts": {
            "run_dir": str(Path(args.root) / "refresh-runs" / "<timestamp>"),
            "log": str(log_path),
            "summary": "summary.json",
            "stage_outputs": ["source-doctor.json", "source-refresh.json", "source-prune.json"],
        },
        "writes": {
            "scheduler_install": False,
            "source_snapshots": bool(args.live),
            "retention_deletes": bool(args.apply_prune),
        },
        "guards": {
            "dry_run_default": not args.live,
            "retention_delete_requires_apply_prune": True,
            "artificial_analysis_same_day_guard": not args.force,
        },
        "next_steps": [
            "Review the generated command.",
            "Run scripts/model-carte-refresh-scheduled --dry-run before enabling a live scheduler.",
            "Install the cron/systemd entry outside this package when ready.",
        ],
    }
    print(json.dumps(output, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def resolve_task_spec(root: Path, task: str | None) -> dict[str, Any]:
    if task:
        path = Path(task)
        if path.exists():
            return load_json(path)
        task_path = root / "task-specs" / f"{task}.json"
        if task_path.exists():
            return load_json(task_path)
        if task in DEFAULT_TASK_SPECS:
            return default_task_spec(task)
        raise ValueError(f"task spec not found: {task}")
    default_path = root / "task-specs" / f"{DEFAULT_TASK['id']}.json"
    if default_path.exists():
        return load_json(default_path)
    return default_task_spec(DEFAULT_TASK["id"])


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def command_eval_plan(args: argparse.Namespace) -> int:
    root = Path(args.root)
    ensure_dirs(root)
    task_spec = resolve_task_spec(root, args.task)
    task_id = task_spec["id"]
    template_cases = DEFAULT_IMAGE_EVAL_CASES if task_spec.get("task_type") == "image_editing" else DEFAULT_EVAL_CASES
    output_dir = Path(args.output_dir) if args.output_dir else root / "evals" / task_id
    output_dir.mkdir(parents=True, exist_ok=True)
    cases_path = output_dir / "cases.template.jsonl"
    plan_path = output_dir / "eval-plan.json"
    created_at = args.created_at or now()
    if (cases_path.exists() or plan_path.exists()) and not args.overwrite:
        status = "exists"
    else:
        write_jsonl(cases_path, template_cases)
        plan = {
            "schema_version": "model-carte.eval-plan.v1",
            "task_id": task_id,
            "task_name": task_spec.get("name"),
            "created_at": created_at,
            "advisory_only": True,
            "no_provider_calls": True,
            "cases_path": str(cases_path),
            "case_schema": {
                "required": ["id", "input", "expected"],
                "input": "object",
                "expected": "object",
            },
            "notes": "Synthetic template only. Replace with sanitized ignored local task cases before model execution.",
        }
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")
        status = "written"
    result = {
        "secret_safe": True,
        "status": status,
        "task_id": task_id,
        "plan": str(plan_path),
        "cases": str(cases_path),
        "synthetic_template_cases": len(template_cases),
        "no_provider_calls": True,
        "next_commands": [f"scripts/model-carte eval-validate --cases {shlex.quote(str(cases_path))} --pretty"],
    }
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def validate_eval_cases(path: Path) -> tuple[int, list[str]]:
    invalid: list[str] = []
    count = 0
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                invalid.append(f"line {line_no}: invalid JSON: {exc.msg}")
                continue
            count += 1
            if not isinstance(record, dict):
                invalid.append(f"line {line_no}: expected object")
                continue
            if not isinstance(record.get("id"), str) or not record["id"].strip():
                invalid.append(f"line {line_no}: id must be a non-empty string")
            if not isinstance(record.get("input"), dict):
                invalid.append(f"line {line_no}: input must be an object")
            if not isinstance(record.get("expected"), dict):
                invalid.append(f"line {line_no}: expected must be an object")
    return count, invalid


def command_eval_validate(args: argparse.Namespace) -> int:
    cases_path = Path(args.cases)
    count, invalid = validate_eval_cases(cases_path)
    if invalid:
        raise ValueError("; ".join(invalid[:5]))
    result = {
        "secret_safe": True,
        "status": "valid",
        "cases": str(cases_path),
        "case_count": count,
        "no_provider_calls": True,
    }
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


SENSITIVE_ENV_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "COOKIE", "CREDENTIAL")


def load_eval_cases(path: Path) -> list[dict[str, Any]]:
    count, invalid = validate_eval_cases(path)
    if invalid:
        raise ValueError("; ".join(invalid[:5]))
    if count == 0:
        raise ValueError(f"eval cases file is empty: {path}")
    cases = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped:
                cases.append(json.loads(stripped))
    return cases


def filtered_command_env() -> tuple[dict[str, str], list[str]]:
    env: dict[str, str] = {}
    removed: list[str] = []
    for key, value in os.environ.items():
        upper = key.upper()
        if any(marker in upper for marker in SENSITIVE_ENV_MARKERS):
            removed.append(key)
            continue
        env[key] = value
    return env, sorted(removed)


def command_eval_run(args: argparse.Namespace) -> int:
    cases_path = Path(args.cases)
    cases = load_eval_cases(cases_path)
    command = shlex.split(args.command)
    if not command:
        raise ValueError("eval-run requires a non-empty --command")
    run_id = args.run_id or f"{cases_path.stem}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    output_dir = Path(args.output_dir) if args.output_dir else cases_path.parent / "runs" / run_id
    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / "results.jsonl"
    summary_path = output_dir / "summary.json"
    env, removed_env_names = (os.environ.copy(), []) if args.inherit_env else filtered_command_env()

    rows: list[dict[str, Any]] = []
    for index, case in enumerate(cases, 1):
        started_at = now()
        start = time.monotonic()
        case_id = str(case.get("id") or f"case-{index}")
        try:
            completed = subprocess.run(
                command,
                input=json.dumps(case, ensure_ascii=True) + "\n",
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=args.cwd,
                env=env,
                timeout=args.timeout,
                check=False,
            )
            elapsed_ms = int((time.monotonic() - start) * 1000)
            row: dict[str, Any] = {
                "case_id": case_id,
                "index": index,
                "status": "passed" if completed.returncode == 0 else "failed",
                "exit_code": completed.returncode,
                "started_at": started_at,
                "elapsed_ms": elapsed_ms,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
            if args.parse_json and completed.stdout.strip():
                try:
                    row["stdout_json"] = json.loads(completed.stdout)
                except json.JSONDecodeError:
                    row["stdout_json_error"] = "stdout was not valid JSON"
        except subprocess.TimeoutExpired as exc:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            stdout = exc.stdout if isinstance(exc.stdout, str) else ""
            stderr = exc.stderr if isinstance(exc.stderr, str) else ""
            row = {
                "case_id": case_id,
                "index": index,
                "status": "timeout",
                "exit_code": None,
                "started_at": started_at,
                "elapsed_ms": elapsed_ms,
                "stdout": stdout,
                "stderr": stderr,
            }
        rows.append(row)

    write_jsonl(results_path, rows)
    summary = {
        "secret_safe": True,
        "status": "completed",
        "run_id": run_id,
        "cases": str(cases_path),
        "results": str(results_path),
        "summary": str(summary_path),
        "case_count": len(rows),
        "passed": sum(1 for row in rows if row["status"] == "passed"),
        "failed": sum(1 for row in rows if row["status"] == "failed"),
        "timed_out": sum(1 for row in rows if row["status"] == "timeout"),
        "command": command,
        "timeout_seconds": args.timeout,
        "stdin": "one eval case JSON object per command invocation",
        "runner_provider_calls": False,
        "environment": {
            "mode": "inherited" if args.inherit_env else "filtered_sensitive_names",
            "removed_env_names": removed_env_names,
        },
        "artifact_note": "Per-case stdout/stderr stay in local ignored eval artifacts; do not commit raw eval outputs.",
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_pricing_import(args: argparse.Namespace) -> int:
    source_type = args.source_type
    if source_type not in PRICING_SOURCE_TYPES:
        raise ValueError(f"unsupported source type: {source_type}")
    source_path = Path(args.file)
    payload = load_json_value(source_path)
    captured_at = args.captured_at or now()
    price_as_of = dt.datetime.now(dt.timezone.utc)
    source_name = args.name or source_path.stem or source_type
    with connect(Path(args.db)) as conn:
        alias_map = build_model_alias_map(conn)
        rows = pricing_rows_from_payload(source_type, payload)
        normalized = [
            normalize_pricing_row(
                source_type,
                row,
                alias_map=alias_map,
                captured_at=captured_at,
                source_url=args.source_url,
                default_currency=args.currency,
                default_unit=args.unit,
            )
            for row in rows
        ]

        imported: list[dict[str, Any]] = []
        unmatched: list[str] = []
        skipped: list[str] = []
        source_id: int | None = None
        if not args.dry_run:
            cur = conn.execute(
                """
                INSERT INTO pricing_sources (source_type, name, source_url, captured_at, raw_path, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (source_type, source_name, args.source_url, captured_at, str(source_path), args.notes, now()),
            )
            source_id = int(cur.lastrowid)

        for item in normalized:
            source_model_id = str(item.get("source_model_id") or "")
            if not item.get("model_id"):
                unmatched.append(source_model_id or "<missing-model-id>")
                continue
            if item.get("input_price_per_million") is None and item.get("output_price_per_million") is None:
                skipped.append(source_model_id or str(item["model_id"]))
                continue
            if not args.dry_run:
                conn.execute(
                    """
                    INSERT INTO pricing_snapshots (
                        model_id, source_id, source_model_id, route, provider, captured_at,
                        source_url, currency, unit, input_price_per_million,
                        output_price_per_million, promo, promo_end,
                        regular_input_price_per_million, regular_output_price_per_million,
                        status, notes, raw_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["model_id"],
                        source_id,
                        item["source_model_id"],
                        item.get("route"),
                        item.get("provider"),
                        item["captured_at"],
                        item["source_url"],
                        item["currency"],
                        item["unit"],
                        item.get("input_price_per_million"),
                        item.get("output_price_per_million"),
                        1 if item.get("promo") else 0,
                        item.get("promo_end"),
                        item.get("regular_input_price_per_million"),
                        item.get("regular_output_price_per_million"),
                        item.get("status") or "matched",
                        item.get("notes"),
                        item.get("raw_json") or "{}",
                        now(),
                    ),
                )
            imported.append(
                {
                    "model_id": item["model_id"],
                    "source_model_id": item["source_model_id"],
                    **pricing_validity(item, price_as_of),
                    "source_url": item["source_url"],
                    "currency": item["currency"],
                    "regular_input_price_per_million": item.get("regular_input_price_per_million"),
                    "regular_output_price_per_million": item.get("regular_output_price_per_million"),
                    "input_price_per_million": item.get("input_price_per_million"),
                    "output_price_per_million": item.get("output_price_per_million"),
                    "unit": item.get("unit"),
                    "image_pricing": item.get("image_pricing") or {},
                    "promo": bool(item.get("promo")),
                    "promo_end": item.get("promo_end"),
                }
            )
        if not args.dry_run:
            conn.commit()

    result = {
        "source_type": source_type,
        "source_url": args.source_url,
        "captured_at": captured_at,
        "dry_run": bool(args.dry_run),
        "rows_seen": len(rows),
        "imported": len(imported),
        "unmatched": sorted(set(unmatched)),
        "skipped_without_price": sorted(set(skipped)),
        "snapshots": imported,
    }
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_benchmark_import(args: argparse.Namespace) -> int:
    source_type = args.source_type
    if source_type in curated.FAMILIES:
        payload = load_json_value(Path(args.file))
        captured = args.captured_at if args.captured_at is not None else now()
        with connect(Path(args.db)) as conn:
            aliases = ((row["id"], model_match_keys(row)) for row in fetch_models(conn))
            result = curated.import_scores(conn, args, payload, captured, aliases)
        print(json.dumps(result, indent=2 if args.pretty else None, sort_keys=True))
        return 0
    if source_type not in BENCHMARK_SOURCE_TYPES:
        raise ValueError(f"unsupported benchmark source type: {source_type}")
    if source_type == "cursorbench":
        validate_cursorbench_source_url(args.source_url)
    source_path = Path(args.file)
    payload = load_json_value(source_path)
    captured_at = args.captured_at or now()
    already_imported = False
    superseded = False
    if source_type == _AA_SOURCE:
        stamp = payload.get("captured_at") if isinstance(payload, dict) else None
        if args.captured_at is not None or stamp is not None:
            captured_at = args.captured_at if args.captured_at is not None else stamp
        instant = _aa_instant(captured_at)
        if stamp is not None and _aa_instant(stamp) != instant:
            raise ValueError("AA snapshot capture timestamp mismatch")
        if instant.date() >= dt.date(2026, 12, 10) and (not isinstance(payload, dict) or "pagination" not in payload):
            raise ValueError("AA v2 snapshots require pagination")
    if source_type == "cursorbench":
        captured_at = cursorbench_capture_timestamp(args.captured_at if args.captured_at is not None else captured_at)
        if isinstance(payload, dict) and isinstance(payload.get("source_date"), str):
            if payload["source_date"] > min(captured_at[:10], now()[:10]):
                raise ValueError("CursorBench source date cannot be in the future or after capture")
    with connect(Path(args.db)) as conn:
        alias_map = build_model_alias_map(conn, unique=source_type in (_AA_SOURCE, 'cursorbench'))
        rows = benchmark_rows_from_payload(source_type, payload)
        normalized = [
            normalize_benchmark_row(
                source_type,
                row,
                alias_map=alias_map,
                captured_at=captured_at,
                source_url=args.source_url,
            )
            for row in rows
        ]
        if source_type == "cursorbench":
            seen: dict[tuple[str, str, str], float] = {}
            for item in normalized:
                if not item["model_id"]:
                    continue
                for metric, score in item["metrics"].items():
                    key = (item["model_id"], item["benchmark"], metric)
                    if key in seen:
                        kind = "conflicting" if seen[key] != score else "duplicate"
                        raise ValueError(f"CursorBench snapshot has {kind} scores for {key[0]} ({key[1]}, {metric})")
                    seen[key] = score

        imported: list[dict[str, Any]] = []
        unmatched: list[str] = []
        skipped: list[str] = []
        aa_targets = Counter(item["model_id"] for item in normalized) if source_type == _AA_SOURCE else {}
        if source_type == _AA_SOURCE:
            for item in normalized:
                notes = json.loads(item["notes"])
                notes["intelligence_index_version"] = payload.get("intelligence_index_version")
                item["notes"] = json_dumps(notes)
            if not args.dry_run:
                # The receipt and all matched rows commit or roll back together.
                identity = [rows, payload.get("intelligence_index_version"), [i["model_id"] for i in normalized]]
                digest = hashlib.sha256(json_dumps(identity).encode()).hexdigest()
                sequence = payload.get("snapshot_sequence", 0)
                conn.execute("BEGIN IMMEDIATE")
                latest = conn.execute(
                    "SELECT sequence, digest FROM aa_imports WHERE instant=? ORDER BY sequence DESC, rowid DESC LIMIT 1",
                    (instant.isoformat(),),
                ).fetchone()
                superseded = latest is not None and latest["sequence"] > sequence
                receipt = conn.execute(
                    "INSERT OR IGNORE INTO aa_imports (instant, sequence, digest) VALUES (?, ?, ?)",
                    (instant.isoformat(), sequence, digest),
                )
                already_imported = receipt.rowcount == 0 or (latest is not None and latest["digest"] == digest)
        for item in ([] if already_imported or superseded else normalized):
            source_model_id = str(item.get("source_model_id") or "")
            if not item.get("model_id") or aa_targets.get(item["model_id"], 0) > 1:
                unmatched.append(source_model_id or "<missing-model-id>")
                continue
            if source_type == _AA_SOURCE and not args.dry_run:
                # Newest first by time then ID. This boundary hides older AA scores
                # even on an empty observation, without deleting history.
                conn.execute(
                    "INSERT INTO benchmark_scores (model_id, benchmark, metric, score, extracted_at) "
                    "VALUES (?, ?, ?, NULL, ?)",
                    (item["model_id"], _AA_BENCHMARK, _AA_CAPTURE, captured_at),
                )
            metrics = item.get("metrics") or {}
            if not metrics:
                skipped.append(source_model_id or str(item["model_id"]))
                continue
            for metric, score in sorted(metrics.items()):
                if not args.dry_run:
                    conn.execute(
                        """
                        INSERT INTO benchmark_scores (model_id, benchmark, metric, score, rank, url, extracted_at, notes)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item["model_id"],
                            item["benchmark"],
                            metric,
                            score,
                            None,
                            item["url"],
                            item["extracted_at"],
                            item["notes"],
                        ),
                    )
                imported.append(
                    {
                        "model_id": item["model_id"],
                        "source_model_id": source_model_id,
                        "benchmark": item["benchmark"],
                        "metric": metric,
                        "score": score,
                        **item["metadata"],
                    }
                )
        if not args.dry_run:
            conn.commit()

    result = {
        "source_type": source_type,
        "source_url": args.source_url,
        "captured_at": captured_at,
        "dry_run": bool(args.dry_run),
        "rows_seen": len(rows),
        "imported_scores": len(imported),
        **({"already_imported": already_imported, "superseded": superseded} if source_type == _AA_SOURCE else {}),
        "matched_models": sorted({row["model_id"] for row in imported}),
        "unmatched": sorted(set(unmatched)),
        "skipped_without_scores": sorted(set(skipped)),
        "scores": imported,
    }
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def command_eval_import(args: argparse.Namespace) -> int:
    source_path = Path(args.file)
    rows, source_type, source_url, captured_at = evaluation.read(args)
    if collect_openclaw_policy_sensitive_paths([rows, source_type, source_url, args.notes]):
        raise ValueError("sensitive data is not allowed in eval aggregates")
    # Use the initialized registry directly. The shared connect() also performs
    # migrations and route pruning, which are outside an eval import.
    mode = "ro" if args.dry_run else "rw"
    uri = Path(args.db).resolve().as_uri() + "?mode=" + mode
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN" if args.dry_run else "BEGIN IMMEDIATE")
        if captured_at is None:
            captured_at = evaluation.fill_capture_times(conn, rows, source_type, source_url, now())
        alias_map = build_model_alias_map(conn, unique=True)
        registered = {row["id"] for row in conn.execute("SELECT id FROM models")}
        known_profiles = {row["id"] for row in conn.execute("SELECT id FROM tasks")} | set(DEFAULT_TASK_SPECS)
        imported: list[dict[str, Any]] = []
        unmatched: list[str] = []
        unknown_profiles: list[str] = []
        unchanged = 0
        indexes = {}
        result_sets: dict[tuple[str, str, str], int] = {}

        for item in rows:
            profile_id = item["profile_id"]
            eval_id = item["eval_id"]
            source_model_id = item["model_id"]
            model_id = eval_model_id(item, alias_map, registered)
            if profile_id not in known_profiles:
                unknown_profiles.append(profile_id)
                continue
            if not model_id:
                unmatched.append(source_model_id)
                continue
            item["model_id"] = model_id
            scope = (model_id, profile_id)
            if scope not in indexes:
                indexes[scope] = evaluation.replay_index(conn, *scope)
            metrics = evaluation.new_metrics(item, indexes[scope], source_type, source_url)
            unchanged += len(item["metrics"]) - len(metrics)
            if not metrics:
                continue
            result_set_key = (profile_id, eval_id, item["extracted_at"])
            result_set_id = result_sets.get(result_set_key)
            if result_set_id is None and not args.dry_run:
                cur = conn.execute(
                    """
                    INSERT INTO eval_result_sets (
                        profile_id, eval_id, source_type, source_url, captured_at,
                        raw_path, case_count, notes, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        profile_id,
                        eval_id,
                        source_type,
                        source_url,
                        item["extracted_at"],
                        str(source_path),
                        item["profile_case_count"],
                        args.notes or item.get("notes"),
                        now(),
                    ),
                )
                result_set_id = int(cur.lastrowid)
                result_sets[result_set_key] = result_set_id
            for metric, score in sorted(metrics.items()):
                if not args.dry_run:
                    conn.execute(
                        """
                        INSERT INTO eval_result_scores (
                            result_set_id, profile_id, model_id, metric, score, unit,
                            case_count, pass_count, extracted_at, notes
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            result_set_id,
                            profile_id,
                            item["model_id"],
                            metric,
                            score,
                            item.get("unit"),
                            item.get("case_count"),
                            item.get("pass_count"),
                            item["extracted_at"],
                            item.get("notes"),
                        ),
                    )
                imported.append(
                    {
                        "profile_id": profile_id,
                        "eval_id": eval_id,
                        "model_id": item["model_id"],
                        "source_model_id": source_model_id,
                        "metric": metric,
                        "score": score,
                    }
                )

    result = {
        "schema_version": evaluation.SCHEMA,
        "source_type": source_type,
        "source_url": source_url,
        "captured_at": captured_at,
        "dry_run": bool(args.dry_run),
        "advisory_only": True,
        "secret_safe": True,
        "no_provider_calls": True,
        "writes": {
            "eval_result_tables": bool(imported) and not args.dry_run,
            "openclaw_config": False,
            "litellm_config": False,
            "gateway_config": False,
            "provider_routes": False,
        },
        "rows_seen": len(rows),
        "imported_scores": len(imported),
        "unchanged_scores": unchanged,
        "matched_models": sorted({row["model_id"] for row in imported}),
        "profile_ids": sorted({row["profile_id"] for row in imported}),
        "unmatched": sorted(set(unmatched)),
        "unknown_profiles": sorted(set(unknown_profiles)),
        "skipped_without_metrics": [],
        "scores": imported,
    }
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True, sort_keys=True))
    return 0


def build_recommendation_result(
    conn: sqlite3.Connection,
    task_spec: dict[str, Any],
    *,
    limit: int,
    run_id: str,
) -> tuple[dict[str, Any], list[tuple[float, sqlite3.Row, dict[str, Any]]]]:
    scored = []
    ineligible = []
    price_as_of = dt.datetime.now(dt.timezone.utc)
    for row in fetch_models(conn):
        pricing = latest_pricing_snapshot(conn, row["id"], as_of=price_as_of)
        benchmark_scores = curated.for_task(latest_benchmark_scores(conn, row["id"]), task_spec)
        local_eval_scores = latest_eval_scores(conn, row["id"], task_spec["id"])
        score, rationale = score_model(
            row,
            task_spec,
            pricing=pricing,
            benchmark_scores=benchmark_scores,
            local_eval_scores=local_eval_scores,
            price_as_of=price_as_of,
        )
        rationale["pricing_snapshot"] = pricing
        rationale["pricing_warnings"] = pricing_warning_lines(row["canonical_name"], pricing)
        if rationale["score_components"].get("cost_source") == "expired_promo_seed":
            rationale["pricing_warnings"].append(
                f"- `{row['canonical_name']}` gets no cost credit for its expired promotional seed. Refresh pricing and rerun."
            )
        rationale["benchmark_scores"] = benchmark_scores
        rationale["benchmark_summary"] = benchmark_summary(benchmark_scores)
        rationale["local_eval_scores"] = local_eval_scores
        rationale["local_eval_summary"] = eval_summary(local_eval_scores)
        if rationale.get("eligible"):
            scored.append((score, row, rationale))
        else:
            ineligible.append((score, row, rationale))
    scored.sort(key=lambda item: item[0], reverse=True)
    ineligible.sort(key=lambda item: (item[2].get("required_missing") or [], item[1]["canonical_name"]))

    ineligible_models = [
        {
            "model_id": row["id"],
            "model": row["canonical_name"],
            "provider": row["provider"],
            "role": row["role"],
            "required_missing": rationale["required_missing"],
            "required_capability_status": rationale["required_capability_status"],
            "profile_issues": rationale["profile_issues"],
            "ineligible_reason": rationale["ineligible_reason"],
            "diagnostic_score": score,
        }
        for score, row, rationale in ineligible
    ]
    eligibility = {
        "hard_gate": "required_capabilities",
        "eligible": len(scored),
        "ineligible": len(ineligible),
        "ineligible_model_ids": [row["model_id"] for row in ineligible_models],
        "ineligible_models": ineligible_models,
    }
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
            "pricing_snapshot": rationale.get("pricing_snapshot"),
            "pricing_warnings": rationale.get("pricing_warnings", []),
            "benchmark_scores": rationale.get("benchmark_scores", []),
            "benchmark_summary": rationale.get("benchmark_summary", "missing"),
            "local_eval_scores": rationale.get("local_eval_scores", []),
            "local_eval_summary": rationale.get("local_eval_summary", "local eval missing"),
            "rationale": {
                "quality_prior": rationale["quality_prior"],
                "cost_prior": rationale["cost_prior"],
                "speed_prior": rationale["speed_prior"],
                "effective_quality_score": rationale["effective_quality_score"],
                "effective_cost_score": rationale["effective_cost_score"],
                "effective_speed_score": rationale["effective_speed_score"],
                "evidence_adjusted_scores": rationale["evidence_adjusted_scores"],
                "score_components": rationale["score_components"],
                "eligible": rationale["eligible"],
                "ineligible_reason": rationale["ineligible_reason"],
                "required_missing": rationale["required_missing"],
                "required_capability_status": rationale["required_capability_status"],
                "preferred_hits": rationale["preferred_hits"],
                "profile_issues": rationale["profile_issues"],
                "route_readiness": rationale["route_diagnostics"]["readiness"],
                "notes": rationale["notes"],
            },
        }
        for index, (score, row, rationale) in enumerate(scored[:limit], 1)
    ]
    result = {
        "run_id": run_id,
        "task_id": task_spec["id"],
        "task_profile": task_profile_summary(task_spec),
        "advisory_only": True,
        "score_policy": task_spec.get("score_policy"),
        "eligibility": eligibility,
        "recommendations": recommendations,
        "route_groups": {
            "best_fit": [row["model_id"] for row in recommendations],
            "runnable_now": [row["model_id"] for row in recommendations if row["route_readiness"] == "runnable_now"],
            "needs_key": [row["model_id"] for row in recommendations if row["route_readiness"] == "needs_key"],
            "needs_route": [row["model_id"] for row in recommendations if row["route_readiness"] == "needs_route"],
            "needs_route_discovery": [row["model_id"] for row in recommendations if row["route_readiness"] == "needs_route_discovery"],
        },
        "pricing": {
            "as_of": price_as_of.isoformat(),
            "snapshots_present": [row["model_id"] for row in recommendations if row.get("pricing_snapshot")],
            "snapshots_missing": [row["model_id"] for row in recommendations if not row.get("pricing_snapshot")],
            "snapshots_unusable": [row["model_id"] for row in recommendations
                                   if (row.get("pricing_snapshot") or {}).get("price_basis") == "unavailable"],
            "used_as_fit_score_input": any(row["rationale"]["score_components"].get("pricing_used_in_score") for row in recommendations),
        },
        "benchmarks": {
            "scores_present": [row["model_id"] for row in recommendations if row.get("benchmark_scores")],
            "scores_missing": [row["model_id"] for row in recommendations if not row.get("benchmark_scores")],
            "used_as_fit_score_input": any(row["rationale"]["score_components"].get("benchmarks_used_in_score") for row in recommendations),
        },
        "local_evals": {
            "scores_present": [row["model_id"] for row in recommendations if row.get("local_eval_scores")],
            "scores_missing": [row["model_id"] for row in recommendations if not row.get("local_eval_scores")],
            "used_as_fit_score_input": any(row["rationale"]["score_components"].get("local_eval_used_in_score") for row in recommendations),
        },
        "caveat": "This is an advisory picker. Runtime defaults still require review and explicit approval even when local eval evidence is present.",
    }
    return result, scored


def command_recommend(args: argparse.Namespace) -> int:
    task_spec = apply_score_controls(resolve_task_spec(Path(args.root), args.task), args)
    run_id = args.run_id or f"{task_spec['id']}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    if Path(run_id).name != run_id or run_id in ("", ".", ".."):
        raise ValueError("run ID must be a single directory name")
    with connect(Path(args.db)) as conn:
        # Read all candidates at a single evidence revision. A recorded run
        # holds the write transaction until its ranking and context commit.
        conn.execute("BEGIN IMMEDIATE" if args.record else "BEGIN")
        if args.record:
            upsert_task(conn, task_spec)
        result, scored = build_recommendation_result(conn, task_spec, limit=args.limit, run_id=run_id)
        if args.record:
            artifacts_dir = str(Path(args.root) / "runs" / run_id)
            conn.execute(
                "INSERT INTO runs (id, task_id, created_at, status, notes, artifacts_dir) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, task_spec["id"], now(), "advisory", args.notes, artifacts_dir),
            )
            for index, (score, row, rationale) in enumerate(scored[: args.limit], 1):
                conn.execute(
                    """
                    INSERT INTO recommendations (run_id, model_id, rank, score, role, rationale_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (run_id, row["id"], index, score, row["role"], json_dumps(rationale), now()),
                )
            run_summary = {
                "run_id": run_id,
                "task_id": task_spec["id"],
                "generated_at": now(),
                "price_as_of": result["pricing"]["as_of"],
                "eligibility": result["eligibility"],
            }
            conn.execute(
                "INSERT INTO run_context (run_id, task_json, summary_json) VALUES (?, ?, ?)",
                (run_id, json_dumps(task_spec), json_dumps(run_summary)),
            )
            conn.commit()
            # The portable file is derived. A crash here cannot hide a committed
            # run or change the metadata the report reader uses.
            try:
                publish_json(Path(artifacts_dir) / "run-summary.json", run_summary)
            except OSError:
                result["artifact_warning"] = "Run committed, summary export unavailable. Use report with this run ID."
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True))
    return 0


def compact_policy_recommendation(row: dict[str, Any]) -> dict[str, Any]:
    rationale = row.get("rationale") or {}
    pricing = row.get("pricing_snapshot") if isinstance(row.get("pricing_snapshot"), dict) else None
    pricing_summary = None
    if pricing:
        pricing_summary = {
            "source": pricing.get("source_type") or pricing.get("source_name"),
            **{key: pricing[key] for key in (
                "price_checked_at", "price_as_of", "price_validity", "price_basis", "rerun_trigger",
                "currency", "unit", "promo_end", "promo_status",
                "regular_input_price_per_million", "regular_output_price_per_million",
            ) if key in pricing},
            "captured_at": pricing.get("captured_at"),
            "input_price_per_million": pricing.get("input_price_per_million"),
            "output_price_per_million": pricing.get("output_price_per_million"),
            "promo": bool(pricing.get("promo")),
        }
        image_pricing = pricing.get("image_pricing") if isinstance(pricing.get("image_pricing"), dict) else {}
        if image_pricing:
            pricing_summary["image_pricing"] = image_pricing
    return {
        "rank": row["rank"],
        "model_id": row["model_id"],
        "model": row["model"],
        "provider": row["provider"],
        "role": row["role"],
        "score": row["score"],
        "route_readiness": row["route_readiness"],
        "best_route": row.get("best_route"),
        "routes": row.get("routes", []),
        "credential": row.get("credential"),
        "required_capability_status": rationale.get("required_capability_status", {}),
        "preferred_hits": rationale.get("preferred_hits", []),
        "profile_issues": rationale.get("profile_issues", []),
        "pricing": pricing_summary,
        "pricing_warnings": row.get("pricing_warnings", []),
        "benchmark_summary": row.get("benchmark_summary", "benchmark missing"),
        "benchmark_metrics": [
            {
                "benchmark": score.get("benchmark"),
                "metric": score.get("metric"),
                "score": score.get("score"),
                "rank": score.get("rank"),
                "extracted_at": score.get("extracted_at"),
                **{key: score[key] for key in ("selector_id", "benchmark_family", "benchmark_version", "source_date",
                                               "health", "stale", "audit_warning", "advisory_only") if key in score},
            }
            for score in row.get("benchmark_scores", [])
        ],
        "local_eval_summary": row.get("local_eval_summary", "local eval missing"),
        "local_eval_metrics": [
            {
                "profile_id": score.get("profile_id"),
                "eval_id": score.get("eval_id"),
                "metric": score.get("metric"),
                "score": score.get("score"),
                "source_type": evaluation.public_label(score.get("source_type")),
                "unit": score.get("unit"),
                "case_count": score.get("case_count"),
                "pass_count": score.get("pass_count"),
                "extracted_at": score.get("extracted_at"),
            }
            for score in row.get("local_eval_scores", [])
        ],
        "notes": rationale.get("notes", ""),
    }


def hard_gate_exclusion_summary(ineligible_models: list[dict[str, Any]]) -> dict[str, Any]:
    missing_counts: dict[str, int] = {}
    for item in ineligible_models:
        for capability in item.get("required_missing") or []:
            missing_counts[capability] = missing_counts.get(capability, 0) + 1
    return {
        "count": len(ineligible_models),
        "model_ids": [item.get("model_id") for item in ineligible_models],
        "missing_capability_counts": dict(sorted(missing_counts.items())),
        "examples": [
            {
                "model_id": item.get("model_id"),
                "model": item.get("model"),
                "provider": item.get("provider"),
                "role": item.get("role"),
                "required_missing": item.get("required_missing") or [],
            }
            for item in ineligible_models[:8]
        ],
    }


def openclaw_policy_profile(result: dict[str, Any]) -> dict[str, Any]:
    recommendations = result["recommendations"]
    profile_id = result["task_id"]
    route_groups = result["route_groups"]
    hard_gate_exclusions = result["eligibility"]["ineligible_models"]
    return {
        "profile_id": profile_id,
        "task_profile": result["task_profile"],
        "advisory_only": True,
        "selection": {
            "primary_model_id": recommendations[0]["model_id"] if recommendations else None,
            "first_test_order": [row["model_id"] for row in recommendations],
            "runnable_now": route_groups["runnable_now"],
            "needs_key": route_groups["needs_key"],
            "needs_route": route_groups["needs_route"],
            "needs_route_discovery": route_groups["needs_route_discovery"],
            "requires_local_eval_before_runtime_default": True,
        },
        "route_groups": route_groups,
        "recommendations": [compact_policy_recommendation(row) for row in recommendations],
        "hard_gate_exclusions": hard_gate_exclusion_summary(hard_gate_exclusions),
        "local_eval_evidence": {
            "scores_present_model_ids": result["local_evals"]["scores_present"],
            "scores_missing_model_ids": result["local_evals"]["scores_missing"],
            "used_as_fit_score_input": result["local_evals"]["used_as_fit_score_input"],
            "summaries": {
                row["model_id"]: row.get("local_eval_summary", "local eval missing")
                for row in recommendations
                if row.get("local_eval_scores")
            },
        },
        "evidence_gaps": {
            "missing_pricing_snapshot_model_ids": result["pricing"]["snapshots_missing"],
            "unusable_pricing_snapshot_model_ids": result["pricing"]["snapshots_unusable"],
            "missing_benchmark_score_model_ids": result["benchmarks"]["scores_missing"],
            "missing_local_eval_result_model_ids": result["local_evals"]["scores_missing"],
            "hard_gate_excluded_model_ids": result["eligibility"]["ineligible_model_ids"],
        },
        "score_policy": result["score_policy"],
        "caveat": result["caveat"],
    }


def command_openclaw_policy(args: argparse.Namespace) -> int:
    profile_ids = args.profile or OPENCLAW_POLICY_PROFILE_IDS
    generated_at = args.generated_at or now()
    profiles = []
    with connect(Path(args.db)) as conn:
        conn.execute("BEGIN")
        for profile_id in profile_ids:
            task_spec = apply_score_controls(resolve_task_spec(Path(args.root), profile_id), args)
            run_id = f"openclaw-policy-{task_spec['id']}-{generated_at.replace(':', '').replace('+', 'Z')}"
            result, _ = build_recommendation_result(conn, task_spec, limit=args.limit, run_id=run_id)
            profiles.append(openclaw_policy_profile(result))

    policy = {
        "schema_version": "model-carte.openclaw-advisory-policy.v1",
        "generated_at": generated_at,
        "source": "model-carte",
        "advisory_only": True,
        "secret_safe": True,
        "no_provider_calls": True,
        "profile_ids": [profile["profile_id"] for profile in profiles],
        "limit_per_profile": args.limit,
        "guardrails": [
            "advisory_only",
            "no_openclaw_config_writes",
            "no_litellm_or_gateway_writes",
            "no_provider_calls",
            "requires_local_eval_before_runtime_default",
            "secret_values_omitted",
        ],
        "writes": {
            "policy_output": bool(args.output),
            "registry_runs": False,
            "openclaw_config": False,
            "litellm_config": False,
            "gateway_config": False,
            "provider_routes": False,
            "scheduler": False,
        },
        "profiles": profiles,
        "task_policy": {
            profile["profile_id"]: {
                "primary_model_id": profile["selection"]["primary_model_id"],
                "first_test_order": profile["selection"]["first_test_order"],
                "runnable_now": profile["selection"]["runnable_now"],
                "local_eval_scores_present": profile["local_eval_evidence"]["scores_present_model_ids"],
                "requires_local_eval_before_runtime_default": True,
            }
            for profile in profiles
        },
        "next_steps": [
            "Review this advisory bundle before importing it into any OpenClaw-side planning surface.",
            "Run local task evals for selected candidates before changing runtime defaults.",
            "Keep live route, provider, and LiteLLM changes in a separate explicit approval-gated task.",
        ],
    }
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(policy, indent=2 if args.pretty else None, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")
        summary = {
            "schema_version": policy["schema_version"],
            "output": str(output),
            "profile_ids": policy["profile_ids"],
            "advisory_only": True,
            "secret_safe": True,
            "no_provider_calls": True,
        }
        print(json.dumps(summary, indent=2 if args.pretty else None, ensure_ascii=True, sort_keys=True))
        return 0
    print(json.dumps(policy, indent=2 if args.pretty else None, ensure_ascii=True, sort_keys=True))
    return 0


def openclaw_lint_record(
    checks: list[dict[str, Any]],
    blockers: list[dict[str, str]],
    warnings: list[dict[str, str]],
    check_id: str,
    status: str,
    message: str,
) -> None:
    item = {"id": check_id, "status": status, "message": message}
    checks.append(item)
    if status == "blocked":
        blockers.append({"id": check_id, "message": message})
    elif status == "warning":
        warnings.append({"id": check_id, "message": message})


def openclaw_lint_path(path: str, key: str | int) -> str:
    if isinstance(key, int):
        return f"{path}[{key}]"
    if path == "$":
        return f"$.{key}"
    return f"{path}.{key}"


def collect_openclaw_policy_sensitive_paths(value: Any, path: str = "$") -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).lower().replace("-", "_")
            nested_path = openclaw_lint_path(path, str(key))
            if normalized in OPENCLAW_POLICY_FORBIDDEN_FIELD_KEYS:
                findings.append({"path": nested_path, "reason": f"forbidden field name `{key}`"})
            findings.extend(collect_openclaw_policy_sensitive_paths(nested, nested_path))
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            findings.extend(collect_openclaw_policy_sensitive_paths(nested, openclaw_lint_path(path, index)))
    elif isinstance(value, str):
        for pattern, reason in OPENCLAW_POLICY_FORBIDDEN_VALUE_PATTERNS:
            if pattern.search(value):
                findings.append({"path": path, "reason": reason})
                break
    return findings


def valid_policy_eval_metric(metric: Any, profile_id: str) -> bool:
    if not isinstance(metric, dict) or metric.get("profile_id") != profile_id:
        return False
    if not all(isinstance(metric.get(key), str) and metric[key].strip() for key in ("eval_id", "metric")):
        return False
    if "score" not in metric:
        return False
    try:
        evaluation.validate_metric(metric)
        if "source_type" in metric:
            evaluation.source_label(metric["source_type"])
        if "extracted_at" in metric:
            evaluation.timestamp(metric["extracted_at"])
    except ValueError:
        return False
    return True


def valid_policy_selectors(selectors: Any) -> bool:
    return isinstance(selectors, list) and all(
        isinstance(selector, dict)
        and isinstance(selector.get("benchmark"), str) and selector["benchmark"].strip()
        and isinstance(selector.get("metrics"), list)
        and all(isinstance(metric, str) and metric.strip() for metric in selector["metrics"])
        for selector in selectors
    )


def policy_quality_enabled(profile: dict[str, Any]) -> bool:
    policy = profile.get("score_policy")
    if not isinstance(policy, dict):
        return False
    task = profile.get("task_profile")
    weights = policy.get("normalized_weights", task.get("weights") if isinstance(task, dict) else None)
    if "normalized_weights" not in policy and not weights:
        return True  # Minimal v1 bundles omitted the default weights.
    if not isinstance(weights, dict):
        return False
    quality = weights.get("quality")
    if type(quality) not in (int, float) or not quality > 0:
        return False
    return quality <= 1 if "normalized_weights" in policy else quality < math.inf


def lint_openclaw_policy_bundle(policy: Any, *, require_local_eval: bool = False) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    facts: dict[str, Any] = {
        "profile_count": 0,
        "recommendation_count": 0,
        "profiles_with_local_eval": [],
        "profiles_missing_local_eval": [],
    }

    def ok(check_id: str, message: str) -> None:
        openclaw_lint_record(checks, blockers, warnings, check_id, "ok", message)

    def warn(check_id: str, message: str) -> None:
        openclaw_lint_record(checks, blockers, warnings, check_id, "warning", message)

    def block(check_id: str, message: str) -> None:
        openclaw_lint_record(checks, blockers, warnings, check_id, "blocked", message)

    if not isinstance(policy, dict):
        block("top_level_object", "policy bundle must be a JSON object")
        return {
            "schema_version": OPENCLAW_POLICY_LINT_SCHEMA_VERSION,
            "status": "blocked",
            "facts": facts,
            "checks": checks,
            "warnings": warnings,
            "blockers": blockers,
        }
    ok("top_level_object", "policy bundle is a JSON object")

    schema_version = policy.get("schema_version")
    if schema_version == OPENCLAW_POLICY_SCHEMA_VERSION:
        ok("schema_version", f"schema_version is {OPENCLAW_POLICY_SCHEMA_VERSION}")
    else:
        block("schema_version", f"schema_version must be {OPENCLAW_POLICY_SCHEMA_VERSION}")

    for key in ("advisory_only", "secret_safe", "no_provider_calls"):
        if policy.get(key) is True:
            ok(key, f"{key} is true")
        else:
            block(key, f"{key} must be true")

    guardrails = policy.get("guardrails")
    if isinstance(guardrails, list) and all(isinstance(item, str) for item in guardrails):
        missing_guardrails = [item for item in OPENCLAW_POLICY_REQUIRED_GUARDRAILS if item not in guardrails]
        if missing_guardrails:
            block("guardrails", "missing guardrails: " + ", ".join(missing_guardrails))
        else:
            ok("guardrails", "required guardrails are present")
    else:
        block("guardrails", "guardrails must be a list of strings")

    writes = policy.get("writes")
    live_writes_present: list[str] = []
    missing_write_flags: list[str] = []
    if isinstance(writes, dict):
        for flag in OPENCLAW_POLICY_LIVE_WRITE_FLAGS:
            if flag not in writes:
                missing_write_flags.append(flag)
            elif writes.get(flag) is not False:
                live_writes_present.append(flag)
        if missing_write_flags:
            block("writes_present", "missing write flags: " + ", ".join(missing_write_flags))
        else:
            ok("writes_present", "live write flags are explicit")
        if live_writes_present:
            block("writes_live_flags", "live write flags must be false: " + ", ".join(live_writes_present))
        else:
            ok("writes_live_flags", "no live route/config/scheduler writes are enabled")
    else:
        block("writes", "writes must be an object")

    profile_ids = policy.get("profile_ids")
    profiles = policy.get("profiles")
    task_policy = policy.get("task_policy")
    if not isinstance(profile_ids, list) or not profile_ids or not all(isinstance(item, str) and item.strip() for item in profile_ids):
        block("profile_ids", "profile_ids must be a non-empty list of non-empty strings")
        profile_ids = []
    elif len(profile_ids) != len(set(profile_ids)):
        block("profile_ids_unique", "profile_ids must not contain duplicates")
    else:
        ok("profile_ids", "profile_ids are listed")

    if not isinstance(profiles, list):
        block("profiles", "profiles must be a list")
        profiles = []
    if not isinstance(task_policy, dict):
        block("task_policy", "task_policy must be an object")
        task_policy = {}

    facts["profile_count"] = len(profiles)
    profile_ids_from_profiles: list[str] = []
    recommendation_count = 0
    for index, profile in enumerate(profiles):
        profile_path = f"$.profiles[{index}]"
        if not isinstance(profile, dict):
            block("profile_object", f"{profile_path} must be an object")
            continue
        profile_id = profile.get("profile_id")
        if not isinstance(profile_id, str) or not profile_id:
            block("profile_id", f"{profile_path}.profile_id must be a non-empty string")
            continue
        profile_ids_from_profiles.append(profile_id)
        if profile.get("advisory_only") is not True:
            block("profile_advisory_only", f"{profile_id} advisory_only must be true")

        selection = profile.get("selection")
        if not isinstance(selection, dict):
            block("profile_selection", f"{profile_id} selection must be an object")
        elif selection.get("requires_local_eval_before_runtime_default") is not True:
            block(
                "profile_runtime_default_gate",
                f"{profile_id} must require local eval before runtime default changes",
            )

        recommendations = profile.get("recommendations")
        if not isinstance(recommendations, list):
            block("profile_recommendations", f"{profile_id} recommendations must be a list")
            recommendations = []
        elif not recommendations:
            warn("profile_recommendations_empty", f"{profile_id} has no recommendations")
        recommendation_count += len(recommendations)
        # Reconstruct the exported summaries from the ranked rows. A claimed
        # score in a summary alone cannot satisfy --require-local-eval.
        ranked_ids: list[str] = []
        groups = {key: [] for key in ("runnable_now", "needs_key", "needs_route", "needs_route_discovery")}
        previous_score = 100.0
        missing_eval_ids: list[str] = []
        # A local task may reuse a built-in ID with different or empty selectors.
        # Only older bundles that omit selectors inherit the registered defaults.
        spec = profile.get("task_profile", {})
        if isinstance(spec, dict) and "benchmark_selectors" not in spec:
            spec = DEFAULT_TASK_SPECS.get(profile_id, {})
        elif not isinstance(spec, dict) or not valid_policy_selectors(spec["benchmark_selectors"]):
            block("profile_benchmark_selectors", f"{profile_id} must declare a list of benchmark selectors with metric names")
            spec = {}
        has_quality = False
        eval_summaries: dict[str, str] = {}
        for rec_index, recommendation in enumerate(recommendations):
            rec_path = f"{profile_path}.recommendations[{rec_index}]"
            if not isinstance(recommendation, dict):
                block("recommendation_object", f"{rec_path} must be an object")
                continue
            missing_fields = [
                field
                for field in (
                    "rank",
                    "model_id",
                    "provider",
                    "role",
                    "score",
                    "route_readiness",
                    "local_eval_summary",
                    "local_eval_metrics",
                )
                if field not in recommendation
            ]
            if missing_fields:
                block(
                    "recommendation_required_fields",
                    f"{rec_path} missing fields: " + ", ".join(missing_fields),
                )
            model_id = recommendation.get("model_id")
            if not isinstance(model_id, str) or not model_id.strip() or model_id in ranked_ids:
                block("recommendation_model_id", f"{rec_path}.model_id must be non-empty and unique within its profile")
                continue
            ranked_ids.append(model_id)
            rank = recommendation.get("rank")
            if type(rank) is not int or rank != rec_index + 1:
                block("recommendation_rank", f"{rec_path}.rank must follow the list order")
            score = recommendation.get("score")
            if type(score) not in (int, float) or not 0 <= score <= previous_score:
                block("recommendation_score", f"{rec_path}.score must be finite, in [0, 100] and in descending order")
            else:
                previous_score = score
            readiness = recommendation.get("route_readiness")
            if not isinstance(readiness, str) or readiness not in groups:
                block("recommendation_readiness", f"{rec_path}.route_readiness must name a readiness group")
            else:
                groups[readiness].append(model_id)
            metrics = recommendation.get("local_eval_metrics")
            if not isinstance(metrics, list) or not all(valid_policy_eval_metric(item, profile_id) for item in metrics):
                block("recommendation_local_eval_metrics", f"{rec_path}.local_eval_metrics must list numeric metrics for this profile")
                continue
            if metrics:
                summary = recommendation.get("local_eval_summary")
                if not isinstance(summary, str) or not summary.strip():
                    block("recommendation_local_eval_summary", f"{rec_path}.local_eval_summary must describe the metrics")
                    continue
                if local_eval_quality_signal(metrics, spec) is not None:
                    has_quality = True
                eval_summaries[model_id] = summary
            else:
                missing_eval_ids.append(model_id)

        route_groups = profile.get("route_groups")
        if "route_groups" in profile and (
            not isinstance(route_groups, dict) or route_groups.get("best_fit", ranked_ids) != ranked_ids
            or any(route_groups.get(key) != ids for key, ids in groups.items())
        ):
            block("profile_route_groups", f"{profile_id} route groups must agree with ranked recommendations")
        if isinstance(selection, dict) and any(selection.get(key, ids) != ids for key, ids in groups.items()):
            block("profile_selection_consistency", f"{profile_id} selection readiness disagrees with ranked recommendations")
        present_eval_ids = list(eval_summaries)
        expected_selection = {
            "primary_model_id": ranked_ids[0] if ranked_ids else None,
            "first_test_order": ranked_ids,
            "runnable_now": groups["runnable_now"],
        }
        if isinstance(selection, dict) and any(
            key not in selection or selection[key] != value for key, value in expected_selection.items()
        ):
            block("profile_selection_consistency", f"{profile_id} selection must match ranked recommendations")
        task = task_policy.get(profile_id)
        if not isinstance(task, dict):
            block("task_policy_entry", f"{profile_id} task_policy entry must be an object")
        elif (
            task.get("requires_local_eval_before_runtime_default") is not True
            or task.get("local_eval_scores_present") != present_eval_ids
            or any(key not in task or task[key] != value for key, value in expected_selection.items())
        ):
            block("task_policy_selection", f"{profile_id} task_policy must match the profile selection, eval evidence and gate")

        evidence = profile.get("local_eval_evidence")
        gaps = profile.get("evidence_gaps")
        if not isinstance(evidence, dict):
            block("local_eval_evidence", f"{profile_id} local_eval_evidence must be an object")
        else:
            evidence_required = ("scores_present_model_ids", "scores_missing_model_ids", "used_as_fit_score_input", "summaries")
            missing_evidence = [field for field in evidence_required if field not in evidence]
            if missing_evidence:
                block("local_eval_evidence_fields", f"{profile_id} missing local eval evidence fields: " + ", ".join(missing_evidence))
            used = evidence.get("used_as_fit_score_input")
            if (
                evidence.get("scores_present_model_ids") != present_eval_ids
                or evidence.get("scores_missing_model_ids") != missing_eval_ids
                or evidence.get("summaries") != eval_summaries
                or not isinstance(used, bool)
                or (used and not present_eval_ids)
            ):
                block("local_eval_consistency", f"{profile_id} local eval evidence must match recommendation metrics")
        if (has_quality and policy_quality_enabled(profile) and isinstance(evidence, dict)
                and evidence.get("used_as_fit_score_input") is True):
            facts["profiles_with_local_eval"].append(profile_id)
        else:
            facts["profiles_missing_local_eval"].append(profile_id)
            message = f"{profile_id} has no local quality metric contributing to this task"
            if require_local_eval:
                block("local_eval_required", message)
            else:
                warn("local_eval_missing", message)
        if not isinstance(gaps, dict):
            block("evidence_gaps", f"{profile_id} evidence_gaps must be an object")
        elif gaps.get("missing_local_eval_result_model_ids") != missing_eval_ids:
            block("evidence_gaps_local_eval", f"{profile_id} evidence_gaps must list the models without local eval metrics")
        if "score_policy" not in profile or not isinstance(profile.get("score_policy"), dict):
            block("score_policy", f"{profile_id} score_policy must be an object")

    facts["recommendation_count"] = recommendation_count
    if profile_ids_from_profiles == profile_ids:
        ok("profiles_match_profile_ids", "profiles match profile_ids order")
    else:
        block("profiles_match_profile_ids", "profiles must match profile_ids order")
    if set(task_policy) == set(profile_ids):
        ok("task_policy_profiles", "task_policy covers exactly the listed profile_ids")
    else:
        block("task_policy_profiles", "task_policy must cover exactly the listed profile_ids")

    sensitive_findings = collect_openclaw_policy_sensitive_paths(policy)
    if sensitive_findings:
        examples = "; ".join(f"{item['path']} ({item['reason']})" for item in sensitive_findings[:5])
        block("sensitive_payload_fields", "policy contains forbidden private/provider payload fields: " + examples)
    else:
        ok("sensitive_payload_fields", "no forbidden private/provider payload fields detected")

    status = "ok" if not blockers else "blocked"
    return {
        "schema_version": OPENCLAW_POLICY_LINT_SCHEMA_VERSION,
        "status": status,
        "advisory_only": policy.get("advisory_only") is True,
        "secret_safe": policy.get("secret_safe") is True,
        "no_provider_calls": policy.get("no_provider_calls") is True,
        "writes": {
            "policy_output_allowed": True,
            "live_write_flags": list(OPENCLAW_POLICY_LIVE_WRITE_FLAGS),
            "live_writes_present": live_writes_present,
        },
        "facts": facts,
        "checks": checks,
        "warnings": warnings,
        "blockers": blockers,
    }


def command_policy_lint(args: argparse.Namespace) -> int:
    path = Path(args.file)
    policy = json.loads(path.read_text(encoding="utf-8"))
    result = lint_openclaw_policy_bundle(policy, require_local_eval=args.require_local_eval)
    result["file"] = str(path)
    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=True, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


def load_run_summary(run: sqlite3.Row) -> dict[str, Any]:
    artifacts_dir = run["artifacts_dir"]
    if not artifacts_dir:
        return {}
    path = Path(artifacts_dir) / "run-summary.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def command_report(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    root = Path(args.root)
    with connect(db_path) as conn:
        conn.execute("BEGIN")
        run_id = args.run_id or args.target
        if not run_id:
            row = conn.execute("SELECT id FROM runs ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()
            if row is None:
                raise ValueError("no runs recorded yet")
            run_id = row["id"]
        run = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if run is None and args.target and not args.run_id:
            row = conn.execute(
                "SELECT id FROM runs WHERE task_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                (args.target,),
            ).fetchone()
            if row is not None:
                run_id = row["id"]
                run = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if run is None:
            raise ValueError(f"run not found: {run_id}")
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (run["task_id"],)).fetchone()
        context = conn.execute("SELECT * FROM run_context WHERE run_id = ?", (run_id,)).fetchone()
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
    evidence_used_in_score = any(
        (json.loads(row["rationale_json"]).get("score_components") or {}).get("evidence_used_as_fit_score_input")
        for row in rows
    )

    report_dir = Path(args.output_dir) if args.output_dir else root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    output = Path(args.output) if args.output else report_dir / f"{run_id}.md"
    task_spec = json.loads(context["task_json"]) if context else json.loads(task["spec_json"]) if task else {}
    score_policy = task_spec.get("score_policy") or {
        "profile": "legacy",
        "normalized_weights": fit_weights(task_spec.get("weights") or {}),
        "constraint_overrides": {},
    }
    run_summary = json.loads(context["summary_json"]) if context else load_run_summary(run)
    eligibility = run_summary.get("eligibility") if isinstance(run_summary.get("eligibility"), dict) else {}
    ineligible_models = eligibility.get("ineligible_models") if isinstance(eligibility.get("ineligible_models"), list) else []

    lines = [
        f"# Model a la Carte Report - {run_id}",
        "",
        f"- Task: {task_spec.get('name', run['task_id'])}",
        f"- Task ID: `{run['task_id']}`",
        f"- Created: {run['created_at']}",
        f"- Price/quality ranking as of `{run_summary.get('price_as_of', run['created_at'])}`.",
        f"- Status: {run['status']}",
    ]
    if any(_AA_BENCHMARK in row["rationale_json"] for row in rows):
        lines.append("- Language model benchmarks from [Artificial Analysis](https://artificialanalysis.ai/).")
    if run["notes"]:
        lines.append(f"- Notes: {run['notes']}")
    if score_policy:
        lines.append(f"- Score profile: `{score_policy.get('profile', 'default')}`")
    if eligibility:
        lines.append(
            "- Hard gate: `{gate}`; eligible `{eligible}`; ineligible `{ineligible}`".format(
                gate=eligibility.get("hard_gate", "required_capabilities"),
                eligible=eligibility.get("eligible", 0),
                ineligible=eligibility.get("ineligible", 0),
            )
        )
    route_groups: dict[str, list[str]] = {
        "Runnable Now": [],
        "Needs Key": [],
        "Needs Route": [],
        "Needs Route Discovery": [],
    }
    promo_warnings: list[str] = []
    pricing_lines: list[str] = []
    missing_pricing: list[str] = []
    benchmark_lines: list[str] = []
    missing_benchmarks: list[str] = []
    local_eval_lines: list[str] = []
    missing_local_evals: list[str] = []
    try_first_lines: list[str] = []
    budget_lines: list[str] = []
    premium_lines: list[str] = []
    open_weight_lines: list[str] = []
    evidence_gap_lines: list[str] = []
    for row in rows:
        rationale = json.loads(row["rationale_json"])
        route_info = rationale.get("route_diagnostics") or {}
        readiness = route_info.get("readiness")
        capabilities = set(rationale.get("capabilities") or [])
        benchmark_scores = rationale.get("benchmark_scores") or []
        local_eval_scores = rationale.get("local_eval_scores") or []
        pricing = rationale.get("pricing_snapshot")
        brief_line = "- #{rank} `{model}` ({role}, {readiness}): {benchmark}; {pricing}.".format(
            rank=row["rank"],
            model=row["canonical_name"],
            role=row["recommendation_role"],
            readiness=readiness or "unknown",
            benchmark=benchmark_summary(benchmark_scores),
            pricing=report_pricing_summary(pricing),
        )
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
        if pricing:
            price_bits = []
            image_pricing = pricing.get("image_pricing") if isinstance(pricing.get("image_pricing"), dict) else {}
            if image_pricing.get("price_per_image") is not None:
                price_bits.append(f"image {float(image_pricing['price_per_image']):.6g}")
            if image_pricing.get("price_per_megapixel") is not None:
                price_bits.append(f"MP {float(image_pricing['price_per_megapixel']):.6g}")
            if image_pricing.get("price_per_credit") is not None:
                price_bits.append(f"credit {float(image_pricing['price_per_credit']):.6g}")
            if not image_pricing and pricing.get("input_price_per_million") is not None:
                price_bits.append(f"input {pricing['input_price_per_million']:.6g}")
            if not image_pricing and pricing.get("output_price_per_million") is not None:
                price_bits.append(f"output {pricing['output_price_per_million']:.6g}")
            if pricing.get("promo"):
                price_bits.append(f"promo {pricing.get('promo_status', 'unknown')} ending {pricing.get('promo_end') or 'unknown'}")
                for side in ("input", "output"):
                    regular = pricing.get(f"regular_{side}_price_per_million")
                    if regular is not None:
                        price_bits.append(f"regular {side} {regular:.6g}")
            pricing_lines.append(
                "- `{model}`: {prices} {currency}/{unit}, source `{source}` captured `{captured}` ({url})".format(
                    model=row["canonical_name"],
                    prices=", ".join(price_bits) if price_bits else "price unavailable",
                    currency=pricing.get("currency") or "USD",
                    unit=pricing.get("unit") or "1M tokens",
                    source=pricing.get("source_name") or pricing.get("source_type") or "unknown",
                    captured=pricing.get("captured_at") or "unknown",
                    url=pricing.get("source_url") or "unknown",
                )
            )
            if "price_validity" in pricing:
                pricing_lines.append(f"  - Price validity `{pricing['price_validity']}`, basis `{pricing['price_basis']}`. "
                                     f"{pricing['rerun_trigger']}")
        else:
            missing_pricing.append(row["canonical_name"])
        for warning in rationale.get("pricing_warnings") or []:
            promo_warnings.append(str(warning))
        for score in benchmark_scores:
            if curated.is_curated(score):
                benchmark_lines.append(
                    f"- {score['benchmark_family']} {score['benchmark_version']} source <{score['url']}> "
                    f"(captured {score['extracted_at']})"
                )
        if benchmark_scores:
            benchmark_lines.append(f"- `{row['canonical_name']}`: {benchmark_summary(benchmark_scores)}")
            for score in benchmark_scores:
                if score["benchmark"].startswith("cursorbench:"):
                    benchmark_lines.append(
                        f"  - CursorBench {score['benchmark_version']} source: <{score['url']}> "
                        f"(source date {score['source_date']}; captured {score['extracted_at']})"
                    )
        else:
            missing_benchmarks.append(row["canonical_name"])
        if local_eval_scores:
            local_eval_lines.append(f"- `{row['canonical_name']}`: {eval_summary(local_eval_scores)}")
        else:
            missing_local_evals.append(row["canonical_name"])
        missing_required = rationale.get("required_missing") or []
        if int(row["rank"]) <= 5 and not missing_required:
            try_first_lines.append(brief_line)
        if (rationale.get("score_components", {}).get("cost_source") != "expired_promo_seed"
                and ("low_cost" in capabilities or "cheap_extraction" in capabilities or float(rationale.get("cost_prior") or 0) >= 90)):
            budget_lines.append(brief_line)
        if "judge" in capabilities or str(row["recommendation_role"]).startswith("premium"):
            premium_lines.append(brief_line)
        if "open_weight_candidate" in capabilities:
            open_weight_lines.append(brief_line)
        gaps = []
        if not pricing:
            gaps.append("pricing")
        elif pricing.get("price_basis") == "unavailable":
            gaps.append(f"pricing ({pricing['price_validity']})")
        if not benchmark_scores:
            gaps.append("benchmarks")
        if not local_eval_scores:
            gaps.append("local eval")
        if missing_required:
            gaps.append("required profile capability: " + ", ".join(missing_required))
        if gaps:
            evidence_gap_lines.append(f"- `{row['canonical_name']}`: " + "; ".join(gaps))
    lines.extend(
        [
            "",
            "This is an advisory benchmark-prior recommendation. It does not replace a local task eval.",
            "",
            "## Score Policy",
            "",
            "- Profile: `{profile}`".format(profile=score_policy.get("profile", "default")),
            "- Normalized weights: "
            + ", ".join(f"{key} {value:.3g}" for key, value in (score_policy.get("normalized_weights") or {}).items()),
            "- Evidence-adjusted inputs: " + ("enabled for this run" if evidence_used_in_score else "none used for this run"),
            "- Constraint overrides: "
            + (json.dumps(score_policy.get("constraint_overrides"), sort_keys=True) if score_policy.get("constraint_overrides") else "none"),
            "",
            "## Task Benchmark Selectors",
            "",
        ]
    )
    selector_lines = benchmark_selector_lines(task_spec.get("benchmark_selectors") or [])
    if selector_lines:
        lines.extend(selector_lines)
    else:
        lines.append("- No task-specific benchmark selectors are configured.")
    lines.extend(
        [
            "",
            "## Recommendation Brief",
        ]
    )
    append_report_section(lines, "Try First", try_first_lines, "No complete top-five candidate is ready for first-pass testing.")
    append_report_section(lines, "Budget / Cheap Extraction Candidates", budget_lines, "No budget candidate is in this recommendation set.")
    append_report_section(lines, "Premium Judge Candidates", premium_lines, "No premium judge candidate is in this recommendation set.")
    append_report_section(lines, "Open-Weight Watchlist", open_weight_lines, "No open-weight candidate is in this recommendation set.")
    append_report_section(lines, "Evidence Gaps", evidence_gap_lines, "No pricing, benchmark, or required-capability gaps were detected.")
    hard_gate_lines = []
    for item in ineligible_models:
        missing = item.get("required_missing") or []
        hard_gate_lines.append(
            "- `{model}` ({provider}, {role}): missing {missing}.".format(
                model=item.get("model") or item.get("model_id"),
                provider=item.get("provider") or "unknown",
                role=item.get("role") or "unknown",
                missing=", ".join(missing) if missing else "unknown required capability",
            )
        )
    append_report_section(
        lines,
        "Hard Gate Exclusions",
        hard_gate_lines,
        "No required-capability exclusions were recorded for this run.",
    )
    lines.extend(
        [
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
    lines.extend(["", "## Pricing Snapshot Coverage", ""])
    if pricing_lines:
        lines.extend(pricing_lines)
    if missing_pricing:
        lines.append("")
        lines.append("- Missing dated pricing snapshots: " + ", ".join(missing_pricing))
    lines.extend(["", "## Benchmark Evidence", ""])
    if benchmark_lines:
        lines.extend(benchmark_lines)
    if missing_benchmarks:
        lines.append("")
        lines.append("- Missing normalized benchmark scores: " + ", ".join(missing_benchmarks))
    lines.extend(["", "## Local Eval Evidence", ""])
    if local_eval_lines:
        lines.extend(local_eval_lines)
    if missing_local_evals:
        lines.append("")
        lines.append("- Missing local eval metrics: " + ", ".join(missing_local_evals))
    lines.extend(
        [
            "",
            "## Best Fit Ranking",
            "",
            "| Rank | Model | Provider | Role | Score | Best route now | Pricing snapshot | Benchmark evidence | Credential | Main rationale |",
            "|---:|---|---|---|---:|---|---|---|---|---|",
        ]
    )
    if not rows:
        lines.append("")
        lines.append("No eligible models were ranked for this run.")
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
        pricing = rationale.get("pricing_snapshot")
        if pricing:
            pricing_text = "{source} @ {captured}".format(
                source=pricing.get("source_type") or pricing.get("source_name") or "snapshot",
                captured=pricing.get("captured_at") or "unknown",
            )
            if "price_validity" in pricing:
                pricing_text += f" ({pricing['price_validity']})"
        else:
            pricing_text = "missing"
        benchmark_text = benchmark_summary(rationale.get("benchmark_scores") or [])
        hits = rationale.get("preferred_hits", [])
        missing = rationale.get("required_missing", [])
        parts = [
            report_score_component(rationale, "quality"),
            report_score_component(rationale, "cost"),
            report_score_component(rationale, "speed"),
        ]
        if hits:
            parts.append("hits " + ", ".join(hits))
        if missing:
            parts.append("missing " + ", ".join(missing))
        profile_issues = report_profile_issues(rationale.get("profile_issues", []), pricing)
        if profile_issues:
            parts.append("profile issues " + ", ".join(profile_issues))
        note = rationale.get("notes") or ""
        if note:
            parts.append(note)
        lines.append(
            "| {rank} | {model} | {provider} | {role} | {score:.3f} | `{best_route}` | `{pricing}` | `{benchmark}` | `{credential}` | {reason} |".format(
                rank=row["rank"],
                model=row["canonical_name"],
                provider=row["provider"],
                role=row["recommendation_role"],
                score=float(row["score"]),
                best_route=str(best_route_text).replace("|", "\\|"),
                pricing=str(pricing_text).replace("|", "\\|"),
                benchmark=str(benchmark_text).replace("|", "\\|"),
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
            "- Add local eval metrics before changing runtime defaults or running non-committed corpora at scale.",
            "- Treat missing credentials as integration blockers, not model-quality evidence.",
        ]
    )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json_dumps({"run_id": run_id, "report": str(output)}))
    return 0


def route_fit(conn: sqlite3.Connection, model: sqlite3.Row, spec: dict[str, Any]) -> dict[str, Any]:
    profile_id = spec["id"]
    pricing = latest_pricing_snapshot(conn, model["id"])
    benchmarks = curated.for_task(latest_benchmark_scores(conn, model["id"]), spec)
    evaluations = latest_eval_scores(conn, model["id"], profile_id)
    fit, rationale = score_model(model, spec, pricing, benchmarks, evaluations, offline=True)
    components = rationale["score_components"]
    return {
        "fit": fit,
        "quality": components["quality_score"],
        "missing_capabilities": rationale["required_missing"],
        "local_eval": components["local_eval_used_in_score"],
        "local_eval_sources": (
            rationale["evidence_adjusted_scores"]["quality"]["source_types"]
            if components["local_eval_used_in_score"] else []
        ),
        "pricing": bool(pricing and pricing["price_basis"] != "unavailable"),
        "benchmarks": bool(benchmarks),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Model a la Carte advisory picker for task-specific price/quality selection.")
    parser.add_argument("--version", action="version", version=f"model-carte {__version__}")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="model-selection artifact root")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite registry path")
    sub = parser.add_subparsers(dest="command", required=True)

    if __package__:
        from . import advisory
    else:
        import advisory
    advisory.add_commands(sub, resolve_task_spec, route_fit)

    init_p = sub.add_parser("init", help="create directories, registry schema, and default task spec")
    init_p.add_argument("--no-seed", action="store_true", help="do not seed default model profiles")
    init_p.set_defaults(func=lambda args: command_init(argparse.Namespace(**vars(args), seed=not args.no_seed)))

    seed_p = sub.add_parser("seed-defaults", help="upsert default benchmark-informed model profiles")
    seed_p.set_defaults(func=command_seed)

    status_p = sub.add_parser("status", help="show registry counts and secret-safe credential coverage")
    status_p.add_argument("--pretty", action="store_true")
    status_p.set_defaults(func=command_status)

    task_profiles_p = sub.add_parser("task-profiles", help="list built-in task profiles and benchmark selectors")
    task_profiles_p.add_argument("--profile", help="limit output to one task profile id")
    task_profiles_p.add_argument("--pretty", action="store_true")
    task_profiles_p.set_defaults(func=command_task_profiles)

    doctor_p = sub.add_parser("doctor", help="show secret-safe readiness and missing-key diagnostics")
    doctor_p.add_argument("--pretty", action="store_true")
    doctor_p.set_defaults(func=command_doctor)

    route_health_p = sub.add_parser("route-health", help="show route readiness and LiteLLM alias wiring")
    route_health_p.add_argument("--model", action="append", help="limit output to one model id; repeatable")
    route_health_p.add_argument("--layer", choices=sorted(ROUTE_LAYER_PRIORITY), help="limit route details to one route layer")
    route_health_p.add_argument("--litellm-config", help="LiteLLM config path override for validation")
    route_health_p.add_argument("--openclaw-config", help="runtime config path override for validation")
    route_health_p.add_argument("--openclaw-secrets", help="runtime secrets path override for validation")
    route_health_p.add_argument("--pretty", action="store_true")
    route_health_p.set_defaults(func=command_route_health)

    source_status_p = sub.add_parser("source-status", help="show secret-safe source adapter and key readiness")
    source_status_p.add_argument("--source", choices=SOURCE_CHOICES, help="limit output to one source adapter")
    source_status_p.add_argument("--pretty", action="store_true")
    source_status_p.set_defaults(func=command_source_status)

    provider_smoke_p = sub.add_parser("provider-smoke", help="secret-safe provider metadata endpoint smoke probes")
    provider_smoke_p.add_argument("--all", action="store_true", help="probe all configured provider/source adapters")
    provider_smoke_p.add_argument("--source", action="append", choices=SOURCE_CHOICES, help="source adapter to probe; repeatable")
    provider_smoke_p.add_argument("--live", action="store_true", help="perform network probes; default only checks readiness")
    provider_smoke_p.add_argument("--timeout", type=int, default=15)
    provider_smoke_p.add_argument("--use-openclaw-profile", default="model-carte", help="load env vars from an local credential profile; empty string disables")
    provider_smoke_p.add_argument("--profile-override", action="store_true", help="profile values override already-set env vars")
    provider_smoke_p.add_argument("--pretty", action="store_true")
    provider_smoke_p.set_defaults(func=command_provider_smoke)

    source_doctor_p = sub.add_parser("source-doctor", help="inspect local source snapshot freshness without fetching")
    source_doctor_p.add_argument("--source", action="append", choices=SOURCE_CHOICES, help="source adapter to inspect; repeatable")
    source_doctor_p.add_argument("--at", help="ISO timestamp for freshness calculations; defaults to now")
    source_doctor_p.add_argument("--stale-after-days", type=float, default=2.0)
    source_doctor_p.add_argument("--pretty", action="store_true")
    source_doctor_p.set_defaults(func=command_source_doctor)

    source_prune_p = sub.add_parser("source-prune", help="prune old local source snapshots; dry-run unless --apply is passed")
    source_prune_p.add_argument("--source", action="append", choices=SOURCE_CHOICES, help="source adapter to prune; repeatable")
    source_prune_p.add_argument("--keep-per-source", type=int, default=7)
    source_prune_p.add_argument("--apply", action="store_true", help="delete prune candidates; default is dry-run")
    source_prune_p.add_argument("--pretty", action="store_true")
    source_prune_p.set_defaults(func=command_source_prune)

    source_fetch_p = sub.add_parser("source-fetch", help="fetch a raw source snapshot when its required key is available")
    source_fetch_p.add_argument("--source", required=True, choices=SOURCE_CHOICES)
    source_fetch_p.add_argument("--output", help="output JSON file or directory; defaults to <root>/sources/<source>-<timestamp>.json")
    source_fetch_p.add_argument("--captured-at", help="ISO timestamp; defaults to now")
    source_fetch_p.add_argument("--timeout", type=int, default=30)
    source_fetch_p.add_argument("--dry-run", action="store_true", help="show endpoint/key readiness without making a network request")
    source_fetch_p.add_argument("--pretty", action="store_true")
    source_fetch_p.set_defaults(func=command_source_fetch)

    source_refresh_p = sub.add_parser("source-refresh", help="refresh source snapshots and run known local imports")
    source_refresh_p.add_argument("--all", action="store_true", help="refresh all configured source adapters")
    source_refresh_p.add_argument("--source", action="append", choices=SOURCE_CHOICES, help="source adapter to refresh; repeatable")
    source_refresh_p.add_argument("--output-dir", help="output directory; defaults to <root>/sources")
    source_refresh_p.add_argument("--captured-at", help="ISO timestamp; defaults to now")
    source_refresh_p.add_argument("--timeout", type=int, default=30)
    source_refresh_p.add_argument("--dry-run", action="store_true", help="show planned fetches/imports without network requests")
    source_refresh_p.add_argument("--no-import", dest="import_sources", action="store_false", help="fetch snapshots without running known imports")
    source_refresh_p.add_argument("--use-openclaw-profile", default="model-carte", help="load env vars from an local credential profile; empty string disables")
    source_refresh_p.add_argument("--profile-override", action="store_true", help="profile values override already-set env vars")
    source_refresh_p.add_argument("--force", action="store_true", help="allow another same-day Artificial Analysis fetch")
    source_refresh_p.add_argument("--pretty", action="store_true")
    source_refresh_p.set_defaults(func=command_source_refresh, import_sources=True)

    source_refresh_schedule_p = sub.add_parser("source-refresh-schedule", help="print a scheduler-safe source refresh plan")
    source_refresh_schedule_p.add_argument("--source", action="append", choices=SOURCE_CHOICES, help="source adapter to refresh; repeatable; defaults to all")
    source_refresh_schedule_p.add_argument("--cron", default="17 3 * * *", help="cron expression to include in the generated example")
    source_refresh_schedule_p.add_argument("--timezone", default="UTC")
    source_refresh_schedule_p.add_argument("--cwd", default=".", help="working directory to include in the generated cron example")
    source_refresh_schedule_p.add_argument("--live", action="store_true", help="plan a live refresh; default plan stays dry-run")
    source_refresh_schedule_p.add_argument("--keep-per-source", type=int, default=14)
    source_refresh_schedule_p.add_argument("--apply-prune", action="store_true", help="include retention deletion in the scheduled command")
    source_refresh_schedule_p.add_argument("--force", action="store_true", help="allow another same-day Artificial Analysis fetch")
    source_refresh_schedule_p.add_argument("--no-import", dest="import_sources", action="store_false", help="fetch snapshots without running known imports")
    source_refresh_schedule_p.add_argument("--use-openclaw-profile", default="model-carte", help="local credential profile used by source-refresh")
    source_refresh_schedule_p.add_argument("--profile-override", action="store_true", help="profile values override already-set env vars")
    source_refresh_schedule_p.add_argument("--pretty", action="store_true")
    source_refresh_schedule_p.set_defaults(func=command_source_refresh_schedule, import_sources=True)

    eval_plan_p = sub.add_parser("eval-plan", help="write a synthetic offline eval plan template")
    eval_plan_p.add_argument("--task", help="task spec path or task id; defaults to paper-classification-v1")
    eval_plan_p.add_argument("--output-dir", help="output directory; defaults to <root>/evals/<task-id>")
    eval_plan_p.add_argument("--created-at", help="ISO timestamp; defaults to now")
    eval_plan_p.add_argument("--overwrite", action="store_true")
    eval_plan_p.add_argument("--pretty", action="store_true")
    eval_plan_p.set_defaults(func=command_eval_plan)

    eval_validate_p = sub.add_parser("eval-validate", help="validate offline eval case JSONL shape")
    eval_validate_p.add_argument("--cases", required=True, help="JSONL cases file to validate")
    eval_validate_p.add_argument("--pretty", action="store_true")
    eval_validate_p.set_defaults(func=command_eval_validate)

    eval_run_p = sub.add_parser("eval-run", help="run a local evaluator command once per eval case")
    eval_run_p.add_argument("--cases", required=True, help="JSONL cases file to execute")
    eval_run_p.add_argument("--command", required=True, help="local command to run; each case JSON is passed on stdin")
    eval_run_p.add_argument("--output-dir", help="output directory; defaults to <cases-dir>/runs/<run-id>")
    eval_run_p.add_argument("--run-id", help="stable run id; defaults to timestamped cases filename")
    eval_run_p.add_argument("--cwd", help="working directory for the evaluator command")
    eval_run_p.add_argument("--timeout", type=float, default=30.0, help="per-case timeout in seconds")
    eval_run_p.add_argument("--no-parse-json", dest="parse_json", action="store_false", help="do not parse stdout as JSON")
    eval_run_p.add_argument("--inherit-env", action="store_true", help="let the evaluator inherit the full process environment")
    eval_run_p.add_argument("--pretty", action="store_true")
    eval_run_p.set_defaults(func=command_eval_run, parse_json=True)

    pricing_p = sub.add_parser("pricing-import", help="import a dated pricing snapshot from a structured source file")
    pricing_p.add_argument("--source-type", required=True, choices=sorted(PRICING_SOURCE_TYPES))
    pricing_p.add_argument("--file", required=True, help="JSON file exported from the source")
    pricing_p.add_argument("--source-url", required=True, help="public source URL for attribution and freshness checks")
    pricing_p.add_argument("--name", help="human-readable source snapshot name")
    pricing_p.add_argument("--captured-at", help="ISO timestamp; defaults to now")
    pricing_p.add_argument("--currency", default="USD")
    pricing_p.add_argument("--unit", default="1M tokens")
    pricing_p.add_argument("--notes", default="")
    pricing_p.add_argument("--dry-run", action="store_true")
    pricing_p.add_argument("--pretty", action="store_true")
    pricing_p.set_defaults(func=command_pricing_import)

    benchmark_p = sub.add_parser("benchmark-import", help="import normalized benchmark scores from a source snapshot")
    benchmark_p.add_argument("--source-type", required=True, choices=sorted(BENCHMARK_SOURCE_TYPES))
    benchmark_p.add_argument("--file", required=True, help="JSON file exported from the benchmark source")
    benchmark_p.add_argument("--source-url", required=True, help="public source URL for attribution and freshness checks")
    benchmark_p.add_argument("--captured-at", help="ISO timestamp; defaults to now")
    benchmark_p.add_argument("--dry-run", action="store_true")
    benchmark_p.add_argument("--pretty", action="store_true")
    benchmark_p.set_defaults(func=command_benchmark_import)

    eval_import_p = sub.add_parser("eval-import", help="import sanitized local eval result metrics without provider calls")
    eval_import_p.add_argument("--file", required=True, help="sanitized eval-result JSON file")
    eval_import_p.add_argument("--source-url", help="source URL or repo-relative fixture/report path for attribution")
    eval_import_p.add_argument("--source-type", help="public source label, defaults to payload source.type or sanitized-openclaw-eval")
    eval_import_p.add_argument("--captured-at", help="ISO timestamp; defaults to payload captured_at or now")
    eval_import_p.add_argument("--notes", default="")
    eval_import_p.add_argument("--dry-run", action="store_true")
    eval_import_p.add_argument("--pretty", action="store_true")
    eval_import_p.set_defaults(func=command_eval_import)

    openclaw_policy_p = sub.add_parser("openclaw-policy", help="export an OpenClaw advisory routing policy bundle without live route writes")
    openclaw_policy_p.add_argument("--profile", action="append", help="OpenClaw task profile id to export; repeatable; defaults to all OpenClaw profiles")
    openclaw_policy_p.add_argument("--limit", type=int, default=5, help="recommendations per task profile")
    openclaw_policy_p.add_argument("--generated-at", help="ISO timestamp; defaults to now")
    openclaw_policy_p.add_argument("--output", help="write the policy JSON to this path and print a short summary")
    openclaw_policy_p.add_argument("--score-profile", choices=sorted(SCORE_PROFILE_WEIGHTS), default="default")
    openclaw_policy_p.add_argument("--weight", action="append", help="override score weight as key=value; repeatable")
    openclaw_policy_p.add_argument("--max-input-price", type=float, help="override max input price per million tokens")
    openclaw_policy_p.add_argument("--max-output-price", type=float, help="override max output price per million tokens")
    openclaw_policy_p.add_argument("--pretty", action="store_true")
    openclaw_policy_p.set_defaults(func=command_openclaw_policy)

    policy_lint_p = sub.add_parser("policy-lint", help="lint an OpenClaw advisory policy bundle without provider calls or live writes")
    policy_lint_p.add_argument("--file", required=True, help="OpenClaw advisory policy JSON bundle to lint")
    policy_lint_p.add_argument(
        "--require-local-eval",
        action="store_true",
        help="require at least one task-specific local quality metric used in fit per profile",
    )
    policy_lint_p.add_argument("--pretty", action="store_true")
    policy_lint_p.set_defaults(func=command_policy_lint)

    recommend_p = sub.add_parser("recommend", help="score model profiles against a task spec")
    recommend_p.add_argument("--task", help="task spec JSON path; defaults to <root>/task-specs/paper-classification-v1.json")
    recommend_p.add_argument("--limit", type=int, default=8)
    recommend_p.add_argument("--run-id")
    recommend_p.add_argument("--score-profile", choices=sorted(SCORE_PROFILE_WEIGHTS), default="default")
    recommend_p.add_argument("--weight", action="append", help="override score weight as key=value; repeatable")
    recommend_p.add_argument("--max-input-price", type=float, help="override max input price per million tokens")
    recommend_p.add_argument("--max-output-price", type=float, help="override max output price per million tokens")
    recommend_p.add_argument("--record", action="store_true", default=True)
    recommend_p.add_argument("--no-record", dest="record", action="store_false")
    recommend_p.add_argument("--notes", default="")
    recommend_p.add_argument("--pretty", action="store_true")
    recommend_p.set_defaults(func=command_recommend)

    report_p = sub.add_parser("report", help="render a recorded recommendation run to Markdown")
    report_p.add_argument("target", nargs="?", help="run ID or task ID; defaults to latest run")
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
