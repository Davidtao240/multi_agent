"""Compare baseline and optimized evaluation reports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from eval.time_utils import beijing_file_timestamp


STAR_CORE_METRICS = [
    ("avg_api_feature_coverage_rate", "API-功能覆盖率", "decimal"),
    ("avg_db_feature_coverage_rate", "DB-功能覆盖率", "decimal"),
    ("avg_prd_tech_coverage_rate", "PRD-技术设计覆盖率", "decimal"),
    ("avg_reflow_count", "平均回流次数", "decimal"),
    ("task_submit_latency_ms", "任务提交接口响应时间", "milliseconds"),
    ("checkpoint_recovery_rate", "服务重启后任务恢复成功率", "percent"),
    ("api_timeout_rate", "接口超时率", "percent"),
]

QUALITY_METRICS = [
    ("schema_valid_rate", "Schema 合法率", "percent"),
    ("review_pass_rate", "评审通过率", "percent"),
    ("avg_nfr_coverage_score", "非功能需求覆盖分数", "decimal"),
    ("avg_risk_mitigation_score", "风险缓解完整度", "decimal"),
]

MEMORY_METRICS = [
    ("memory_hit_rate", "Memory 命中率", "percent"),
    ("avg_memory_hits", "平均 Memory 命中数量", "decimal"),
    ("memory_context_used_rate", "Memory 上下文使用率", "percent"),
    ("avg_retrieved_case_similarity", "平均检索相似度", "decimal"),
]

RUNTIME_METRICS = [
    ("success_rate", "成功率", "percent"),
    ("error_rate", "错误率", "percent"),
    ("resume_success_rate", "任务续跑成功率", "percent"),
    ("background_task_success_rate", "后台任务成功率", "percent"),
    ("avg_duration_seconds", "平均完整任务耗时", "seconds"),
]


def main() -> int:
    args = parse_args()
    baseline = load_report(args.baseline)
    optimized = load_report(args.optimized)
    comparison = build_comparison(baseline, optimized)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = beijing_file_timestamp()
    stem = f"comparison_{_stem(args.baseline)}_vs_{_stem(args.optimized)}_{timestamp}"
    json_path = args.output_dir / f"{stem}.json"
    md_path = args.output_dir / f"{stem}.md"

    json_path.write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(comparison), encoding="utf-8")

    print("Comparison report written:")
    print(f"  JSON: {json_path}")
    print(f"  Markdown: {md_path}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare two eval JSON reports.")
    parser.add_argument("--baseline", type=Path, required=True, help="Baseline report JSON.")
    parser.add_argument("--optimized", type=Path, required=True, help="Optimized report JSON.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "eval" / "reports",
        help="Directory for comparison output.",
    )
    return parser.parse_args()


def load_report(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_comparison(
    baseline: dict[str, Any],
    optimized: dict[str, Any],
) -> dict[str, Any]:
    baseline_summary = baseline.get("summary") or {}
    optimized_summary = optimized.get("summary") or {}
    sections = {
        "star_core_metrics": compare_metric_group(
            STAR_CORE_METRICS, baseline_summary, optimized_summary
        ),
        "quality_metrics": compare_metric_group(
            QUALITY_METRICS, baseline_summary, optimized_summary
        ),
        "memory_metrics": compare_metric_group(
            MEMORY_METRICS, baseline_summary, optimized_summary
        ),
        "runtime_metrics": compare_metric_group(
            RUNTIME_METRICS, baseline_summary, optimized_summary
        ),
    }
    return {
        "baseline_report": {
            "run_name": baseline.get("run_name"),
            "mode": baseline.get("mode"),
            "model_name": baseline.get("model_name"),
            "generated_at": baseline.get("generated_at"),
        },
        "optimized_report": {
            "run_name": optimized.get("run_name"),
            "mode": optimized.get("mode"),
            "model_name": optimized.get("model_name"),
            "generated_at": optimized.get("generated_at"),
        },
        "sections": sections,
    }


def compare_metric_group(
    metrics: list[tuple[str, str, str]],
    baseline_summary: dict[str, Any],
    optimized_summary: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = []
    for key, label, value_type in metrics:
        before = baseline_summary.get(key)
        after = optimized_summary.get(key)
        rows.append(
            {
                "metric": key,
                "label": label,
                "value_type": value_type,
                "baseline": before,
                "optimized": after,
                "absolute_delta": _delta(before, after),
                "relative_delta": _relative_delta(before, after),
            }
        )
    return rows


def render_markdown(comparison: dict[str, Any]) -> str:
    lines = [
        "# Evaluation Comparison Report",
        "",
        "## Reports",
        "",
        f"- Baseline: `{comparison['baseline_report'].get('run_name')}` / `{comparison['baseline_report'].get('mode')}`",
        f"- Optimized: `{comparison['optimized_report'].get('run_name')}` / `{comparison['optimized_report'].get('mode')}`",
        "",
    ]
    section_titles = [
        ("star_core_metrics", "STAR Core Metrics"),
        ("quality_metrics", "Quality Metrics"),
        ("memory_metrics", "Memory Metrics"),
        ("runtime_metrics", "Runtime Metrics"),
    ]
    for key, title in section_titles:
        lines.extend(
            [
                f"## {title}",
                "",
                "| Metric | Baseline | Optimized | Absolute Delta | Relative Delta |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for row in comparison["sections"].get(key, []):
            value_type = row["value_type"]
            lines.append(
                "| {label} | {baseline} | {optimized} | {absolute} | {relative} |".format(
                    label=row["label"],
                    baseline=_format_value(row["baseline"], value_type),
                    optimized=_format_value(row["optimized"], value_type),
                    absolute=_format_delta(row["absolute_delta"], value_type),
                    relative=_format_relative(row["relative_delta"]),
                )
            )
        lines.append("")
    return "\n".join(lines)


def _delta(before: Any, after: Any) -> float | None:
    if before is None or after is None:
        return None
    return float(after) - float(before)


def _relative_delta(before: Any, after: Any) -> float | None:
    if before in (None, 0) or after is None:
        return None
    return (float(after) - float(before)) / abs(float(before))


def _format_value(value: Any, value_type: str) -> str:
    if value is None:
        return "N/A"
    value = float(value)
    if value_type == "percent":
        return f"{value * 100:.2f}%"
    if value_type == "milliseconds":
        return f"{value:.2f} ms"
    if value_type == "seconds":
        return f"{value:.2f} s"
    return f"{value:.2f}"


def _format_delta(value: Any, value_type: str) -> str:
    if value is None:
        return "N/A"
    value = float(value)
    sign = "+" if value > 0 else ""
    if value_type == "percent":
        return f"{sign}{value * 100:.2f}pp"
    if value_type == "milliseconds":
        return f"{sign}{value:.2f} ms"
    if value_type == "seconds":
        return f"{sign}{value:.2f} s"
    return f"{sign}{value:.2f}"


def _format_relative(value: Any) -> str:
    if value is None:
        return "N/A"
    sign = "+" if value > 0 else ""
    return f"{sign}{value * 100:.2f}%"


def _stem(path: Path) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in path.stem)


if __name__ == "__main__":
    raise SystemExit(main())
