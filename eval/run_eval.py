"""Run benchmark cases against the current multi-Agent pipeline.

The runner intentionally bypasses FastAPI and human interrupt nodes so it can
produce repeatable baseline/optimized reports from the core Agent nodes.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.agents.engineer_agent import engineer_node
from app.agents.orchestrator_agent import input_normalize_node
from app.agents.planner_agent import planner_node
from app.agents.reviewer_agent import reviewer_node
from app.agents.solution_agent import solution_node
from app.core.config import get_settings
from app.core.observability import trace_node
from app.schemas.review import ReviewTargetType
from app.storage.repo_memory import save_memory_sync
from app.tools.coverage_metrics import (
    missing_feature_mappings,
    score_api_feature_coverage,
    score_db_feature_coverage,
    score_prd_tech_coverage,
)
from eval.metrics import (
    calculate_case_metrics,
    score_nfr_coverage,
    score_risk_mitigation,
    summarize_metrics,
    validate_schemas,
)
from eval.report import build_report, write_reports
from eval.time_utils import beijing_isoformat


def main() -> int:
    args = parse_args()
    cases = load_cases(args.cases)
    if args.limit is not None:
        cases = cases[: args.limit]

    settings = get_settings()
    prompt_version = settings.prompt_version
    started_at = beijing_isoformat()
    case_results = []

    print(f"Running {len(cases)} benchmark case(s) with model={settings.openai_model_name} prompt_version={prompt_version}")
    for index, case in enumerate(cases, start=1):
        print(f"[{index}/{len(cases)}] {case['id']} {case['name']}")
        case_results.append(
            run_case(
                case,
                max_reflow=args.max_reflow,
                memory_enabled=args.memory_enabled,
                fast_review=args.fast_review,
            )
        )

    finished_at = beijing_isoformat()
    summary = summarize_metrics(case_results)
    summary["prompt_version"] = prompt_version
    report = build_report(
        run_name=args.run_name,
        mode=args.mode,
        model_name=settings.openai_model_name,
        memory_enabled=args.memory_enabled,
        fast_review=args.fast_review,
        summary=summary,
        case_results=case_results,
        started_at=started_at,
        finished_at=finished_at,
    )
    paths = write_reports(report, args.output_dir, prompt_version=prompt_version)
    print("Report written:")
    print(f"  JSON: {paths['json']}")
    print(f"  Markdown: {paths['markdown']}")

    if args.compare_baseline is not None:
        check_regression(summary, args.compare_baseline)

    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Agent benchmark evaluation.")
    parser.add_argument(
        "--cases",
        type=Path,
        default=PROJECT_ROOT / "eval" / "eval_cases.json",
        help="Path to benchmark cases JSON.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "eval" / "reports" / "result",
        help="Directory for generated reports.",
    )
    parser.add_argument("--run-name", default="baseline", help="Report run name.")
    parser.add_argument(
        "--mode",
        default="baseline",
        choices=["baseline", "optimized", "experiment"],
        help="Evaluation mode label.",
    )
    parser.add_argument("--limit", type=int, default=None, help="Run only first N cases.")
    parser.add_argument("--max-reflow", type=int, default=2, help="Max simulated reflows.")
    parser.add_argument(
        "--memory-enabled",
        action="store_true",
        help="Mark report as memory-enabled. The current runner only records this flag.",
    )
    parser.add_argument(
        "--fast-review",
        action="store_true",
        help="Use deterministic rule-based review in eval instead of the LLM Reviewer Agent.",
    )
    parser.add_argument(
        "--compare-baseline",
        type=Path,
        default=None,
        metavar="BASELINE_JSON",
        help="Path to a baseline report JSON. Prints regression warnings if key metrics drop.",
    )
    return parser.parse_args()


def load_cases(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_case(
    case: dict[str, Any],
    *,
    max_reflow: int,
    memory_enabled: bool = False,
    fast_review: bool = False,
) -> dict[str, Any]:
    started = time.perf_counter()
    state: dict[str, Any] = {
        "user_input": case["user_input"],
        "task_id": case["id"],
        "max_reflow_count": max_reflow,
        "reflow_count": 0,
        "metadata": {
            "eval_case_id": case["id"],
            "domain": case.get("domain", ""),
            "difficulty": case.get("difficulty", ""),
            "memory_enabled": memory_enabled,
            "fast_review": fast_review,
        },
    }

    try:
        _merge_state_update(state, _run_node("input_normalize", input_normalize_node, state))
        _merge_state_update(state, _run_node("planner", planner_node, state))

        clarification_used = bool(state.get("needs_human_clarification"))
        if state.get("needs_human_clarification"):
            state["human_feedback"] = case.get("clarification_answer", "")
            state["human_clarification_confirmed"] = True
            state["needs_human_clarification"] = False
            _merge_state_update(state, _run_node("planner", planner_node, state))

        _merge_state_update(state, _run_node("solution", solution_node, state))
        _merge_state_update(state, _run_node("engineer", engineer_node, state))
        _merge_state_update(state, _run_review_node(state, fast_review))

        while _needs_reflow(state) and int(state.get("reflow_count") or 0) < max_reflow:
            reflow_target = _reflow_target(state)
            if reflow_target == "solution":
                _merge_state_update(state, _run_node("solution", solution_node, state))
                _merge_state_update(state, _run_node("engineer", engineer_node, state))
            elif reflow_target == "engineer":
                _merge_state_update(state, _run_node("engineer", engineer_node, state))
            else:
                break
            _merge_state_update(state, _run_review_node(state, fast_review))

        metrics = calculate_case_metrics(state)
        if memory_enabled:
            _save_case_memory(case, state, metrics)
        metadata = state.get("metadata") or {}
        runtime_metrics = metadata.get("metrics") or {}
        return {
            "case_id": case["id"],
            "name": case.get("name", ""),
            "user_input": case.get("user_input", ""),
            "domain": case.get("domain", ""),
            "difficulty": case.get("difficulty", ""),
            "status": "success",
            "clarification_used": clarification_used,
            "duration_seconds": round(time.perf_counter() - started, 3),
            "metrics": metrics,
            "memory_hit": metrics.get("memory_hit"),
            "memory_hit_count": metrics.get("memory_hit_count"),
            "memory_context_used": metrics.get("memory_context_used"),
            "retrieved_case_similarity": metadata.get("retrieved_case_similarity"),
            "node_latency_seconds": runtime_metrics.get("node_latency_seconds"),
            "llm_call_count": runtime_metrics.get("llm_call_count"),
            "node_error_count": runtime_metrics.get("node_error_count"),
            "schema_validation_failure_count": runtime_metrics.get(
                "schema_validation_failure_count"
            ),
            "artifacts": {
                "clarified_requirement": state.get("clarified_requirement"),
                "prd_doc": state.get("prd_doc"),
                "technical_design": state.get("technical_design"),
                "review_result": state.get("review_result"),
            },
        }
    except Exception as exc:
        return {
            "case_id": case["id"],
            "name": case.get("name", ""),
            "user_input": case.get("user_input", ""),
            "domain": case.get("domain", ""),
            "difficulty": case.get("difficulty", ""),
            "status": "error",
            "clarification_used": bool(state.get("human_clarification_confirmed")),
            "duration_seconds": round(time.perf_counter() - started, 3),
            "error": str(exc),
            "metrics": {
                "schema_valid": False,
                "prd_completeness_score": 0.0,
                "tech_design_completeness_score": 0.0,
                "prd_tech_coverage_rate": 0.0,
                "review_score": 0.0,
                "review_passed": False,
                "review_issue_count": 0,
                "critical_issue_count": 0,
                "reflow_count": int(state.get("reflow_count") or 0),
                "api_feature_coverage_rate": 0.0,
                "db_feature_coverage_rate": 0.0,
                "nfr_coverage_score": 0.0,
                "risk_mitigation_score": 0.0,
                "feature_count": 0,
                "user_story_count": 0,
                "api_count": 0,
                "db_table_count": 0,
                "risk_count": 0,
            },
        }


def _save_case_memory(
    case: dict[str, Any],
    state: dict[str, Any],
    metrics: dict[str, Any],
) -> None:
    content = json.dumps(
        _build_case_memory_summary(case, state, metrics),
        ensure_ascii=False,
    )
    save_memory_sync(
        content,
        metadata={
            "memory_type": "case",
            "source": "eval",
            "case_id": case.get("id"),
            "domain": case.get("domain", ""),
            "api_feature_coverage_rate": metrics.get("api_feature_coverage_rate"),
            "db_feature_coverage_rate": metrics.get("db_feature_coverage_rate"),
            "prd_tech_coverage_rate": metrics.get("prd_tech_coverage_rate"),
        },
        memory_id=f"eval_case_{case.get('id')}",
    )


def _build_case_memory_summary(
    case: dict[str, Any],
    state: dict[str, Any],
    metrics: dict[str, Any],
) -> dict[str, Any]:
    prd_doc = state.get("prd_doc") or {}
    technical_design = state.get("technical_design") or {}
    review_result = state.get("review_result") or {}
    db_schema = technical_design.get("db_schema") or {}

    return {
        "case_id": case.get("id"),
        "name": case.get("name"),
        "domain": case.get("domain"),
        "difficulty": case.get("difficulty"),
        "user_input_summary": _truncate_text(str(case.get("user_input") or ""), 240),
        "prd_features": _feature_summaries(prd_doc),
        "api_patterns": _api_summaries(technical_design),
        "db_patterns": _db_summaries(db_schema),
        "review_summary": _truncate_text(str(review_result.get("summary") or ""), 500),
        "review_issues": _review_issue_summaries(review_result),
        "metrics": {
            "prd_tech_coverage_rate": metrics.get("prd_tech_coverage_rate"),
            "api_feature_coverage_rate": metrics.get("api_feature_coverage_rate"),
            "db_feature_coverage_rate": metrics.get("db_feature_coverage_rate"),
            "raw_prd_tech_coverage_rate": metrics.get("raw_prd_tech_coverage_rate"),
            "raw_api_feature_coverage_rate": metrics.get("raw_api_feature_coverage_rate"),
            "raw_db_feature_coverage_rate": metrics.get("raw_db_feature_coverage_rate"),
            "coverage_repair_applied": metrics.get("coverage_repair_applied"),
            "coverage_repair_api_count": metrics.get("coverage_repair_api_count"),
            "coverage_repair_db_count": metrics.get("coverage_repair_db_count"),
            "review_score": metrics.get("review_score"),
            "review_passed": metrics.get("review_passed"),
        },
    }


def _feature_summaries(prd_doc: dict[str, Any]) -> list[dict[str, Any]]:
    features = []
    for module in (prd_doc.get("feature_modules") or [])[:8]:
        if not isinstance(module, dict):
            continue
        features.append(
            {
                "name": _truncate_text(str(module.get("name") or ""), 80),
                "priority": module.get("priority"),
                "sub_features": [
                    _truncate_text(str(item), 80)
                    for item in (module.get("sub_features") or [])[:5]
                ],
            }
        )
    return features


def _api_summaries(technical_design: dict[str, Any]) -> list[dict[str, str]]:
    apis = []
    for endpoint in (technical_design.get("api_endpoints") or [])[:12]:
        if not isinstance(endpoint, dict):
            continue
        apis.append(
            {
                "method": str(endpoint.get("method") or ""),
                "path": str(endpoint.get("path") or ""),
                "description": _truncate_text(str(endpoint.get("description") or ""), 160),
                "related_features": [
                    _truncate_text(str(item), 80)
                    for item in (endpoint.get("related_features") or [])[:5]
                ],
            }
        )
    return apis


def _db_summaries(db_schema: dict[str, Any]) -> list[dict[str, Any]]:
    tables = []
    for table in (db_schema.get("tables") or [])[:12]:
        if not isinstance(table, dict):
            continue
        fields = []
        for field in (table.get("columns") or table.get("fields") or [])[:8]:
            if isinstance(field, dict):
                fields.append(str(field.get("name") or ""))
        tables.append(
            {
                "name": str(table.get("table_name") or table.get("name") or ""),
                "description": _truncate_text(str(table.get("description") or ""), 160),
                "fields": fields,
                "related_features": [
                    _truncate_text(str(item), 80)
                    for item in (table.get("related_features") or [])[:5]
                ],
            }
        )
    return tables


def _review_issue_summaries(review_result: dict[str, Any]) -> list[dict[str, str]]:
    issues = []
    for issue in (review_result.get("issues") or [])[:6]:
        if not isinstance(issue, dict):
            continue
        issues.append(
            {
                "category": str(issue.get("category") or ""),
                "severity": str(issue.get("severity") or ""),
                "target": str(issue.get("target") or ""),
                "description": _truncate_text(str(issue.get("description") or ""), 180),
                "suggestion": _truncate_text(str(issue.get("suggestion") or ""), 180),
            }
        )
    return issues


def _truncate_text(value: str, max_chars: int) -> str:
    value = value.strip()
    if max_chars <= 0 or len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + "..."


def _needs_reflow(state: dict[str, Any]) -> bool:
    review = state.get("review_result") or {}
    return not bool(review.get("passed")) and _reflow_target(state) in {"solution", "engineer"}


def _run_node(name: str, node_func, state: dict[str, Any]) -> dict[str, Any]:
    return trace_node(name)(node_func)(state)


def _run_review_node(state: dict[str, Any], fast_review: bool) -> dict[str, Any]:
    if fast_review:
        return trace_node("fast_review", llm_calls=0)(_fast_review_node)(state)
    return _run_node("reviewer", reviewer_node, state)


def _fast_review_node(state: dict[str, Any]) -> dict[str, Any]:
    """Deterministic eval-only reviewer for fast debugging runs."""
    prd_doc = state.get("prd_doc") or {}
    technical_design = state.get("technical_design") or {}

    schema_result = validate_schemas(
        {
            **state,
            "review_result": {
                "overall_score": 0,
                "prd_score": 0,
                "tech_score": 0,
                "issues": [],
                "suggestions": [],
                "passed": False,
                "reflow_target": "none",
                "summary": "",
            },
        }
    )
    prd_tech = score_prd_tech_coverage(prd_doc, technical_design)
    api_coverage = score_api_feature_coverage(prd_doc, technical_design)
    db_coverage = score_db_feature_coverage(prd_doc, technical_design)
    nfr_coverage = score_nfr_coverage(prd_doc, technical_design)
    risk_score = score_risk_mitigation(technical_design)
    missing = missing_feature_mappings(prd_doc, technical_design)

    issues: list[dict[str, Any]] = []
    suggestions: list[str] = []
    reflow_target = ReviewTargetType.NONE.value

    if not schema_result.all_valid:
        issues.append(
            {
                "category": "schema",
                "severity": "high",
                "description": "One or more generated artifacts failed schema validation.",
                "suggestion": "Regenerate the invalid structured artifact before final review.",
                "target": ReviewTargetType.ENGINEER.value,
            }
        )
        suggestions.append("Fix schema-invalid artifacts before judging final quality.")
        reflow_target = ReviewTargetType.ENGINEER.value

    if missing["api"]:
        issues.append(
            {
                "category": "completeness",
                "severity": "high",
                "description": "PRD feature modules missing API mapping: " + ", ".join(missing["api"]),
                "suggestion": "Add endpoints whose path, description, or related_features cover the missing PRD features.",
                "target": ReviewTargetType.ENGINEER.value,
            }
        )
        reflow_target = ReviewTargetType.ENGINEER.value
    if missing["db"]:
        issues.append(
            {
                "category": "completeness",
                "severity": "high",
                "description": "PRD feature modules missing DB schema mapping: " + ", ".join(missing["db"]),
                "suggestion": "Add tables or columns whose description or related_features cover the missing PRD features.",
                "target": ReviewTargetType.ENGINEER.value,
            }
        )
        reflow_target = ReviewTargetType.ENGINEER.value
    if nfr_coverage < 0.6:
        issues.append(
            {
                "category": "non_functional",
                "severity": "medium",
                "description": f"Non-functional coverage is low: {nfr_coverage:.2f}.",
                "suggestion": "Add performance, security, availability, scalability, and observability considerations.",
                "target": ReviewTargetType.ENGINEER.value,
            }
        )
    if risk_score < 0.7:
        issues.append(
            {
                "category": "risk",
                "severity": "medium",
                "description": f"Risk mitigation score is low: {risk_score:.2f}.",
                "suggestion": "Add concrete mitigation steps for each technical risk.",
                "target": ReviewTargetType.ENGINEER.value,
            }
        )

    passed = (
        schema_result.all_valid
        and api_coverage >= 0.8
        and db_coverage >= 0.8
        and prd_tech >= 0.8
        and nfr_coverage >= 0.6
        and risk_score >= 0.7
    )
    if passed:
        reflow_target = ReviewTargetType.NONE.value
        suggestions.append("Fast rule review passed. Use full LLM review for final qualitative assessment.")
    elif reflow_target == ReviewTargetType.NONE.value:
        reflow_target = ReviewTargetType.ENGINEER.value

    prd_score = round(7.0 + min(2.0, prd_tech * 2.0), 2)
    tech_score = round(
        4.0
        + api_coverage * 1.5
        + db_coverage * 1.5
        + nfr_coverage
        + risk_score,
        2,
    )
    overall_score = round(min(9.0, (prd_score + tech_score) / 2), 2)
    if not passed:
        overall_score = min(overall_score, 6.5)

    return {
        "review_result": {
            "overall_score": overall_score,
            "prd_score": prd_score,
            "tech_score": tech_score,
            "issues": issues,
            "suggestions": suggestions,
            "passed": passed,
            "reflow_target": reflow_target,
            "summary": (
                "Fast rule-based review used for eval debugging. "
                f"PRD-Tech={prd_tech:.2f}, API-Feature={api_coverage:.2f}, "
                f"DB-Feature={db_coverage:.2f}, NFR={nfr_coverage:.2f}, Risk={risk_score:.2f}."
            ),
        },
        "current_node": "fast_review",
        "metadata": {
            **(state.get("metadata") or {}),
            "fast_review_used": True,
            "review_memory_context_used": False,
        },
        "execution_logs": [
            {
                "node": "fast_review",
                "timestamp": beijing_isoformat(),
                "passed": passed,
                "overall_score": overall_score,
                "reflow_target": reflow_target,
                "memory_hit_count": 0,
            }
        ],
    }


def _merge_state_update(state: dict[str, Any], update: dict[str, Any]) -> None:
    """Mirror the LangGraph reducers used by AgentState for direct eval runs."""
    for key, value in update.items():
        if key in {"memory_hits", "execution_logs"} and isinstance(value, list):
            state[key] = list(state.get(key) or []) + value
        else:
            state[key] = value


def check_regression(
    current_summary: dict[str, Any],
    baseline_path: Path,
    thresholds: dict[str, float] | None = None,
) -> None:
    """将当前报告与 baseline 对比，打印回归警告。

    thresholds: 指标名 -> 允许下降的最大幅度（正数）。
    默认检查 overall_score（-0.5）和 schema_valid_rate（-0.05）。
    """
    if not baseline_path.exists():
        print(f"[regression] Baseline file not found: {baseline_path}")
        return
    try:
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[regression] Failed to load baseline: {exc}")
        return

    baseline_summary = baseline.get("summary") or baseline
    default_thresholds: dict[str, float] = {
        "avg_review_score": 0.5,
        "schema_valid_rate": 0.05,
        "review_pass_rate": 0.1,
        "avg_api_feature_coverage_rate": 0.05,
        "avg_db_feature_coverage_rate": 0.05,
    }
    active = {**default_thresholds, **(thresholds or {})}

    regressions = []
    for metric, max_drop in active.items():
        current_val = current_summary.get(metric)
        baseline_val = baseline_summary.get(metric)
        if current_val is None or baseline_val is None:
            continue
        drop = float(baseline_val) - float(current_val)
        if drop > max_drop:
            regressions.append(
                f"  {metric}: {baseline_val:.3f} -> {current_val:.3f} (drop={drop:.3f}, threshold={max_drop})"
            )

    if regressions:
        print("\n[regression] WARNING: The following metrics regressed vs baseline:")
        for line in regressions:
            print(line)
    else:
        print("\n[regression] No regressions detected vs baseline.")


def _reflow_target(state: dict[str, Any]) -> str:
    review = state.get("review_result") or {}
    target = review.get("reflow_target", "none")
    return str(getattr(target, "value", target))


if __name__ == "__main__":
    raise SystemExit(main())
