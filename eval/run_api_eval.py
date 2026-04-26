"""Run lightweight API engineering evaluation without invoking real LLM tasks."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from httpx import ASGITransport, AsyncClient
from langgraph.graph import END, START, StateGraph

from app.core import task_queue
from app.core.task_queue import start_worker, stop_worker
from app.graph.checkpoints import PersistentMemorySaver
from app.main import app
from app.storage import repo_task
from app.storage.db import init_db
from eval.report import build_report, write_reports
from eval.time_utils import beijing_isoformat


def main() -> int:
    args = parse_args()
    report = asyncio.run(run_api_eval(args))
    paths = write_reports(report, args.output_dir)
    print("API engineering report written:")
    print(f"  JSON: {paths['json']}")
    print(f"  Markdown: {paths['markdown']}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run API engineering evaluation.")
    parser.add_argument("--run-name", default="api_engineering", help="Report run name.")
    parser.add_argument(
        "--mode",
        default="optimized",
        choices=["baseline", "optimized", "experiment"],
        help="Evaluation mode label.",
    )
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "eval" / "reports" / "result",
    )
    return parser.parse_args()


async def run_api_eval(args: argparse.Namespace) -> dict[str, Any]:
    await init_db()
    started_at = beijing_isoformat()

    original_get_graph = task_queue.get_graph
    task_queue.get_graph = lambda: FastEvalGraph()
    await start_worker()

    try:
        submit_results = await _measure_submit_latency(args.concurrency)
        resume_success = await _measure_resume_success()
        checkpoint_recovered = _measure_checkpoint_recovery()
    finally:
        task_queue.get_graph = original_get_graph
        await stop_worker()

    latencies = [item["task_submit_latency_ms"] for item in submit_results]
    case_results = [
        {
            "case_id": "api_submit",
            "name": "Async task submit",
            "user_input": "API engineering submit latency check",
            "status": "success" if submit_results else "error",
            "duration_seconds": round(sum(latencies) / 1000, 4) if latencies else 0,
            "task_submit_latency_ms": sum(latencies) / len(latencies) if latencies else None,
            "api_timeout": False,
            "background_task_success": all(item.get("completed") for item in submit_results),
            "concurrent_task_success": len(submit_results) == args.concurrency,
            "queue_wait_seconds": _avg(submit_results, "queue_wait_seconds"),
            "metrics": _empty_quality_metrics(),
        },
        {
            "case_id": "api_resume",
            "name": "Feedback resume",
            "user_input": "Resume waiting_human task by task_id",
            "status": "success" if resume_success else "error",
            "duration_seconds": 0,
            "resume_success": bool(resume_success),
            "interrupted_task_recovered": bool(resume_success),
            "metrics": _empty_quality_metrics(),
        },
        {
            "case_id": "checkpoint_recovery",
            "name": "Persistent checkpoint recovery",
            "user_input": "Rebuild checkpointer and read same thread",
            "status": "success" if checkpoint_recovered else "error",
            "duration_seconds": 0,
            "checkpoint_recovered": checkpoint_recovered,
            "state_persistence_coverage": 1.0 if checkpoint_recovered else 0.0,
            "metrics": _empty_quality_metrics(),
        },
    ]
    summary = _summarize_engineering(case_results)
    finished_at = beijing_isoformat()
    return build_report(
        run_name=args.run_name,
        mode=args.mode,
        model_name="api-engineering",
        memory_enabled=False,
        fast_review=False,
        summary=summary,
        case_results=case_results,
        started_at=started_at,
        finished_at=finished_at,
    )


async def _measure_submit_latency(concurrency: int) -> list[dict[str, Any]]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=10) as client:
        async def submit(index: int) -> dict[str, Any]:
            started = time.perf_counter()
            response = await client.post(
                "/tasks",
                json={"user_input": f"engineering api eval task {index}"},
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
            body = response.json()
            completed_task = await _wait_for_status(body.get("task_id"), {"completed"})
            metrics = ((completed_task or {}).get("state_snapshot") or {}).get("metadata", {}).get("metrics", {})
            return {
                "status_code": response.status_code,
                "task_id": body.get("task_id"),
                "task_submit_latency_ms": body.get("task_submit_latency_ms") or elapsed_ms,
                "completed": bool(completed_task),
                "queue_wait_seconds": metrics.get("queue_wait_seconds", 0.0),
            }

        results = await asyncio.gather(*(submit(i) for i in range(concurrency)))
    return [item for item in results if item["status_code"] == 200]


async def _measure_resume_success() -> bool:
    task_id = await repo_task.create_task("api eval resume task")
    _create_checkpoint_for_task(task_id)
    await repo_task.update_task(
        task_id,
        status="waiting_human",
        current_node="human_approval",
        state_snapshot={"current_node": "human_approval", "metadata": {"metrics": {}}},
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=10) as client:
        response = await client.post(
            f"/tasks/{task_id}/feedback",
            json={"feedback": "approved", "approved": True},
        )
    if response.status_code != 200 or response.json().get("status") != "queued":
        return False
    completed_task = await _wait_for_status(task_id, {"completed"})
    return bool(completed_task)


def _measure_checkpoint_recovery() -> bool:
    checkpoint_path = PROJECT_ROOT / "data" / "checkpoints" / f"api_eval_{uuid.uuid4().hex}.sqlite"
    saver = PersistentMemorySaver(checkpoint_path)
    builder = StateGraph(dict)
    builder.add_node("mark", lambda state: {"value": state.get("value", 0) + 1})
    builder.add_edge(START, "mark")
    builder.add_edge("mark", END)
    graph = builder.compile(checkpointer=saver)
    config = {"configurable": {"thread_id": f"api_eval_{uuid.uuid4().hex}"}}
    graph.invoke({"value": 1}, config=config)
    rebuilt = PersistentMemorySaver(checkpoint_path)
    return rebuilt.get_tuple(config) is not None


class FastEvalGraph:
    def invoke(self, payload: Any, config: dict[str, Any]) -> dict[str, Any]:
        task_id = (config.get("configurable") or {}).get("thread_id", "")
        if hasattr(payload, "resume"):
            return {
                "task_id": task_id,
                "current_node": "package_output",
                "human_approved": True,
                "metadata": {"metrics": {}},
            }
        return {
            **(payload if isinstance(payload, dict) else {}),
            "task_id": task_id,
            "current_node": "package_output",
            "metadata": {"metrics": {}},
        }


async def _wait_for_status(
    task_id: str | None,
    statuses: set[str],
    timeout_seconds: float = 5.0,
) -> dict[str, Any] | None:
    if not task_id:
        return None
    deadline = time.perf_counter() + timeout_seconds
    while time.perf_counter() < deadline:
        task = await repo_task.get_task(task_id)
        if task and task.get("status") in statuses:
            return task
        await asyncio.sleep(0.05)
    return None


def _create_checkpoint_for_task(task_id: str) -> None:
    from app.graph.checkpoints import get_checkpointer

    builder = StateGraph(dict)
    builder.add_node("mark", lambda state: {"checkpoint_seeded": True})
    builder.add_edge(START, "mark")
    builder.add_edge("mark", END)
    graph = builder.compile(checkpointer=get_checkpointer())
    graph.invoke({"task_id": task_id}, config={"configurable": {"thread_id": task_id}})


def _summarize_engineering(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(case_results)
    success = [item for item in case_results if item.get("status") == "success"]
    return {
        "case_count": total,
        "success_count": len(success),
        "success_rate": len(success) / total if total else 0.0,
        "error_rate": (total - len(success)) / total if total else 0.0,
        "schema_valid_rate": 0.0,
        "review_pass_rate": 0.0,
        "avg_prd_completeness_score": 0.0,
        "avg_tech_design_completeness_score": 0.0,
        "avg_prd_tech_coverage_rate": 0.0,
        "avg_api_feature_coverage_rate": 0.0,
        "avg_db_feature_coverage_rate": 0.0,
        "avg_nfr_coverage_score": 0.0,
        "avg_risk_mitigation_score": 0.0,
        "avg_review_score": 0.0,
        "avg_reflow_count": 0.0,
        "clarification_rate": 0.0,
        "avg_duration_seconds": _avg(case_results, "duration_seconds"),
        "task_submit_latency_ms": _avg_optional(case_results, "task_submit_latency_ms"),
        "api_timeout_rate": _bool_rate(case_results, "api_timeout"),
        "background_task_success_rate": _bool_rate(case_results, "background_task_success"),
        "concurrent_task_success_rate": _bool_rate(case_results, "concurrent_task_success"),
        "avg_queue_wait_seconds": _avg_optional(case_results, "queue_wait_seconds"),
        "checkpoint_recovery_rate": _bool_rate(case_results, "checkpoint_recovered"),
        "resume_success_rate": _bool_rate(case_results, "resume_success"),
        "interrupted_task_recovery_rate": _bool_rate(case_results, "interrupted_task_recovered"),
        "state_persistence_coverage": _avg_optional(case_results, "state_persistence_coverage"),
        "avg_node_latency_seconds": None,
        "avg_llm_call_count": None,
        "avg_node_error_count": None,
        "avg_schema_validation_failure_count": None,
        "avg_token_usage_estimate": None,
        "memory_hit_rate": None,
        "avg_memory_hits": None,
        "memory_context_used_rate": None,
        "avg_retrieved_case_similarity": None,
        "avg_feature_count": 0.0,
        "avg_user_story_count": 0.0,
        "avg_api_count": 0.0,
        "avg_db_table_count": 0.0,
        "avg_risk_count": 0.0,
        "avg_review_issue_count": 0.0,
        "critical_issue_rate": 0.0,
    }


def _empty_quality_metrics() -> dict[str, Any]:
    return {
        "schema_valid": False,
        "review_score": 0.0,
        "review_passed": False,
        "reflow_count": 0,
        "prd_completeness_score": 0.0,
        "tech_design_completeness_score": 0.0,
        "prd_tech_coverage_rate": 0.0,
        "api_feature_coverage_rate": 0.0,
        "db_feature_coverage_rate": 0.0,
        "nfr_coverage_score": 0.0,
        "risk_mitigation_score": 0.0,
    }


def _avg(items: list[dict[str, Any]], key: str) -> float:
    return sum(float(item.get(key) or 0) for item in items) / len(items) if items else 0.0


def _avg_optional(items: list[dict[str, Any]], key: str) -> float | None:
    values = [float(item[key]) for item in items if item.get(key) is not None]
    return sum(values) / len(values) if values else None


def _bool_rate(items: list[dict[str, Any]], key: str) -> float | None:
    values = [bool(item[key]) for item in items if key in item]
    return sum(1 for value in values if value) / len(values) if values else None


if __name__ == "__main__":
    raise SystemExit(main())
