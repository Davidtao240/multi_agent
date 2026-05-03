"""Rule-based metrics for Agent benchmark reports."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.schemas.design import TechnicalDesign
from app.schemas.prd import PRDDocument
from app.schemas.requirement import ClarifiedRequirement
from app.schemas.review import ReviewResult
from app.tools.coverage_metrics import (
    score_api_feature_coverage,
    score_db_feature_coverage,
    score_prd_tech_coverage,
)


@dataclass(frozen=True)
class SchemaValidationResult:
    """Schema validation flags for one benchmark case."""

    requirement_valid: bool
    prd_valid: bool
    technical_design_valid: bool
    review_valid: bool

    @property
    def all_valid(self) -> bool:
        return (
            self.requirement_valid
            and self.prd_valid
            and self.technical_design_valid
            and self.review_valid
        )

    def model_dump(self) -> dict[str, bool]:
        return {
            "requirement_valid": self.requirement_valid,
            "prd_valid": self.prd_valid,
            "technical_design_valid": self.technical_design_valid,
            "review_valid": self.review_valid,
            "all_valid": self.all_valid,
        }


def validate_schemas(state: dict[str, Any]) -> SchemaValidationResult:
    """Validate major artifacts against project Pydantic schemas."""
    return SchemaValidationResult(
        requirement_valid=_is_valid(ClarifiedRequirement, state.get("clarified_requirement")),
        prd_valid=_is_valid(PRDDocument, state.get("prd_doc")),
        technical_design_valid=_is_valid(TechnicalDesign, state.get("technical_design")),
        review_valid=_is_valid(ReviewResult, state.get("review_result")),
    )


def score_prd_completeness(prd: dict[str, Any] | None) -> float:
    """Score PRD field completeness from 0.0 to 1.0."""
    prd = prd or {}
    checks = [
        bool(prd.get("product_name")),
        bool(prd.get("positioning")),
        len(prd.get("user_stories") or []) >= 2,
        len(prd.get("feature_modules") or []) >= 3,
        len(prd.get("user_flows") or []) >= 1,
        len(prd.get("non_functional_requirements") or []) >= 2,
        len(prd.get("success_metrics") or []) >= 2,
        "out_of_scope" in prd,
    ]
    return _ratio(checks)


def score_tech_design_completeness(design: dict[str, Any] | None) -> float:
    """Score technical design field completeness from 0.0 to 1.0."""
    design = design or {}
    db_schema = design.get("db_schema") or {}
    code_scaffold = design.get("code_scaffold") or {}
    checks = [
        bool(design.get("architecture_overview")),
        bool(design.get("architecture_style")),
        len(design.get("services") or []) >= 2,
        len(db_schema.get("tables") or []) >= 2,
        len(design.get("api_endpoints") or []) >= 3,
        len(design.get("tech_risks") or []) >= 2,
        bool(code_scaffold.get("directory_structure")),
        bool(code_scaffold.get("key_files")),
        bool(code_scaffold.get("dependencies")),
    ]
    return _ratio(checks)


def score_nfr_coverage(prd: dict[str, Any] | None, design: dict[str, Any] | None) -> float:
    """Score coverage of common non-functional requirement dimensions."""
    text = _normalize_text(
        json.dumps(prd or {}, ensure_ascii=False)
        + " "
        + json.dumps(design or {}, ensure_ascii=False)
    )
    dimensions = [
        ["性能", "performance", "并发", "响应", "吞吐", "延迟"],
        ["安全", "security", "权限", "认证", "鉴权", "加密", "隐私"],
        ["可用性", "availability", "容灾", "备份", "故障", "高可用"],
        ["扩展", "scalability", "伸缩", "扩容", "水平", "弹性"],
        ["可观测", "observability", "监控", "日志", "告警", "追踪"],
    ]
    checks = [any(term in text for term in group) for group in dimensions]
    return _ratio(checks)


def score_risk_mitigation(design: dict[str, Any] | None) -> float:
    """Score whether technical risks include mitigation text."""
    risks = (design or {}).get("tech_risks") or []
    if not risks:
        return 0.0
    mitigated = [
        bool(risk.get("risk")) and len(str(risk.get("mitigation") or "").strip()) >= 8
        for risk in risks
        if isinstance(risk, dict)
    ]
    return _ratio(mitigated)


def count_artifact_items(state: dict[str, Any]) -> dict[str, int]:
    """Count generated artifact details for richer benchmark analysis."""
    prd = state.get("prd_doc") or {}
    design = state.get("technical_design") or {}
    db_schema = design.get("db_schema") or {}
    return {
        "feature_count": len(prd.get("feature_modules") or []),
        "user_story_count": len(prd.get("user_stories") or []),
        "api_count": len(design.get("api_endpoints") or []),
        "db_table_count": len(db_schema.get("tables") or []),
        "risk_count": len(design.get("tech_risks") or []),
    }


def calculate_case_metrics(state: dict[str, Any]) -> dict[str, Any]:
    """Calculate all rule-based metrics for one finished case state."""
    schema_result = validate_schemas(state)
    review = state.get("review_result") or {}
    item_counts = count_artifact_items(state)
    metadata = state.get("metadata") or {}
    memory_hits = state.get("memory_hits") or []
    final_prd_tech_coverage = score_prd_tech_coverage(
        state.get("prd_doc"),
        state.get("technical_design"),
    )
    final_api_coverage = score_api_feature_coverage(
        state.get("prd_doc"),
        state.get("technical_design"),
    )
    final_db_coverage = score_db_feature_coverage(
        state.get("prd_doc"),
        state.get("technical_design"),
    )
    coverage_repair = metadata.get("coverage_repair") or {}
    return {
        "schemas": schema_result.model_dump(),
        "schema_valid": schema_result.all_valid,
        "prd_completeness_score": score_prd_completeness(state.get("prd_doc")),
        "tech_design_completeness_score": score_tech_design_completeness(
            state.get("technical_design")
        ),
        "prd_tech_coverage_rate": final_prd_tech_coverage,
        "api_feature_coverage_rate": final_api_coverage,
        "db_feature_coverage_rate": final_db_coverage,
        "raw_prd_tech_coverage_rate": _optional_float(
            metadata.get("raw_prd_tech_coverage_rate"),
            final_prd_tech_coverage,
        ),
        "raw_api_feature_coverage_rate": _optional_float(
            metadata.get("raw_api_feature_coverage_rate"),
            final_api_coverage,
        ),
        "raw_db_feature_coverage_rate": _optional_float(
            metadata.get("raw_db_feature_coverage_rate"),
            final_db_coverage,
        ),
        "coverage_repair_applied": bool(metadata.get("coverage_repair_applied")),
        "coverage_repair_api_count": len(coverage_repair.get("api") or []),
        "coverage_repair_db_count": len(coverage_repair.get("db") or []),
        "nfr_coverage_score": score_nfr_coverage(
            state.get("prd_doc"),
            state.get("technical_design"),
        ),
        "risk_mitigation_score": score_risk_mitigation(state.get("technical_design")),
        "review_score": float(review.get("overall_score") or 0),
        "review_passed": bool(review.get("passed")),
        "review_issue_count": len(review.get("issues") or []),
        "critical_issue_count": sum(
            1
            for issue in review.get("issues") or []
            if isinstance(issue, dict) and issue.get("severity") == "critical"
        ),
        "reflow_count": int(state.get("reflow_count") or 0),
        "memory_hit": bool(memory_hits),
        "memory_hit_count": int(metadata.get("memory_hit_count") or len(memory_hits) or 0),
        "memory_context_used": bool(metadata.get("memory_context_used")),
        "retrieved_case_similarity": metadata.get("retrieved_case_similarity"),
        # ReAct / tool-calling metrics
        "react_iterations_engineer": int(metadata.get("react_iterations") or 1),
        "react_reviewer_triggered": bool(metadata.get("reviewer_react_triggered")),
        "coverage_repair_applied_flag": bool(metadata.get("coverage_repair_applied")),
        **item_counts,
    }


def summarize_metrics(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-case metrics into report-level metrics."""
    total = len(case_results)
    if total == 0:
        return {
            "case_count": 0,
            "success_count": 0,
            "schema_valid_rate": 0.0,
            "review_pass_rate": 0.0,
            "avg_prd_completeness_score": 0.0,
            "avg_tech_design_completeness_score": 0.0,
            "avg_prd_tech_coverage_rate": 0.0,
            "avg_raw_prd_tech_coverage_rate": 0.0,
            "avg_review_score": 0.0,
            "avg_reflow_count": 0.0,
            "success_rate": 0.0,
            "error_rate": 0.0,
            "clarification_rate": 0.0,
            "avg_duration_seconds": 0.0,
            "avg_api_feature_coverage_rate": 0.0,
            "avg_db_feature_coverage_rate": 0.0,
            "avg_raw_api_feature_coverage_rate": 0.0,
            "avg_raw_db_feature_coverage_rate": 0.0,
            "coverage_repair_rate": 0.0,
            "avg_coverage_repair_api_count": 0.0,
            "avg_coverage_repair_db_count": 0.0,
            "avg_nfr_coverage_score": 0.0,
            "avg_risk_mitigation_score": 0.0,
            "avg_feature_count": 0.0,
            "avg_user_story_count": 0.0,
            "avg_api_count": 0.0,
            "avg_db_table_count": 0.0,
            "avg_risk_count": 0.0,
            "avg_review_issue_count": 0.0,
            "critical_issue_rate": 0.0,
            "memory_hit_rate": None,
            "avg_memory_hits": None,
            "memory_context_used_rate": None,
            "avg_retrieved_case_similarity": None,
            "avg_react_iterations_engineer": None,
            "react_reviewer_triggered_rate": None,
            "task_submit_latency_ms": None,
            "api_timeout_rate": None,
            "background_task_success_rate": None,
            "concurrent_task_success_rate": None,
            "avg_queue_wait_seconds": None,
            "checkpoint_recovery_rate": None,
            "resume_success_rate": None,
            "interrupted_task_recovery_rate": None,
            "state_persistence_coverage": None,
            "avg_node_latency_seconds": None,
            "avg_llm_call_count": None,
            "avg_node_error_count": None,
            "avg_schema_validation_failure_count": None,
            "avg_token_usage_estimate": None,
        }

    successful = [r for r in case_results if r.get("status") == "success"]
    metrics = [r.get("metrics") or {} for r in case_results]
    return {
        "case_count": total,
        "success_count": len(successful),
        "schema_valid_rate": _avg_bool(metrics, "schema_valid"),
        "review_pass_rate": _avg_bool(metrics, "review_passed"),
        "success_rate": len(successful) / total,
        "error_rate": (total - len(successful)) / total,
        "clarification_rate": _avg_bool(case_results, "clarification_used"),
        "avg_duration_seconds": _avg_float(case_results, "duration_seconds"),
        "avg_prd_completeness_score": _avg_float(metrics, "prd_completeness_score"),
        "avg_tech_design_completeness_score": _avg_float(
            metrics, "tech_design_completeness_score"
        ),
        "avg_prd_tech_coverage_rate": _avg_float(metrics, "prd_tech_coverage_rate"),
        "avg_raw_prd_tech_coverage_rate": _avg_float(metrics, "raw_prd_tech_coverage_rate"),
        "avg_api_feature_coverage_rate": _avg_float(metrics, "api_feature_coverage_rate"),
        "avg_db_feature_coverage_rate": _avg_float(metrics, "db_feature_coverage_rate"),
        "avg_raw_api_feature_coverage_rate": _avg_float(metrics, "raw_api_feature_coverage_rate"),
        "avg_raw_db_feature_coverage_rate": _avg_float(metrics, "raw_db_feature_coverage_rate"),
        "coverage_repair_rate": _avg_bool(metrics, "coverage_repair_applied"),
        "avg_coverage_repair_api_count": _avg_float(metrics, "coverage_repair_api_count"),
        "avg_coverage_repair_db_count": _avg_float(metrics, "coverage_repair_db_count"),
        "avg_nfr_coverage_score": _avg_float(metrics, "nfr_coverage_score"),
        "avg_risk_mitigation_score": _avg_float(metrics, "risk_mitigation_score"),
        "avg_review_score": _avg_float(metrics, "review_score"),
        "avg_reflow_count": _avg_float(metrics, "reflow_count"),
        "avg_feature_count": _avg_float(metrics, "feature_count"),
        "avg_user_story_count": _avg_float(metrics, "user_story_count"),
        "avg_api_count": _avg_float(metrics, "api_count"),
        "avg_db_table_count": _avg_float(metrics, "db_table_count"),
        "avg_risk_count": _avg_float(metrics, "risk_count"),
        "avg_review_issue_count": _avg_float(metrics, "review_issue_count"),
        "critical_issue_rate": _avg_bool(metrics, "critical_issue_count"),
        # Memory/RAG metrics. These are populated after ChromaDB Memory is wired in.
        "memory_hit_rate": _avg_optional_bool(case_results, "memory_hit"),
        "avg_memory_hits": _avg_optional_float(case_results, "memory_hit_count"),
        "memory_context_used_rate": _avg_optional_bool(case_results, "memory_context_used"),
        "avg_retrieved_case_similarity": _avg_optional_float(
            case_results, "retrieved_case_similarity"
        ),
        # ReAct metrics
        "avg_react_iterations_engineer": _avg_float(metrics, "react_iterations_engineer"),
        "react_reviewer_triggered_rate": _avg_bool(metrics, "react_reviewer_triggered"),
        # Async/background task metrics. These are populated by API-level evals.
        "task_submit_latency_ms": _avg_optional_float(
            case_results, "task_submit_latency_ms"
        ),
        "api_timeout_rate": _avg_optional_bool(case_results, "api_timeout"),
        "background_task_success_rate": _avg_optional_bool(
            case_results, "background_task_success"
        ),
        "concurrent_task_success_rate": _avg_optional_bool(
            case_results, "concurrent_task_success"
        ),
        "avg_queue_wait_seconds": _avg_optional_float(case_results, "queue_wait_seconds"),
        # Checkpoint/resume metrics. These are populated by recovery tests.
        "checkpoint_recovery_rate": _avg_optional_bool(
            case_results, "checkpoint_recovered"
        ),
        "resume_success_rate": _avg_optional_bool(case_results, "resume_success"),
        "interrupted_task_recovery_rate": _avg_optional_bool(
            case_results, "interrupted_task_recovered"
        ),
        "state_persistence_coverage": _avg_optional_float(
            case_results, "state_persistence_coverage"
        ),
        # Observability metrics. These are populated when node-level tracing is added.
        "avg_node_latency_seconds": _avg_optional_float(
            case_results, "node_latency_seconds"
        ),
        "avg_llm_call_count": _avg_optional_float(case_results, "llm_call_count"),
        "avg_node_error_count": _avg_optional_float(case_results, "node_error_count"),
        "avg_schema_validation_failure_count": _avg_optional_float(
            case_results, "schema_validation_failure_count"
        ),
        "avg_token_usage_estimate": _avg_optional_float(
            case_results, "token_usage_estimate"
        ),
    }


