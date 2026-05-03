"""Report generation for benchmark runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.time_utils import beijing_file_timestamp, beijing_isoformat


def build_report(
    *,
    run_name: str,
    mode: str,
    model_name: str,
    memory_enabled: bool,
    fast_review: bool,
    summary: dict[str, Any],
    case_results: list[dict[str, Any]],
    started_at: str,
    finished_at: str,
) -> dict[str, Any]:
    """Build the serializable report payload."""
    return {
        "run_name": run_name,
        "mode": mode,
        "model_name": model_name,
        "memory_enabled": memory_enabled,
        "fast_review": fast_review,
        "prompt_version": summary.get("prompt_version", ""),
        "started_at": started_at,
        "finished_at": finished_at,
        "generated_at": beijing_isoformat(),
        "summary": summary,
        "case_results": case_results,
    }


def write_reports(report: dict[str, Any], output_dir: Path, *, prompt_version: str = "") -> dict[str, str]:
    """Write JSON and Markdown report files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    mode = _safe_file_stem(str(report.get("mode") or "run"))
    run_name = _safe_file_stem(str(report.get("run_name") or "benchmark"))
    case_count = int((report.get("summary") or {}).get("case_count") or 0)
    memory_flag = "memory" if report.get("memory_enabled") else "nomemory"
    timestamp = beijing_file_timestamp()
    version_suffix = f"_{_safe_file_stem(prompt_version)}" if prompt_version else ""
    stem = f"{mode}_{run_name}_{case_count}cases_{memory_flag}{version_suffix}_{timestamp}"

    json_path = output_dir / f"{stem}.json"
    md_path = output_dir / f"{stem}.md"

    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(render_markdown(report), encoding="utf-8")

    return {"json": str(json_path), "markdown": str(md_path)}


