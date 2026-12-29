"""Additional model identities and task profiles for offline evaluation."""
from __future__ import annotations

from copy import deepcopy
from typing import Any


# These names identify evidence sources. They do not confer credentials,
# executable routes, capabilities, prices, or model quality estimates.
CANDIDATE_REFS = {
    "claude-sonnet-5": ("Claude Sonnet 5", "anthropic/claude-sonnet-5"),
    "mimo-v2-5": ("MiMo V2.5", "xiaomi/mimo-v2.5"),
    "grok-build-0-1": ("Grok Build 0.1", "xai/grok-build-0.1"),
    "kimi-k2-7-code": ("Kimi K2.7 Code", "moonshot/kimi-k2.7-code"),
    "step-3-7-flash": ("Step 3.7 Flash", "stepfun/step-3.7-flash"),
    "tencent-hy3-preview": ("Tencent Hy3 Preview", "tencent/hy3-preview"),
    "qwen3-7-max-2026-06-08": ("Qwen3.7 Max 2026-06-08", "dashscope/qwen3.7-max-2026-06-08"),
    "gpt-6.1-sol": ("GPT-6.1 Sol", "openai/gpt-6.1-sol"),
    "gpt-6-sol": ("GPT-6 Sol", "openai/gpt-6-sol"),
    "gpt-5.6-sol": ("GPT-5.6 Sol", "openai/gpt-5.6-sol"),
}

EXTRA_ALIASES = {
    "claude-sonnet-5": ["anthropic/claude-5-sonnet", "claude-5-sonnet"],
    "deepseek-v4-flash-max": ["deepseek-v4-flash", "deepseek v4 flash"],
    "deepseek-v4-pro-max": ["deepseek-v4-pro", "deepseek v4 pro"],
    "mimo-v2-5": ["xiaomi mimo v2.5"],
    "mimo-v2-5-pro": ["xiaomi mimo v2.5 pro", "mimo v2.5 pro"],
    "minimax-m3": ["minimax m3"],
    "glm-5-2-max": ["glm 5.2", "z.ai/glm-5.2"],
    "grok-build-0-1": ["x-ai/grok-build-0.1", "xai grok build 0.1"],
    "kimi-k2-7-code": ["moonshotai/kimi-k2.7-code"],
    "step-3-7-flash": ["stepfun/step-3.7-flash", "stepfun step 3.7 flash"],
    "tencent-hy3-preview": ["tencent/tencent-hy3-preview", "hy3-preview"],
    "qwen3-7-max-2026-06-08": ["qwen/qwen3.7-max-2026-06-08"],
}


def unverified_candidates() -> list[dict[str, Any]]:
    notes = "Unverified candidate. Confirm capabilities, pricing and route support before use."
    return [
        {
            "id": model_id,
            "canonical_name": name,
            "provider": ref.split("/", 1)[0],
            "route": ref,
            "routes": [{"layer": "benchmark_only", "route": ref, "notes": notes}],
            "role": "unverified_candidate",
            "status": "benchmark_only",
            "capabilities": [],
            "credential_env": [],
            "notes": notes,
        }
        for model_id, (name, ref) in CANDIDATE_REFS.items()
    ]


def operational_profiles(base: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Reuse established budget, capability and benchmark policies with distinct eval IDs."""
    profiles: dict[str, dict[str, Any]] = {}

    def derive(
        profile_id: str,
        source_id: str,
        name: str,
        description: str,
        *,
        required: list[str] | None = None,
        preferred: list[str] | None = None,
        local_metrics: list[str] | None = None,
    ) -> None:
        profile = deepcopy(base[source_id])
        family = profile_id.rsplit("-v", 1)[0].replace("-", "_")
        profile.update(id=profile_id, name=name, description=description, task_family=family)
        if required is not None:
            profile["required_capabilities"] = required
        if preferred is not None:
            profile["preferred_capabilities"] = preferred
        if local_metrics is not None:
            for selector in profile["benchmark_selectors"]:
                if selector["benchmark"] == "local eval":
                    selector.update(id=f"local-{profile_id}", metrics=local_metrics, use=f"Sanitized {name.lower()} cases")
        profiles[profile_id] = profile

    derive(
        "openclaw-main-agent-v1", "tool-use-v1", "OpenClaw main agent",
        "Sustain a long conversation, retrieve relevant memory, use tools and ground answers in evidence.",
        required=["tool_calling", "structured_json", "long_context"],
        preferred=["document_reasoning", "reasoning", "fast", "multilingual"],
        local_metrics=["tool_plan_validity", "answer_grounding", "hallucination_rate", "recall_at_k", "tone_fit"],
    )
    derive(
        "openclaw-tool-agent-v1", "tool-use-v1", "OpenClaw tool agent",
        "Orchestrate CLI and function calls with validated arguments and recovery after tool errors.",
        local_metrics=["schema_validity", "tool_plan_validity", "tool_error_recovery", "retry_rate"],
    )
    derive(
        "repo-coding-v1", "coding-v1", "Repository implementation",
        "Edit a repository, produce a valid patch and verify changes with tests.",
    )
    derive(
        "repo-review-v1", "openclaw-repo-review-v1", "Repository review",
        "Review diffs and report reproducible regressions with file-level evidence.",
    )
    derive(
        "adjudication-factual-v1", "adjudication-v1", "Factual adjudication",
        "Check citations and resolve disagreements against the supplied source documents.",
        required=["judge", "structured_json", "document_reasoning"],
        preferred=["reasoning", "long_context"],
        local_metrics=["citation_precision", "evidence_grounding", "hallucination_rate", "calibration"],
    )
    derive(
        "adjudication-risky-action-v1", "openclaw-risky-action-verifier-v1", "Risky action adjudication",
        "Identify high-impact decisions and public actions requiring human review. Abstain on uncertain evidence.",
    )
    derive(
        "trajectory-verifier-v1", "adjudication-v1", "Agent trajectory review",
        "Score sanitized action sequences and artifacts for progress, errors and rubric agreement offline.",
        local_metrics=["rubric_agreement", "calibration", "rationale_quality"],
    )
    derive(
        "ocr-doc-extraction-v1", "openclaw-ocr-doc-extraction-v1", "OCR and document extraction",
        "Preserve exact field values, table structure, layout and source provenance.",
    )
    derive(
        "paper-classification-v2", "openclaw-paper-classification-v1", "Post-extraction paper classification",
        "Classify papers using extracted passages and taxonomy labels, keeping evidence tied to the source.",
    )
    derive(
        "vision-ui-screenshot-v1", "openclaw-ui-screenshot-review-v1", "UI screenshot inspection",
        "Inspect visible controls, text and layout defects in screenshots.",
    )
    derive(
        "image-editing-v1", "image-cleanup-inpainting-v1", "Image editing",
        "Compare API image cleanup and inpainting outcomes with local, sanitized evaluation cases.",
    )
    derive(
        "translation-localization-v1", "openclaw-translation-v1", "Translation and localization",
        "Preserve source meaning and adapt administrative or hospitality language to the intended audience.",
    )
    derive(
        "summarization-briefing-v1", "summarization-v1", "Source-based briefing",
        "Produce a concise briefing, preserving source facts and flagging omissions or uncertainty.",
        local_metrics=["answer_grounding", "omission_rate", "hallucination_rate"],
    )
    return profiles