def _is_valid(schema_type: Any, value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    try:
        schema_type.model_validate(value)
    except ValidationError:
        return False
    return True


def _collect_feature_terms(prd: dict[str, Any]) -> list[list[str]]:
    features = []
    for module in prd.get("feature_modules") or []:
        terms = []
        name = module.get("name")
        if name:
            terms.append(str(name))
        terms.extend(str(item) for item in module.get("sub_features") or [] if item)
        if terms:
            features.append(terms)
    return features


def _score_feature_coverage(prd: dict[str, Any] | None, target_text: str) -> float:
    features = _collect_feature_terms(prd or {})
    if not features:
        return 0.0
    covered = 0
    for feature_terms in features:
        if any(_term_appears(term, target_text) for term in feature_terms):
            covered += 1
    return covered / len(features)


def _term_appears(term: str, text: str) -> bool:
    normalized = _normalize_text(term)
    if not normalized:
        return False
    if normalized in text:
        return True
    tokens = [token for token in re.split(r"\s+", normalized) if len(token) >= 3]
    return bool(tokens) and any(token in text for token in tokens)


def _normalize_text(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[_\-_/|:：,，.。;；()（）\[\]【】{}\"']", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _ratio(checks: list[bool]) -> float:
    if not checks:
        return 0.0
    return sum(1 for item in checks if item) / len(checks)


def _avg_bool(items: list[dict[str, Any]], key: str) -> float:
    if not items:
        return 0.0
    return sum(1 for item in items if item.get(key)) / len(items)


def _avg_float(items: list[dict[str, Any]], key: str) -> float:
    if not items:
        return 0.0
    return sum(float(item.get(key) or 0) for item in items) / len(items)


def _optional_float(value: Any, fallback: float) -> float:
    if value is None:
        return fallback
    return float(value)


def _avg_optional_bool(items: list[dict[str, Any]], key: str) -> float | None:
    values = [item.get(key) for item in items if key in item]
    if not values:
        return None
    return sum(1 for value in values if value) / len(values)


def _avg_optional_float(items: list[dict[str, Any]], key: str) -> float | None:
    values = [item.get(key) for item in items if key in item and item.get(key) is not None]
    if not values:
        return None
    return sum(float(value) for value in values) / len(values)
