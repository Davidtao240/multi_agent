"""Reviewer Agent: LLM review plus rule-based API/DB feature coverage checks."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import get_settings
from app.core.llm import get_structured_llm
from app.core.logger import logger
from app.core.prompts import REVIEWER_SYSTEM_PROMPT, REVIEWER_USER_PROMPT
from app.graph.state import AgentState
from app.schemas.review import ReviewResult, ReviewTargetType
from app.storage.repo_memory import search_memory_sync
from app.tools.coverage_metrics import (
    collect_feature_terms,
    missing_feature_mappings,
    score_api_feature_coverage,
    score_db_feature_coverage,
    score_prd_tech_coverage,
)


def reviewer_node(state: AgentState) -> dict:
    """Review PRD and technical design, then enforce coverage gates."""
    logger.info("Reviewer Agent started", extra={"node": "reviewer"})

    prd_doc = state.get("prd_doc", {})
    technical_design = state.get("technical_design", {})
    clarified_req = state.get("clarified_requirement", {})
    metadata = state.get("metadata", {}) or {}

    memory_hits = []
    memory_context = ""
    if _memory_enabled(metadata):
        memory_hits = search_memory_sync(
            _build_review_memory_query(prd_doc, technical_design, clarified_req, metadata),
            top_k=get_settings().memory_top_k,
            memory_types=["review", "architecture_pattern"],
        )
        memory_context = _format_memory_context(memory_hits)

    structured_llm = get_structured_llm(ReviewResult)
    messages = [
        SystemMessage(content=REVIEWER_SYSTEM_PROMPT),
        HumanMessage(
            content=REVIEWER_USER_PROMPT.format(
                prd_doc=json.dumps(prd_doc, ensure_ascii=False, indent=2),
                technical_design=json.dumps(technical_design, ensure_ascii=False, indent=2),
                clarified_requirement=json.dumps(clarified_req, ensure_ascii=False, indent=2),
                extra_context="",
                memory_context=memory_context,
            )
        ),
    ]

    result: ReviewResult = structured_llm.invoke(messages)
    result_dict = _apply_rule_based_adjustment(result.model_dump(), prd_doc, technical_design)

    reflow_count = int(state.get("reflow_count", 0) or 0)
    reflow_target = _target_value(result_dict.get("reflow_target"))
    if not result_dict.get("passed", False) and reflow_target != "none":
        reflow_count += 1

    logger.info(
        "Reviewer Agent completed",
        extra={
            "node": "reviewer",
            "passed": result_dict.get("passed"),
            "overall_score": result_dict.get("overall_score"),
            "reflow_target": reflow_target,
            "reflow_count": reflow_count,
        },
    )

    return {
        "review_result": result_dict,
        "reflow_count": reflow_count,
        "current_node": "reviewer",
        "memory_hits": memory_hits,
        "metadata": {
            **metadata,
            "review_memory_context_used": bool(memory_context),
        },
        "execution_logs": [
            {
                "node": "reviewer",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "passed": result_dict.get("passed"),
                "overall_score": result_dict.get("overall_score"),
                "reflow_target": reflow_target,
                "memory_hit_count": len(memory_hits),
            }
        ],
    }


def _apply_rule_based_adjustment(
    review: dict[str, Any],
    prd_doc: dict[str, Any],
    technical_design: dict[str, Any],
) -> dict[str, Any]:
    api_coverage = score_api_feature_coverage(prd_doc, technical_design)
    db_coverage = score_db_feature_coverage(prd_doc, technical_design)
    prd_tech_coverage = score_prd_tech_coverage(prd_doc, technical_design)
    missing = missing_feature_mappings(prd_doc, technical_design)
    has_features = bool(collect_feature_terms(prd_doc or {}))

    issues = list(review.get("issues") or [])
    suggestions = list(review.get("suggestions") or [])
    severe_mapping_gap = has_features and (api_coverage < 0.5 or db_coverage < 0.5)

    if missing["api"]:
        issues.append(
            {
                "category": "completeness",
                "severity": "high" if severe_mapping_gap else "medium",
                "description": "PRD feature modules missing API mapping: "
                + ", ".join(missing["api"]),
                "suggestion": "Add domain-specific endpoints whose path or description explicitly covers these feature modules.",
                "target": ReviewTargetType.ENGINEER,
            }
        )
    if missing["db"]:
        issues.append(
            {
                "category": "completeness",
                "severity": "high" if severe_mapping_gap else "medium",
                "description": "PRD feature modules missing DB schema mapping: "
                + ", ".join(missing["db"]),
                "suggestion": "Add tables or columns whose names/descriptions explicitly persist these feature modules.",
                "target": ReviewTargetType.ENGINEER,
            }
        )

    if severe_mapping_gap:
        suggestions.append(
            "Rework the technical design so every PRD feature has traceable service/API/DB coverage."
        )
        review["passed"] = False
        review["reflow_target"] = ReviewTargetType.ENGINEER
        review["tech_score"] = min(float(review.get("tech_score") or 0), 6.0)
        review["overall_score"] = min(float(review.get("overall_score") or 0), 6.5)
    elif missing["api"] or missing["db"]:
        feature_count = max(1, len(collect_feature_terms(prd_doc or {})))
        missing_ratio = (len(missing["api"]) + len(missing["db"])) / (feature_count * 2)
        coverage_gap = max(1.0 - api_coverage, 1.0 - db_coverage)
        penalty = max(0.5, min(1.8, coverage_gap * 2.0 + missing_ratio))
        review["tech_score"] = max(7.0, round(float(review.get("tech_score") or 0) - penalty, 2))
        review["overall_score"] = max(
            7.0,
            round(float(review.get("overall_score") or 0) - penalty, 2),
        )
    elif issues and prd_tech_coverage < 0.8:
        review["overall_score"] = min(float(review.get("overall_score") or 0), 7.0)

    review["issues"] = issues
    review["suggestions"] = suggestions
    summary = review.get("summary") or ""
    review["summary"] = (
        f"{summary}\nRule coverage: PRD-Tech={prd_tech_coverage:.2f}, "
        f"API-Feature={api_coverage:.2f}, DB-Feature={db_coverage:.2f}."
    ).strip()
    return review


def _memory_enabled(metadata: dict[str, Any]) -> bool:
    if "memory_enabled" in metadata:
        return bool(metadata.get("memory_enabled"))
    return bool(get_settings().memory_enabled)


def _build_review_memory_query(
    prd_doc: dict[str, Any],
    technical_design: dict[str, Any],
    clarified_req: dict[str, Any],
    metadata: dict[str, Any],
) -> str:
    feature_names = [
        str(module.get("name") or "")
        for module in prd_doc.get("feature_modules") or []
        if isinstance(module, dict)
    ]
    return " ".join(
        part
        for part in [
            str(metadata.get("domain") or ""),
            str(clarified_req.get("goal") or ""),
            " ".join(feature_names),
            json.dumps(technical_design.get("api_endpoints") or [], ensure_ascii=False),
            json.dumps(technical_design.get("db_schema") or {}, ensure_ascii=False),
        ]
        if part
    )


def _format_memory_context(memory_hits: list[dict[str, Any]]) -> str:
    if not memory_hits:
        return ""
    settings = get_settings()
    max_context_chars = max(0, settings.memory_context_max_chars)
    max_item_chars = max(0, settings.memory_item_max_chars)
    lines = []
    for index, item in enumerate(memory_hits, start=1):
        metadata = item.get("metadata") or {}
        content = _truncate_text(str(item.get("content", "")), max_item_chars)
        lines.append(
            f"{index}. [{metadata.get('memory_type', 'memory')} score={item.get('score')}] "
            f"{content}"
        )
    return _truncate_text("\n".join(lines), max_context_chars)


def _target_value(target: Any) -> str:
    return str(getattr(target, "value", target or "none"))


def _truncate_text(value: str, max_chars: int) -> str:
    value = value.strip()
    if max_chars <= 0 or len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + "\n...[memory truncated]"