def render_markdown(report: dict[str, Any]) -> str:
    """Render a concise Markdown report."""
    summary = report.get("summary") or {}
    lines = [
        f"# {report.get('run_name', 'Benchmark')} Evaluation Report",
        "",
        f"- Mode: `{report.get('mode')}`",
        f"- Model: `{report.get('model_name')}`",
        f"- Prompt Version: `{report.get('prompt_version') or 'v1'}`",
        f"- Memory Enabled: `{str(report.get('memory_enabled')).lower()}`",
        f"- Fast Review: `{str(report.get('fast_review', False)).lower()}`",
        f"- Started At: `{report.get('started_at')}`",
        f"- Finished At: `{report.get('finished_at')}`",
        "",
        "## Summary",
        "",
        "### Core Metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Cases | {summary.get('case_count', 0)} |",
        f"| Success Count | {summary.get('success_count', 0)} |",
        f"| Success Rate | {_percent(summary.get('success_rate'))} |",
        f"| Schema Valid Rate | {_percent(summary.get('schema_valid_rate'))} |",
        f"| Avg Final PRD-Tech Coverage | {_decimal(summary.get('avg_prd_tech_coverage_rate'))} |",
        f"| Avg Raw PRD-Tech Coverage | {_decimal(summary.get('avg_raw_prd_tech_coverage_rate'))} |",
        f"| Avg Final API-Feature Coverage | {_decimal(summary.get('avg_api_feature_coverage_rate'))} |",
        f"| Avg Raw API-Feature Coverage | {_decimal(summary.get('avg_raw_api_feature_coverage_rate'))} |",
        f"| Avg Final DB-Feature Coverage | {_decimal(summary.get('avg_db_feature_coverage_rate'))} |",
        f"| Avg Raw DB-Feature Coverage | {_decimal(summary.get('avg_raw_db_feature_coverage_rate'))} |",
        f"| Coverage Repair Rate | {_percent(summary.get('coverage_repair_rate'))} |",
        f"| Avg Coverage Repair API Count | {_decimal(summary.get('avg_coverage_repair_api_count'))} |",
        f"| Avg Coverage Repair DB Count | {_decimal(summary.get('avg_coverage_repair_db_count'))} |",
        f"| Avg NFR Coverage | {_decimal(summary.get('avg_nfr_coverage_score'))} |",
        f"| Avg Risk Mitigation | {_decimal(summary.get('avg_risk_mitigation_score'))} |",
        f"| Avg Reflow Count | {_decimal(summary.get('avg_reflow_count'))} |",
        f"| Task Submit Latency | {_milliseconds(summary.get('task_submit_latency_ms'))} |",
        f"| Checkpoint Recovery Rate | {_percent(summary.get('checkpoint_recovery_rate'))} |",
        f"| API Timeout Rate | {_percent(summary.get('api_timeout_rate'))} |",
        f"| Error Rate | {_percent(summary.get('error_rate'))} |",
        "",
        "### Memory Metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Memory Hit Rate | {_percent(summary.get('memory_hit_rate'))} |",
        f"| Avg Memory Hits | {_decimal(summary.get('avg_memory_hits'))} |",
        f"| Memory Context Used Rate | {_percent(summary.get('memory_context_used_rate'))} |",
        f"| Avg Retrieved Case Similarity | {_decimal(summary.get('avg_retrieved_case_similarity'))} |",
        "",
        "### Runtime And Reliability Metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Resume Success Rate | {_percent(summary.get('resume_success_rate'))} |",
        f"| Interrupted Task Recovery Rate | {_percent(summary.get('interrupted_task_recovery_rate'))} |",
        f"| State Persistence Coverage | {_percent(summary.get('state_persistence_coverage'))} |",
        f"| Background Task Success Rate | {_percent(summary.get('background_task_success_rate'))} |",
        f"| Concurrent Task Success Rate | {_percent(summary.get('concurrent_task_success_rate'))} |",
        f"| Avg Queue Wait Seconds | {_decimal(summary.get('avg_queue_wait_seconds'))} |",
        f"| Avg Node Latency Seconds | {_decimal(summary.get('avg_node_latency_seconds'))} |",
        f"| Avg LLM Call Count | {_decimal(summary.get('avg_llm_call_count'))} |",
        f"| Avg Node Error Count | {_decimal(summary.get('avg_node_error_count'))} |",
        f"| Avg Schema Validation Failure Count | {_decimal(summary.get('avg_schema_validation_failure_count'))} |",
        f"| Avg Token Usage Estimate | {_decimal(summary.get('avg_token_usage_estimate'))} |",
        "",
        "### Diagnostic Metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Avg PRD Completeness | {_decimal(summary.get('avg_prd_completeness_score'))} |",
        f"| Avg Tech Design Completeness | {_decimal(summary.get('avg_tech_design_completeness_score'))} |",
        f"| Avg Review Score | {_decimal(summary.get('avg_review_score'))} |",
        f"| Review Pass Rate | {_percent(summary.get('review_pass_rate'))} |",
        f"| Clarification Rate | {_percent(summary.get('clarification_rate'))} |",
        f"| Avg Review Issue Count | {_decimal(summary.get('avg_review_issue_count'))} |",
        f"| Critical Issue Rate | {_percent(summary.get('critical_issue_rate'))} |",
        f"| Avg Engineer ReAct Iterations | {_decimal(summary.get('avg_react_iterations_engineer'))} |",
        f"| Reviewer ReAct Triggered Rate | {_percent(summary.get('react_reviewer_triggered_rate'))} |",
        f"| Avg Duration Seconds | {_decimal(summary.get('avg_duration_seconds'))} |",
        "",
        "### Artifact Richness",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Avg Feature Count | {_decimal(summary.get('avg_feature_count'))} |",
        f"| Avg User Story Count | {_decimal(summary.get('avg_user_story_count'))} |",
        f"| Avg API Count | {_decimal(summary.get('avg_api_count'))} |",
        f"| Avg DB Table Count | {_decimal(summary.get('avg_db_table_count'))} |",
        f"| Avg Risk Count | {_decimal(summary.get('avg_risk_count'))} |",
        "",
        "## Case Results",
        "",
        "| Case | Name | User Input | Status | Review | Reflows | Duration | PRD | Tech | Final API | Raw API | Final DB | Raw DB | Repair | NFR | Risk | Error |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    for item in report.get("case_results") or []:
        metrics = item.get("metrics") or {}
        lines.append(
            "| {case_id} | {name} | {user_input} | {status} | {review} | {reflows} | {duration} | {prd} | {tech} | {api} | {raw_api} | {db} | {raw_db} | {repair} | {nfr} | {risk} | {error} |".format(
                case_id=item.get("case_id", ""),
                name=_escape_table_text(item.get("name", "")),
                user_input=_escape_table_text(item.get("user_input", ""), limit=180),
                status=item.get("status", ""),
                review=_decimal(metrics.get("review_score")),
                reflows=metrics.get("reflow_count", 0),
                duration=_decimal(item.get("duration_seconds")),
                prd=_decimal(metrics.get("prd_completeness_score")),
                tech=_decimal(metrics.get("tech_design_completeness_score")),
                api=_decimal(metrics.get("api_feature_coverage_rate")),
                raw_api=_decimal(metrics.get("raw_api_feature_coverage_rate")),
                db=_decimal(metrics.get("db_feature_coverage_rate")),
                raw_db=_decimal(metrics.get("raw_db_feature_coverage_rate")),
                repair=_format_repair(metrics),
                nfr=_decimal(metrics.get("nfr_coverage_score")),
                risk=_decimal(metrics.get("risk_mitigation_score")),
                error=_escape_table_text(item.get("error", "")),
            )
        )

    return "\n".join(lines) + "\n"


def _percent(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"{float(value or 0) * 100:.2f}%"


def _decimal(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"{float(value or 0):.2f}"


def _milliseconds(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"{float(value):.2f} ms"


def _format_repair(metrics: dict[str, Any]) -> str:
    if not metrics.get("coverage_repair_applied"):
        return "no"
    return "api:{api}/db:{db}".format(
        api=int(metrics.get("coverage_repair_api_count") or 0),
        db=int(metrics.get("coverage_repair_db_count") or 0),
    )


def _safe_file_stem(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)
    return cleaned.strip("_") or "benchmark"


def _escape_table_text(value: Any, *, limit: int = 120) -> str:
    text = str(value or "").replace("|", "\\|").replace("\n", " ")
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."
